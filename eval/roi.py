# -*- coding: utf-8 -*-
"""车标 ROI 二次识别：把车头/车尾区域裁出来放大，再问一次品牌。

不做目标检测（本地没有检测器），用固定比例裁两块：中部、下部。
宁可漏，不可错——读不到就 unknown。
"""
from __future__ import annotations

import os

from PIL import Image

BOXES = {
    "mid": (0.20, 0.10, 0.80, 0.70),    # 车身中部偏上，常含前脸/尾标
    "low": (0.10, 0.45, 0.90, 0.98),    # 下部，常含格栅/车牌区域
}
TARGET_W = 900


def crops(path: str, outdir: str, tag: str) -> list:
    os.makedirs(outdir, exist_ok=True)
    im = Image.open(path).convert("RGB")
    w, h = im.size
    out = []
    for name, (x0, y0, x1, y1) in BOXES.items():
        box = (int(w * x0), int(h * y0), int(w * x1), int(h * y1))
        c = im.crop(box)
        if c.width < TARGET_W:
            c = c.resize((TARGET_W, int(c.height * TARGET_W / c.width)), Image.LANCZOS)
        dst = os.path.join(outdir, "%s_%s.jpg" % (tag, name))
        c.save(dst, quality=92)
        out.append((name, dst))
    return out
