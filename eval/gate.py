# -*- coding: utf-8 -*-
"""输入准入：车太小、画面太糊、帧太少，就别送模型了。

判据都是可算的物理量，不看模型心情：
  - 帧数 >= 2
  - 车辆框最大宽度 >= 110px（在 768 宽帧上约 14% 画面）
  - 车辆区域拉普拉斯方差 >= 45（低于这个基本是糊的）
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

MIN_FRAMES = 2
MIN_CAR_PX = 110
MIN_SHARP = 45.0


def check(paths):
    """返回 {'ok': bool, 'reason': str, 'max_car_px': int, 'sharp': float}。"""
    if len(paths) < MIN_FRAMES:
        return {'ok': False, 'reason': 'too_few_frames', 'max_car_px': 0, 'sharp': 0.0}

    import numpy as np
    from PIL import Image

    import detector as DET

    def sharp_of(im):
        a = np.asarray(im, dtype=np.float32)
        if a.shape[0] < 3 or a.shape[1] < 3:
            return 0.0
        lap = (-4 * a[1:-1, 1:-1] + a[:-2, 1:-1] + a[2:, 1:-1] + a[1:-1, :-2] + a[1:-1, 2:])
        return float(lap.var())

    # 首/中/尾各取一帧：车可能只在后半段出现，只抽两帧会误杀
    idx = sorted({0, len(paths) // 2, len(paths) - 1})
    sample = [paths[i] for i in idx]
    best_px, best_sharp = 0, 0.0
    for p in sample:
        try:
            im = Image.open(p).convert("L")
        except Exception:
            continue
        W, H = im.size
        for x1, y1, x2, y2, score, cls in DET.detect(p):
            if cls not in ("car", "bus", "truck"):
                continue
            w = int(x2 - x1)
            if w < best_px:
                continue
            box = (max(0, int(x1)), max(0, int(y1)), min(W, int(x2)), min(H, int(y2)))
            if box[2] - box[0] < 2 or box[3] - box[1] < 2:
                continue
            sharp = sharp_of(im.crop(box))
            if w > best_px or (w == best_px and sharp > best_sharp):
                best_px, best_sharp = w, sharp
    if best_px < MIN_CAR_PX:
        return {'ok': False, 'reason': 'subject_too_small', 'max_car_px': best_px, 'sharp': round(best_sharp, 1)}
    if best_sharp < MIN_SHARP:
        return {'ok': False, 'reason': 'too_blurry', 'max_car_px': best_px, 'sharp': round(best_sharp, 1)}
    return {'ok': True, 'reason': '', 'max_car_px': best_px, 'sharp': round(best_sharp, 1)}