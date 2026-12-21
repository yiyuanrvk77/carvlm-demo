# -*- coding: utf-8 -*-
"""极简多目标跟踪：IoU 贪心关联，替代「每帧取最大框」选主体。

为什么需要：单帧选最大框会串车——过路的车某一帧更大，主体就跑了。
跟踪之后按「持续出现 × 面积」选主体，稳定得多。

不引入 ByteTrack 的完整实现（要 Kalman + 匈牙利匹配 + 依赖），
但保留了它的核心思想：跨帧关联 + 生命周期管理。
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import detector as DET  # noqa: E402

IOU_THR = 0.25
MAX_AGE = 2


def iou(a, b):
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    w, h = max(0.0, x2 - x1), max(0.0, y2 - y1)
    inter = w * h
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


def _stability(boxes, W, H):
    """中心点波动越小越像「跟着拍的车」，路边掠过的车会一路漂移。"""
    if len(boxes) < 2:
        return 1.0
    cxs = [(b[0] + b[2]) / 2 / W for b in boxes]
    cys = [(b[1] + b[3]) / 2 / H for b in boxes]
    sx = (sum((c - sum(cxs) / len(cxs)) ** 2 for c in cxs) / len(cxs)) ** 0.5
    sy = (sum((c - sum(cys) / len(cys)) ** 2 for c in cys) / len(cys)) ** 0.5
    return 1.0 / (1.0 + 8.0 * (sx + sy))


def _centrality(boxes, W, H):
    """主体通常在画面中部，边缘的车降权。"""
    cx = sum((b[0] + b[2]) / 2 for b in boxes) / len(boxes) / W
    cy = sum((b[1] + b[3]) / 2 for b in boxes) / len(boxes) / H
    dx, dy = (cx - 0.5) / 0.32, (cy - 0.55) / 0.30
    return 1.0 / (1.0 + dx * dx + dy * dy)


def track(paths):
    """paths: 按时间排序的帧。返回 tracks: [{frames:[i], boxes:[...], score}]，i 从 1 开始。"""
    tracks = []
    for idx, p in enumerate(paths, 1):
        dets = [b for b in DET.detect(p) if b[5] in ('car', 'bus', 'truck')]
        dets = [d for d in dets if (d[2] - d[0]) > 40]
        used = set()
        for t in tracks:
            if idx - t['last'] > MAX_AGE:
                continue
            best, bi = 0.0, -1
            for j, d in enumerate(dets):
                if j in used:
                    continue
                v = iou(t['boxes'][-1], d[:4])
                if v > best:
                    best, bi = v, j
            if best >= IOU_THR:
                t['boxes'].append(dets[bi][:4]); t['frames'].append(idx); t['last'] = idx
                used.add(bi)
        for j, d in enumerate(dets):
            if j in used:
                continue
            tracks.append({'boxes': [d[:4]], 'frames': [idx], 'last': idx})

    def weight(t):
        h, w = 432, 768
        try:
            from PIL import Image
            w, h = Image.open(paths[0]).size
        except Exception:
            pass
        areas = [(b[2] - b[0]) * (b[3] - b[1]) for b in t['boxes']]
        size = (sum(areas) / len(areas)) ** 0.5
        return (len(t['frames']) * size
                * _stability(t['boxes'], w, h)
                * _centrality(t['boxes'], w, h))

    tracks.sort(key=weight, reverse=True)
    return tracks


def subject_hint(paths, width=None):
    """从跟踪结果生成一句主体指向。返回 (hint, track) 或 ('', None)。"""
    if len(paths) < 3:
        return '', None
    tracks = track(paths)
    if not tracks:
        return '', None
    best = tracks[0]
    if len(best['frames']) < max(3, len(paths) // 3):
        return '', None
    boxes = best['boxes']
    cx = sum((b[0] + b[2]) / 2 for b in boxes) / len(boxes)
    W = width or 768
    pos = '左侧' if cx < W * 0.38 else ('右侧' if cx > W * 0.62 else '画面中部')
    frames = best['frames']
    span = '%d-%d' % (frames[0], frames[-1]) if len(frames) > 1 else str(frames[0])
    hint = '持续出现在第 %s 帧、位于%s的那辆车' % (span, pos)
    return hint, best