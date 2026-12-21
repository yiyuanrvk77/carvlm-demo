# -*- coding: utf-8 -*-
"""主体大图：把目标车裁出来放大，再送模型。

为什么要做：整帧里目标车只占很小一块，模型看不清车位线/车轮关系；
裁大图放大后，同样的模型能多看到细节。注意这与“车标 ROI”不是一回事——
车标 ROI 已证伪，整车大图没试过。
"""
from __future__ import annotations

import os

from PIL import Image

MIN_W = 900
MAX_SCALE = 2.5


def crop_one(path, box, dst, margin=0.05, min_w=MIN_W, max_scale=MAX_SCALE):
    im = Image.open(path).convert('RGB')
    W, H = im.size
    x1, y1, x2, y2 = box
    mx, my = (x2 - x1) * margin, (y2 - y1) * margin
    x1, y1 = max(0, int(x1 - mx)), max(0, int(y1 - my))
    x2, y2 = min(W, int(x2 + mx)), min(H, int(y2 + my))
    if x2 - x1 < 40 or y2 - y1 < 40:
        return None
    c = im.crop((x1, y1, x2, y2))
    scale = min(max_scale, max(1.0, min_w / float(c.width)))
    if scale > 1.0:
        c = c.resize((int(c.width * scale), int(c.height * scale)), Image.LANCZOS)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    c.save(dst, quality=92)
    return dst


def crop_subject(paths, subject, outdir, margin=0.05):
    """paths: 全部帧路径（0 基下标）。subject 的 frames 是 1 基帧号。

    返回 [(frame_no, 1基, crop_path)]，只含主体 track 出现的帧。
    """
    boxes = subject.get('boxes') or []
    idxs = subject.get('frames') or []
    out = []
    for k, fno in enumerate(idxs):
        if k >= len(boxes):
            break
        i = int(fno) - 1
        if i < 0 or i >= len(paths):
            continue
        dst = os.path.join(outdir, 'c%03d.jpg' % i)
        got = crop_one(paths[i], boxes[k], dst, margin=margin)
        if got:
            out.append((int(fno), got))
    return out
