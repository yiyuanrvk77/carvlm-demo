# -*- coding: utf-8 -*-
"""实验二：车标读不出，是「框不准」还是「像素不够」？

A/B 一：整帧 vs 切片检测（SAHI 思路）→ 都是 1/30，说明框不是瓶颈。
本实验：同一批车标 unknown 的用例，比对「现行 768px 抽帧」和「原生分辨率帧」
        圈主体裁图后的车标可读率——如果原生帧明显更好，说明要改的是抽帧分辨率，
        不是检测算法。

用法（需要 ARK_API_KEY，且用例有本地视频）：
  python eval/exp_native_brand.py --limit 30
"""
from __future__ import annotations

import argparse
import glob
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from PIL import Image  # noqa: E402

import detector as DET  # noqa: E402
import frames as F  # noqa: E402
import metrics as M  # noqa: E402
import model as MODEL  # noqa: E402
import prompts as P  # noqa: E402
import exp_sahi_brand as EX  # noqa: E402

RUNS = EX.RUNS
VIDEO_DIRS = [os.path.join(HERE, "videos", d) for d in ("b5", "b5x", "car30", "p0", "")]


def find_video(cid):
    for d in VIDEO_DIRS:
        p = os.path.join(d, cid + ".mp4")
        if os.path.exists(p):
            return p
    return None


def native_frames(vid, k=3):
    """按 15%/50%/85% 时间点抽原生分辨率帧。"""
    try:
        dur = F.probe(vid)["duration_s"]
    except Exception:
        return []
    outdir = os.path.join(ROOT, "_exp_native")
    os.makedirs(outdir, exist_ok=True)
    outs = []
    for i, frac in enumerate([0.15, 0.5, 0.85][:k]):
        t = max(0.2, min(dur - 0.2, dur * frac))
        p = os.path.join(outdir, "%s_n%d.jpg" % (os.path.basename(vid)[:-4], i))
        try:
            F.extract_native(vid, t, p)
        except Exception:
            continue
        if os.path.exists(p):
            outs.append(p)
    return outs


def crops_from(frames, tag, target=640):
    crops = []
    for j, p in enumerate(frames):
        box, score = DET.biggest_car(p, margin=0.12)
        if not box:
            continue
        cp = EX.crop_and_scale(p, box, "%s_%s%d" % (tag, os.path.basename(p)[:-4], j), target_w=target)
        if cp:
            crops.append((("car", str(round(score, 2))), MODEL.data_url(cp)))
    return crops


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=30)
    ap.add_argument("--out", default="原生帧-车标实验-20261221.md")
    args = ap.parse_args(argv)
    if not os.environ.get("ARK_API_KEY"):
        print("缺 ARK_API_KEY")
        return 2
    cases = []
    for c in EX.load_unknown(0):
        vid = find_video(c["id"])
        if vid:
            cases.append({"id": c["id"], "vid": vid, "frames768": c["frames"]})
    cases = cases[:args.limit]
    print("车标 unknown 且有本地视频的用例：%d" % len(cases))
    rows = []
    ok768 = oknative = 0
    for i, c in enumerate(cases, 1):
        a = EX.ask_brand(crops_from(c["frames768"], c["id"] + "_768", target=768))
        nat = native_frames(c["vid"])
        b = EX.ask_brand(crops_from(nat, c["id"] + "_nat", target=640))
        a_ok = a["brand"].lower() not in ("", "unknown", "none")
        b_ok = b["brand"].lower() not in ("", "unknown", "none")
        ok768 += 1 if a_ok else 0
        oknative += 1 if b_ok else 0
        rows.append({"id": c["id"], "f768": a["brand"], "fnat": b["brand"],
                     "nat_frames": len(nat), "a_tok": a["tokens"], "b_tok": b["tokens"]})
        print("[%d/%d] %s 768px=%s 原生=%s" % (i, len(cases), c["id"], a["brand"], b["brand"]))
    n = len(cases)
    L = ["# 原生分辨率 vs 768px：车标可读率 A/B（2026-12-21）", "",
         "- 样本：%d 条车标 unknown、有本地视频的用例（各 2-3 帧）" % n,
         "- 两种口径都是「YOLO 找最大车 → 裁图 → 放大到 640 → 问车标」，只有**源帧分辨率**不同",
         "",
         "| 源帧 | 车标认出 | 比例 |",
         "|---|---|---|",
         "| 现行：768px 抽帧 | %d/%d | %.1f%% |" % (ok768, n, 100.0 * ok768 / max(1, n)),
         "| **原生分辨率帧** | **%d/%d** | **%.1f%%** |" % (oknative, n, 100.0 * oknative / max(1, n)),
         "", "| 用例 | 768px | 原生 | 原生帧数 |", "|---|---|---|---|"]
    for r in rows:
        L.append("| %s | %s | %s | %d |" % (r["id"], r["f768"], r["fnat"], r["nat_frames"]))
    out = os.path.join(ROOT, args.out)
    open(out, "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("\n768px %d/%d ｜ 原生 %d/%d" % (ok768, n, oknative, n))
    print("已写 " + out)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
