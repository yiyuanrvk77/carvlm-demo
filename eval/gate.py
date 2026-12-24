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


# 抽样帧数：原来只取首/中/尾 3 帧，车只在中间某几帧出现时会被误杀。
# 改成最多看 8 帧（均匀 + 首尾），代价是多跑几次检测（毫秒级）。
SAMPLE_N = int(os.environ.get("CARVLM_GATE_SAMPLE_N", "8") or 8)
# 车够大时可以放宽清晰度：387px 的车即使模糊到 31.6，也比 120px 的清晰车更好判
BIG_CAR_PX = int(os.environ.get("CARVLM_GATE_BIG_CAR_PX", "300") or 300)
BIG_CAR_SHARP_RATIO = float(os.environ.get("CARVLM_GATE_BIG_CAR_SHARP_RATIO", "0.6") or 0.6)


def check(paths, allow_bypass=False, min_car_px=None, min_sharp=None):
    """返回 {'ok','reason','max_car_px','sharp','bypassed','bypass_reason'}。

    allow_bypass=True 时：只要还有 >=2 帧，即使车小/糊也放行，但标 bypassed=True
    并保留 bypass_reason —— 让下游能单独统计「降级放行」的收益与风险，而不是
    直接判 insufficient 造成必然 FN。
    """
    car_px = MIN_CAR_PX if min_car_px is None else int(min_car_px)
    sharp_min = MIN_SHARP if min_sharp is None else float(min_sharp)
    if len(paths) < MIN_FRAMES:
        return {'ok': False, 'reason': 'too_few_frames', 'max_car_px': 0, 'sharp': 0.0,
                'bypassed': False, 'bypass_reason': ''}

    import numpy as np
    from PIL import Image

    import detector as DET

    def sharp_of(im):
        a = np.asarray(im, dtype=np.float32)
        if a.shape[0] < 3 or a.shape[1] < 3:
            return 0.0
        lap = (-4 * a[1:-1, 1:-1] + a[:-2, 1:-1] + a[2:, 1:-1] + a[1:-1, :-2] + a[1:-1, 2:])
        return float(lap.var())

    # 均匀抽 SAMPLE_N 帧（含首尾）：车可能只在中间某段出现
    n = len(paths)
    if n <= SAMPLE_N:
        idx = list(range(n))
    else:
        idx = sorted({round(j * (n - 1) / (SAMPLE_N - 1)) for j in range(SAMPLE_N)})
    sample = [paths[i] for i in idx]
    # 判据：**任意一帧**同时满足「车够大」和「够清晰」就放行。
    # 不能只取“最大车框”那一帧再判清晰度——大而糊的帧会把小而清的帧挤掉
    # （b5-19：3 帧抽样 211px/64.7 通过，8 帧抽样反而选了 395px/41.3 被误杀）。
    best_px, best_sharp = 0, 0.0          # 全样本最大车框 / 最高清晰度（仅用于诊断输出）
    best_ok_px, best_ok_sharp = 0, 0.0    # 同时满足两个门的最好一组
    any_ok = False
    for p in sample:
        try:
            im = Image.open(p).convert("L")
        except Exception:
            continue
        W, H = im.size
        for x1, y1, x2, y2, score, cls in DET.detect_robust(p):
            if cls not in ("car", "bus", "truck"):
                continue
            w = int(x2 - x1)
            box = (max(0, int(x1)), max(0, int(y1)), min(W, int(x2)), min(H, int(y2)))
            if box[2] - box[0] < 2 or box[3] - box[1] < 2:
                continue
            sharp = sharp_of(im.crop(box))
            if w > best_px:
                best_px = w
            if sharp > best_sharp:
                best_sharp = sharp
            eff_sharp = sharp if w < BIG_CAR_PX else sharp_min * BIG_CAR_SHARP_RATIO
            if w >= car_px and sharp >= eff_sharp:
                any_ok = True
                if w > best_ok_px:
                    best_ok_px, best_ok_sharp = w, sharp
    # FULL_SCAN: 抽样帧里没车时，再全量扫一遍：车可能只出现在没被抽到的几帧里
    # （b5-40：16 帧里只有 m_12 有车，8 帧均匀抽样正好跳过它）
    if not any_ok and len(paths) > len(sample):
        for p in paths:
            if p in sample:
                continue
            try:
                im = Image.open(p).convert("L")
            except Exception:
                continue
            W, H = im.size
            for x1, y1, x2, y2, score, cls in DET.detect_robust(p):
                if cls not in ("car", "bus", "truck"):
                    continue
                w = int(x2 - x1)
                box = (max(0, int(x1)), max(0, int(y1)), min(W, int(x2)), min(H, int(y2)))
                if box[2] - box[0] < 2 or box[3] - box[1] < 2:
                    continue
                sharp = sharp_of(im.crop(box))
                if w > best_px:
                    best_px = w
                if sharp > best_sharp:
                    best_sharp = sharp
                eff_sharp = sharp if w < BIG_CAR_PX else sharp_min * BIG_CAR_SHARP_RATIO
                if w >= car_px and sharp >= eff_sharp:
                    any_ok = True
                    if w > best_ok_px:
                        best_ok_px, best_ok_sharp = w, sharp
        best_sharp = round(best_sharp, 1)

    if any_ok:
        return {"ok": True, "reason": "", "max_car_px": best_ok_px,
                "sharp": round(best_ok_sharp, 1), "bypassed": False, "bypass_reason": ""}
    best_px, best_sharp = best_px, round(best_sharp, 1)
    reason = ''
    if best_px <= 0:
        reason = 'no_car_detected'
    elif best_px < car_px:
        reason = 'subject_too_small'
    elif best_sharp < sharp_min:
        reason = 'too_blurry'
    if not reason:
        return {'ok': True, 'reason': '', 'max_car_px': best_px, 'sharp': round(best_sharp, 1),
                'bypassed': False, 'bypass_reason': ''}
    if allow_bypass:
        return {'ok': True, 'reason': reason, 'max_car_px': best_px, 'sharp': round(best_sharp, 1),
                'bypassed': True, 'bypass_reason': reason}
    return {'ok': False, 'reason': reason, 'max_car_px': best_px, 'sharp': round(best_sharp, 1),
            'bypassed': False, 'bypass_reason': ''}

