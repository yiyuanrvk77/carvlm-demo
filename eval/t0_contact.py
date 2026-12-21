# -*- coding: utf-8 -*-
"""T0：车框底边 × 标线，判「车是否压在线上」。

为什么只做底边：车位线和车的关系，本质是「车轮触地的那个面」和线的关系。
底边是 footprint 的最粗近似——不需要标定、不需要分割，今天就能跑。

输出：相交的线段、交点、是否压线，以及叠加图供人工核对。
"""
from __future__ import annotations

import json
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import detector as DET  # noqa: E402


def detect_lines(img, min_len_ratio=0.10):
    """地板区域直线。返回 [(x1,y1,x2,y2,len)]。"""
    h, w = img.shape[:2]
    roi_y = int(h * 0.45)
    roi = img[roi_y:h, :]
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    gray = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8)).apply(gray)
    edges = cv2.Canny(gray, 50, 150)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=55,
                            minLineLength=int(w * min_len_ratio), maxLineGap=15)
    out = []
    if lines is None:
        return out
    for l in lines.reshape(-1, 4):
        x1, y1, x2, y2 = (int(v) for v in l)
        out.append((x1, y1 + roi_y, x2, y2 + roi_y, float(np.hypot(x2 - x1, y2 - y1))))
    return out


def seg_intersect(p1, p2, p3, p4):
    """线段求交，返回交点或 None。"""
    x1, y1 = p1; x2, y2 = p2; x3, y3 = p3; x4, y4 = p4
    den = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    if abs(den) < 1e-9:
        return None
    t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / den
    u = ((x1 - x3) * (y1 - y2) - (y1 - y3) * (x1 - x2)) / den
    if 0 <= t <= 1 and 0 <= u <= 1:
        return (x1 + t * (x2 - x1), y1 + t * (y2 - y1))
    return None


def analyse(path, out_path=None):
    img = cv2.imread(path)
    if img is None:
        return {'status': 'error', 'reason': 'cannot_read'}
    cars = [b for b in DET.detect(path) if b[5] == 'car']
    if not cars:
        return {'status': 'unknown', 'reason': 'no_car'}
    x1, y1, x2, y2, score, _ = max(cars, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))

    # 底边稍微内缩，避开车身阴影投到地上的虚边
    inset = (x2 - x1) * 0.12
    base = ((x1 + inset, y2), (x2 - inset, y2))

    hits = []
    W, H = img.shape[1], img.shape[0]
    for (lx1, ly1, lx2, ly2, ln) in detect_lines(img):
        # 过滤：太短、太斜、整条都压在车身上（那是轮辐/车身纹理，不是地面线）
        if ln < W * 0.18:
            continue
        ang = abs(np.degrees(np.arctan2(ly2 - ly1, lx2 - lx1)))
        if not (ang < 22 or ang > 158):
            continue
        inside = (x1 <= lx1 <= x2 and y1 <= ly1 <= y2 and x1 <= lx2 <= x2 and y1 <= ly2 <= y2)
        if inside:
            continue
        pt = seg_intersect(base[0], base[1], (lx1, ly1), (lx2, ly2))
        if not pt:
            continue
        # 线要真的横穿底边：交点两侧都要有线伸出去（≥30px），否则是端点碰到
        left = min(lx1, lx2) < pt[0] - 30
        right = max(lx1, lx2) > pt[0] + 30
        if not (left and right):
            continue
        hits.append({'line': [lx1, ly1, lx2, ly2], 'len': round(ln, 1), 'at': [round(pt[0], 1), round(pt[1], 1)]})

    res = {'status': 'ok', 'car_bbox': [round(v, 1) for v in (x1, y1, x2, y2)],
           'car_score': round(score, 2), 'base_segment': [list(map(float, base[0])), list(map(float, base[1]))],
           'line_hits': len(hits), 'hits': hits[:5],
           'on_line': len(hits) > 0}

    if out_path:
        vis = img.copy()
        for (lx1, ly1, lx2, ly2, ln) in detect_lines(img):
            cv2.line(vis, (lx1, ly1), (lx2, ly2), (90, 90, 90), 1)
        cv2.rectangle(vis, (int(x1), int(y1)), (int(x2), int(y2)), (88, 166, 255), 2)
        cv2.line(vis, tuple(map(int, base[0])), tuple(map(int, base[1])), (248, 81, 73), 3)
        for h in hits:
            cv2.circle(vis, tuple(map(int, h['at'])), 7, (63, 185, 80), -1)
        txt = 'ON LINE  %d hit(s)' % len(hits) if hits else 'no crossing'
        cv2.putText(vis, txt, (12, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.9,
                    (63, 185, 80) if hits else (200, 200, 200), 2)
        cv2.imwrite(out_path, vis)
        res['overlay'] = out_path
    return res


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    for cid in sys.argv[1:]:
        path = os.path.join(os.path.dirname(__file__), 'results', 't0', cid + '.jpg')
        out = os.path.join(os.path.dirname(__file__), 'results', 't0', cid + '_t0.jpg')
        if not os.path.exists(path):
            print('skip', cid, 'no frame'); continue
        r = analyse(path, out)
        print(cid, json.dumps({k: r[k] for k in ('status', 'line_hits', 'on_line') if k in r}, ensure_ascii=False))