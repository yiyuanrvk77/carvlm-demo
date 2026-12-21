# -*- coding: utf-8 -*-
"""几何判定（不依赖 cv2）：YOLO 框 + 车底白/黄线像素，判断车轮是否压线。"""
from __future__ import annotations

import json
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = os.path.join(os.path.dirname(HERE), '.yolo', 'yolov5n.onnx')


class Yolo:
    def __init__(self, path=MODEL):
        import onnxruntime as ort
        self.sess = ort.InferenceSession(path, providers=['CPUExecutionProvider'])
        self.inp = self.sess.get_inputs()[0].name

    def boxes(self, img, conf=0.35):
        w, h = img.size
        r = min(640 / h, 640 / w)
        nw, nh = int(round(w * r)), int(round(h * r))
        canvas = Image.new('RGB', (640, 640), (114, 114, 114))
        left, top = (640 - nw) // 2, (640 - nh) // 2
        canvas.paste(img.resize((nw, nh)), (left, top))
        arr = np.asarray(canvas, dtype=np.float16)[:, :, ::-1].transpose(2, 0, 1)[None] / np.float16(255.0)
        out = np.asarray(self.sess.run(None, {self.inp: arr})[0][0], dtype=np.float32)
        res = []
        for row in out:
            if row[4] < conf:
                continue
            cls = int(np.argmax(row[5:]))
            if cls not in (2, 5, 7):
                continue
            x, y, bw, bh = row[:4]
            res.append((float((x - bw / 2 - left) / r), float((y - bh / 2 - top) / r),
                        float((x + bw / 2 - left) / r), float((y + bh / 2 - top) / r), float(row[4])))
        return res


def pick_car(boxes, w, h):
    best, best_area = None, 0
    for b in boxes:
        x1, y1, x2, y2, _ = b
        cx = (x1 + x2) / 2
        if not (0.15 * w < cx < 0.85 * w) or y2 < 0.45 * h:
            continue
        area = (x2 - x1) * (y2 - y1)
        if area > best_area:
            best, best_area = b, area
    return best


def line_mask(rgb):
    """白色或黄色线像素。"""
    a = rgb.astype(np.int16)
    r, g, b = a[:, :, 0], a[:, :, 1], a[:, :, 2]
    mx = a.max(axis=2)
    mn = a.min(axis=2)
    white = (mx > 200) & ((mx - mn) < 30)
    yellow = (r > 150) & (g > 110) & (b < 95) & ((r - b) > 60)
    return white | yellow


def band_frac(mask, box):
    x1, y1, x2, y2, _ = box
    bw, bh = x2 - x1, y2 - y1
    lx, rx = int(x1 + 0.10 * bw), int(x2 - 0.10 * bw)
    ty, by = int(y2 - 0.25 * bh), int(y2)
    if rx <= lx or by <= ty:
        return 0.0
    sub = mask[max(ty, 0):min(by, mask.shape[0]), max(lx, 0):min(rx, mask.shape[1])]
    if sub.size == 0:
        return 0.0
    best = 0
    for row in sub:
        run = cur = 0
        for v in row:
            if v:
                cur += 1
                best = max(best, cur)
            else:
                cur = 0
    return best / float(sub.shape[1])


def side_touch(mask, box, pad=28):
    x1, y1, x2, y2, _ = box
    h, w = mask.shape[:2]
    ty, by = int(y2 - 0.22 * (y2 - y1)), min(int(y2), h)
    left_hits = right_hits = rows = 0
    for y in range(max(ty, 0), max(by, 0)):
        rows += 1
        lx0, lx1 = max(int(x1) - pad, 0), min(int(x1) + 4, w)
        rx0, rx1 = max(int(x2) - 4, 0), min(int(x2) + pad, w)
        if lx1 > lx0 and mask[y, lx0:lx1].any():
            left_hits += 1
        if rx1 > rx0 and mask[y, rx0:rx1].any():
            right_hits += 1
    if not rows:
        return 0.0, 0.0
    return left_hits / rows, right_hits / rows


def judge(path, yolo, min_frac=0.55):
    try:
        img = Image.open(path).convert('RGB')
    except Exception:
        return {"frame": os.path.basename(path), "ok": False}
    w, h = img.size
    box = pick_car(yolo.boxes(img), w, h)
    if not box:
        return {"frame": os.path.basename(path), "ok": False, "why": "no_car"}
    m = line_mask(np.asarray(img))
    frac = band_frac(m, box)
    lf, rf = side_touch(m, box)
    on = max(frac, lf, rf) >= min_frac
    return {"frame": os.path.basename(path), "ok": True, "on_line": on,
            "frac": round(frac, 3), "left": round(lf, 3), "right": round(rf, 3)}


def main():
    frames_dir, out_path = sys.argv[1], sys.argv[2]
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
        hits = sum(1 for x in per if x.get('on_line'))
        res[cid] = {"frames": len(per), "on_line_frames": hits, "verdict": hits >= 2, "detail": per}
    json.dump(res, open(out_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(out_path, len(res))


if __name__ == '__main__':
    main()