def score_frame(path):
    """返回单帧的 (car_px, sharp)；检测不到车返回 (0, 全图清晰度)。"""
    import numpy as np
    from PIL import Image
    import detector as DET

    try:
        im = Image.open(path).convert("L")
    except Exception:
        return 0, 0.0
    W, H = im.size
    a = np.asarray(im, dtype=np.float32)
    if a.shape[0] < 3 or a.shape[1] < 3:
        return 0, 0.0
    lap = (-4 * a[1:-1, 1:-1] + a[:-2, 1:-1] + a[2:, 1:-1] + a[1:-1, :-2] + a[1:-1, 2:])
    full_sharp = float(lap.var())
    best_px, best_sharp = 0, 0.0
    for x1, y1, x2, y2, score, cls in DET.detect_robust(path):
        if cls not in ("car", "bus", "truck"):
            continue
        w = int(x2 - x1)
        box = (max(0, int(x1)), max(0, int(y1)), min(W, int(x2)), min(H, int(y2)))
        if box[2] - box[0] < 2 or box[3] - box[1] < 2:
            continue
        b = np.asarray(im.crop(box), dtype=np.float32)
        if b.shape[0] < 3 or b.shape[1] < 3:
            continue
        bl = (-4 * b[1:-1, 1:-1] + b[:-2, 1:-1] + b[2:, 1:-1] + b[1:-1, :-2] + b[1:-1, 2:])
        sh = float(bl.var())
        if w > best_px or (w == best_px and sh > best_sharp):
            best_px, best_sharp = w, sh
    if best_px == 0:
        return 0, round(full_sharp, 1)
    return best_px, round(best_sharp, 1)


def rank(paths, budget, min_car_px=None, min_sharp=None):
    """按 是否过门 → 清晰度 → 车框大小 排序，返回前 budget 个路径。

    准入门失败时用它从全部帧里挑出模型真能看清的帧，
    而不是直接判 insufficient 造成必然 FN。
    """
    car_px = MIN_CAR_PX if min_car_px is None else int(min_car_px)
    sharp_min = MIN_SHARP if min_sharp is None else float(min_sharp)
    scored = []
    for p in paths:
        px, sh = score_frame(p)
        ok = bool(px >= car_px and sh >= sharp_min)
        scored.append((ok, sh, px, p))
    scored.sort(key=lambda x: (x[0], x[1], x[2]), reverse=True)
    picked = [x[3] for x in scored[:budget]]
    detail = [{"ok": x[0], "sharp": x[1], "car_px": x[2]} for x in scored[:budget]]
    return picked, detail
