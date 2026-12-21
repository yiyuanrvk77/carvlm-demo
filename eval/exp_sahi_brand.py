# -*- coding: utf-8 -*-
"""实验：切片检测（SAHI 思路）+ 主体裁图，能不能把「车标认不出」救回来。

病根：182 条里车标只认出 50.5%，很多是「车在画面里太小」。
做法：把整帧切成重叠小块分别过 YOLO，取最大的车框裁出来放大，再问车标；
      和现在「整帧只找最大车」做 A/B，看可读率有没有涨。

用法（需要 ARK_API_KEY）：
  python eval/exp_sahi_brand.py --limit 30
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from PIL import Image  # noqa: E402

import detector as DET  # noqa: E402
import metrics as M  # noqa: E402
import model as MODEL  # noqa: E402
import prompts as P  # noqa: E402

RUNS = ["b5run_all", "b5xrun", "b3run", "importrun", "import123"]
BASE_URL = os.environ.get("ARK_BASE_URL") or "https://maas.zhiruicx.com/token/v1"


def frames_of(run, cid, k=2):
    base = os.path.join(HERE, "results", run, "frames", cid)
    files = []
    if not os.path.isdir(base):
        return []
    for r_, _, fs in os.walk(base):
        for f in sorted(fs):
            if f.lower().endswith((".jpg", ".png")):
                files.append(os.path.join(r_, f))
    files = sorted(files)
    if not files:
        return []
    if len(files) <= k:
        return files
    step = len(files) / float(k)
    return [files[min(len(files) - 1, int(i * step))] for i in range(k)]


def load_unknown(limit=0):
    out, seen = [], set()
    for run in RUNS:
        for r in M.ok_rows(M.load_rows(run)):
            cid = str(r.get("id"))
            if cid in seen:
                continue
            seen.add(cid)
            f = M.evidence_flags(r)
            if f["brand_known"]:
                continue
            frames = frames_of(run, cid)
            if frames:
                out.append({"id": cid, "run": run, "frames": frames})
    return out[:limit] if limit else out


def crop_and_scale(path, box, name, target_w=640, margin=0.12):
    im = Image.open(path).convert("RGB")
    W, H = im.size
    x1, y1, x2, y2 = box
    mx, my = (x2 - x1) * margin, (y2 - y1) * margin
    x1, y1 = max(0, int(x1 - mx)), max(0, int(y1 - my))
    x2, y2 = min(W, int(x2 + mx)), min(H, int(y2 + my))
    if x2 - x1 < 24 or y2 - y1 < 24:
        return None
    crop = im.crop((x1, y1, x2, y2))
    if crop.width < target_w:
        crop = crop.resize((target_w, int(crop.height * target_w / crop.width)), Image.LANCZOS)
    outdir = os.path.join(ROOT, "_exp_sahi")
    os.makedirs(outdir, exist_ok=True)
    out = os.path.join(outdir, name + ".jpg")
    crop.save(out, quality=90)
    return out


def tiled_boxes(path, tile_ratio=0.55, stride_ratio=0.3, max_tiles=9):
    """整帧切重叠块，各块过 YOLO，框换算回原图坐标，按面积取前几个。"""
    im = Image.open(path).convert("RGB")
    W, H = im.size
    tw, th = int(W * tile_ratio), int(H * tile_ratio)
    sx, sy = max(1, int(W * stride_ratio)), max(1, int(H * stride_ratio))
    tmpdir = os.path.join(ROOT, "_exp_sahi")
    os.makedirs(tmpdir, exist_ok=True)
    boxes, n = [], 0
    for y in range(0, max(1, H - th + 1), sy):
        for x in range(0, max(1, W - tw + 1), sx):
            if n >= max_tiles:
                break
            tile = im.crop((x, y, min(W, x + tw), min(H, y + th)))
            tp = os.path.join(tmpdir, "tile_%02d.jpg" % n)
            tile.save(tp, quality=88)
            n += 1
            for b in DET.detect(tp):
                if b[5] not in DET.CAR_CLASSES.values():
                    continue
                boxes.append((b[0] + x, b[1] + y, b[2] + x, b[3] + y, b[4]))
        if n >= max_tiles:
            break
    boxes.sort(key=lambda b: -(b[2] - b[0]) * (b[3] - b[1]))
    return boxes[:3], n


def ask_brand(crops, model="doubao-seed-2-1-lite"):
    if not crops:
        return {"brand": "unknown", "tokens": 0, "text": "", "s": 0.0}
    msgs = P.build_brand_messages(crops)
    t0 = time.time()
    res = MODEL.call(msgs, model=model, base_url=BASE_URL, thinking_disabled=True)
    a = M.parse_answer(res.get("text") or "")
    return {"brand": str(a.get("brand") or "unknown"), "tokens": res.get("total_tokens") or 0,
            "text": (res.get("text") or "")[:200], "s": round(time.time() - t0, 2)}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=30)
    ap.add_argument("--out", default="sahi-车标实验-20261221.md")
    args = ap.parse_args(argv)
    if not os.environ.get("ARK_API_KEY"):
        print("缺 ARK_API_KEY")
        return 2
    cases = load_unknown(args.limit)
    print("车标 unknown 且本地有帧的用例：%d" % len(cases))
    rows = []
    base_ok = tile_ok = 0
    tok_base = tok_tile = 0
    for i, c in enumerate(cases, 1):
        crops_a = []
        for j, p in enumerate(c["frames"]):
            box, score = DET.biggest_car(p)
            if box:
                cp = crop_and_scale(p, box, "%s_a%d" % (c["id"], j))
                if cp:
                    crops_a.append((("car", str(round(score, 2))), MODEL.data_url(cp)))
        a = ask_brand(crops_a)
        crops_b = []
        ntile = 0
        for j, p in enumerate(c["frames"]):
            boxes, ntile = tiled_boxes(p)
            if boxes:
                b = boxes[0]
                cp = crop_and_scale(p, b[:4], "%s_b%d" % (c["id"], j))
                if cp:
                    crops_b.append((("tile", str(round(b[4], 2))), MODEL.data_url(cp)))
        b = ask_brand(crops_b)
        a_ok = a["brand"].lower() not in ("", "unknown", "none")
        b_ok = b["brand"].lower() not in ("", "unknown", "none")
        base_ok += 1 if a_ok else 0
        tile_ok += 1 if b_ok else 0
        tok_base += a["tokens"]
        tok_tile += b["tokens"]
        rows.append({"id": c["id"], "tiles": ntile, "a": a["brand"], "b": b["brand"],
                     "a_tok": a["tokens"], "b_tok": b["tokens"]})
        print("[%d/%d] %s 基线=%s 切片=%s（%d 块）" % (i, len(cases), c["id"], a["brand"], b["brand"], ntile))
    n = len(cases)
    L = ["# 切片检测救车标：A/B 实验（2026-12-21）", "",
         "- 样本：%d 条**车标 unknown** 且本地有帧的用例（每条 2 帧）" % n,
         "- 基线：整帧找最大车 → 裁图 → 问车标（现行做法）",
         "- 变体：整帧切 55%% 重叠块（最多 9 块）分别过 YOLO → 取最大车 → 裁图放大到 640 → 问车标",
         "",
         "| 口径 | 车标认出 | 比例 | tokens |",
         "|---|---|---|---|",
         "| 基线（整帧最大车） | %d/%d | %.1f%% | %d |" % (base_ok, n, 100.0 * base_ok / max(1, n), tok_base),
         "| **切片检测** | **%d/%d** | **%.1f%%** | %d |" % (tile_ok, n, 100.0 * tile_ok / max(1, n), tok_tile),
         "", "| 用例 | 切片数 | 基线车标 | 切片车标 |", "|---|---|---|---|"]
    for r in rows:
        L.append("| %s | %d | %s | %s |" % (r["id"], r["tiles"], r["a"], r["b"]))
    out = os.path.join(ROOT, args.out)
    open(out, "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("\n基线 %d/%d ｜ 切片 %d/%d" % (base_ok, n, tile_ok, n))
    print("已写 " + out)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
