# -*- coding: utf-8 -*-
"""扫视频帧，挑出"车位线可见 + 车身侧面可见"的候选帧，给几何标定用。

评分：地板区域的直线数量（Hough）× 最大车框面积占比 × 车框是否完整。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import detector as DET  # noqa: E402
import frames as F  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'results', 'geo-candidates')


def floor_lines(img):
    """在地板区域找直线：返回 (长线数量, 最长线长度)。"""
    h, w = img.shape[:2]
    roi = img[int(h * 0.55):h, :]
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    gray = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
    edges = cv2.Canny(gray, 60, 160)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=60,
                            minLineLength=int(w * 0.18), maxLineGap=12)
    if lines is None:
        return 0, 0
    good, longest = 0, 0
    for l in lines.reshape(-1, 4):
        x1, y1, x2, y2 = (int(v) for v in l)
        dx, dy = x2 - x1, y2 - y1
        length = (dx * dx + dy * dy) ** 0.5
        ang = abs(np.degrees(np.arctan2(dy, dx)))
        if ang < 25 or ang > 155:  # 近似水平的地面线（车位前后边）
            if length > w * 0.2:
                good += 1
                longest = max(longest, length)
    return good, int(longest)


def scan(video, n=6):
    info = F.probe(video)
    dur = info['duration_s']
    rows = []
    tmp = os.path.join(OUT, '_tmp')
    os.makedirs(tmp, exist_ok=True)
    for i in range(n):
        t = dur * (i + 0.5) / n
        p = F.extract_native(video, t, os.path.join(tmp, 'f%02d.jpg' % i))
        img = cv2.imread(p)
        if img is None:
            continue
        boxes = [b for b in DET.detect(p) if b[5] in ('car', 'bus', 'truck')]
        if not boxes:
            continue
        x1, y1, x2, y2, score, _ = max(boxes, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
        area = (x2 - x1) * (y2 - y1) / (img.shape[0] * img.shape[1])
        nlines, longest = floor_lines(img)
        # 车框要完整（不贴边），面积适中
        inside = x1 > 5 and y1 > 5 and x2 < img.shape[1] - 5 and y2 < img.shape[0] - 5
        s = nlines * 1.0 + area * 10 + (1.0 if inside else 0)
        rows.append({'t': round(t, 1), 'path': p, 'lines': int(nlines), 'longest': int(longest),
                     'area': round(float(area), 3), 'det': round(float(score), 2),
                     'inside': bool(inside), 'score': round(float(s), 2)})
    rows.sort(key=lambda r: -r['score'])
    return rows


def main():
    vids = sorted(f for f in os.listdir(os.path.join(os.path.dirname(OUT), '..', 'videos')) if f.endswith('.mp4'))
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'videos')
    allrows = []
    for v in vids:
        path = os.path.join(base, v)
        if not os.path.exists(path):
            continue
        try:
            rows = scan(path, 6)
        except Exception as e:
            print('skip', v, e)
            continue
        for r in rows[:1]:
            allrows.append({'video': v, **r})
        print(v, '->', rows[0]['score'] if rows else 0)
    allrows.sort(key=lambda r: -r['score'])
    os.makedirs(OUT, exist_ok=True)
    for i, r in enumerate(allrows[:8]):
        dst = os.path.join(OUT, 'cand%02d_%s_%.0fs.jpg' % (i + 1, r['video'].replace('.mp4', ''), r['t']))
        import shutil; shutil.copy(r['path'], dst)
        r['copy'] = dst
    json.dump(allrows, open(os.path.join(OUT, 'candidates.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    for r in allrows[:8]:
        print('%-28s t=%.1fs lines=%d area=%.2f score=%.1f' % (r['video'], r['t'], r['lines'], r['area'], r['score']))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()