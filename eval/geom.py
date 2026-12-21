# -*- coding: utf-8 -*-
"""几何判定：用 YOLO 框 + Hough 直线，判断车轮是否压在车位线/车道线上。

逻辑：
  1. YOLO 找车，选画面中下部最大的那辆；
  2. Hough 在车身底部区域找近水平直线段；
  3. 若线段横穿车底（左右轮之间、底部 20% 高度带），判“压线”。
"""
from __future__ import annotations

import json
import os
import sys

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = os.path.join(os.path.dirname(HERE), '.yolo', 'yolov5n.onnx')


def _letterbox(img, size=640):
    h, w = img.shape[:2]
    r = min(size / h, size / w)
    nh, nw = int(round(h * r)), int(round(w * r))
    resized = cv2.resize(img, (nw, nh))
    canvas = np.full((size, size, 3), 114, np.uint8)
    top, left = (size - nh) // 2, (size - nw) // 2
    canvas[top:top + nh, left:left + nw] = resized
    return canvas, r, left, top


class Yolo:
    def __init__(self, path=MODEL):
        import onnxruntime as ort
        self.sess = ort.InferenceSession(path, providers=['CPUExecutionProvider'])
        self.inp = self.sess.get_inputs()[0].name

    def boxes(self, img, conf=0.35):
        canvas, r, left, top = _letterbox(img)
        blob = canvas[:, :, ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255.0
        out = self.sess.run(None, {self.inp: blob})[0][0]
        res = []
        for row in out:
            if row[4] < conf:
                continue
            cls = int(np.argmax(row[5:]))
            if cls not in (2, 5, 7):  # car / bus / truck
                continue
            x, y, w, h = row[:4]
            x1 = (x - w / 2 - left) / r
            y1 = (y - h / 2 - top) / r
            x2 = (x + w / 2 - left) / r
            y2 = (y + h / 2 - top) / r
            res.append((float(x1), float(y1), float(x2), float(y2), float(row[4])))
        return res


def pick_car(boxes, w, h):
    """取画面中下部、面积最大的一辆（主体近似）。"""
    best, best_area = None, 0
    for b in boxes:
        x1, y1, x2, y2, _ = b
        cx = (x1 + x2) / 2
        if not (0.15 * w < cx < 0.85 * w):
            continue
        if y2 < 0.45 * h:
            continue
        area = (x2 - x1) * (y2 - y1)
        if area > best_area:
            best, best_area = b, area
    return best


def segments(gray):
    edges = cv2.Canny(gray, 60, 160)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=45, minLineLength=40, maxLineGap=8)
    if lines is None:
        return []
    out = []
    for l in lines[:, 0]:
        x1, y1, x2, y2 = map(int, l)
        dx, dy = x2 - x1, y2 - y1
        if abs(dx) < 1e-6:
            continue
        ang = abs(np.degrees(np.arctan2(dy, dx)))
        if ang > 35 and ang < 145:
            continue
        out.append((x1, y1, x2, y2))
    return out


def _band_hit(seg, box, w, h):
    x1, y1, x2, y2 = seg
    bx1, by1, bx2, by2, _ = box
    bw = bx2 - bx1
    lx, rx = bx1 + 0.12 * bw, bx2 - 0.12 * bw
    ty, by = by2 - 0.20 * (by2 - by1), by2
    n = 40
    hits = 0
    for i in range(n + 1):
        t = i / n
        px, py = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
        if lx <= px <= rx and ty <= py <= by:
            hits += 1
    return hits / (n + 1)


def judge(path, yolo, min_frac=0.35):
    img = cv2.imread(path)
    if img is None:
        return {"frame": path, "ok": False}
    h, w = img.shape[:2]
    box = pick_car(yolo.boxes(img), w, h)
    if not box:
        return {"frame": os.path.basename(path), "ok": False, "why": "no_car"}
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    segs = segments(gray)
    hits = [_band_hit(s, box, w, h) for s in segs]
    frac = max(hits) if hits else 0.0
    return {"frame": os.path.basename(path), "ok": True, "on_line": frac >= min_frac,
            "frac": round(frac, 3), "box": [round(v, 1) for v in box[:4]]}


def main():
    frames_dir = sys.argv[1]
    out_path = sys.argv[2]
    yolo = Yolo()
    res = {}
    for cid in sorted(os.listdir(frames_dir)):
        d = os.path.join(frames_dir, cid)
        if not os.path.isdir(d):
            continue
        imgs = []
        for root, _, files in os.walk(d):
            imgs += [os.path.join(root, f) for f in sorted(files) if f.lower().endswith(('.jpg', '.png'))]
        per = [judge(p, yolo) for p in imgs]
        hits = sum(1 for x in per if x.get("on_line"))
        res[cid] = {"frames": len(per), "on_line_frames": hits,
                    "verdict": hits >= 2, "detail": per}
    json.dump(res, open(out_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(out_path, len(res))


if __name__ == '__main__':
    main()