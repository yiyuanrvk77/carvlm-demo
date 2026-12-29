# -*- coding: utf-8 -*-
"""修复被旧版 sanitize_human_summary 截断的帧引用。

旧版 refresh_summaries.sanitize_human_summary 里的裸帧号正则会把多位数帧号
截断（帧10（10.67s）→ 部分画面0（10.67s））。本脚本按“时间 + 末位帧号”
把残片还原成 帧N（X.Xs）；对不上任何实际选帧的残片直接删除（它本来就不该被引用）。

用法：
  python eval/repair_frame_citations.py --results eval/results_sum45_v11_frame_refs/results.jsonl --apply
"""
from __future__ import annotations

import argparse
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

FRAGMENT_RE = re.compile(r"\u90e8\u5206\u753b\u9762\s*(\d+)\s*\uff08\s*([0-9]+(?:\.[0-9]+)?)\s*s\s*\uff09")


def frame_pool(row):
    eng = ((row.get("event_pack") or {}).get("engineering") or {})
    out = []
    for ref in eng.get("frame_refs") or []:
        try:
            out.append((int(ref.get("frame_index")), float(ref.get("time_s"))))
        except (TypeError, ValueError):
            continue
    return out


def repair_text(text, pool, tol=0.51):
    fixed, dropped, unresolved = [], [], []

    def _sub(match):
        digit = int(match.group(1))
        stamp = match.group(2)
        try:
            t = float(stamp)
        except ValueError:
            unresolved.append(match.group(0))
            return match.group(0)
        near = [fi for fi, ft in pool if abs(ft - t) <= tol]
        hit = [fi for fi in near if fi % 10 == digit]
        if len(hit) == 1:
            fixed.append((match.group(0), "\u5e27%d\uff08%ss\uff09" % (hit[0], stamp)))
            return "\u5e27%d\uff08%ss\uff09" % (hit[0], stamp)
        # 对不上实际选帧：连同后面的逗号一起删掉，句子仍然通顺。
        dropped.append({"fragment": match.group(0), "pool_frames_at_time": near})
        return "\x00DROP\x00"

    out = FRAGMENT_RE.sub(_sub, text)
    if "\x00DROP\x00" in out:
        out = re.sub(r"\x00DROP\x00[\uff0c,]", "", out)
        out = out.replace("\x00DROP\x00", "")
    return out, fixed, dropped, unresolved


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default=os.path.join(HERE, "results_sum45_v11_frame_refs", "results.jsonl"))
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args(argv)
    rows = [json.loads(line) for line in open(args.results, encoding="utf-8") if line.strip()]
    total_fixed = total_dropped = 0
    detail = {}
    for row in rows:
        summary = row.get("summary") or {}
        text = str(summary.get("human_summary") or "")
        if "\u90e8\u5206\u753b\u9762" not in text:
            continue
        pool = frame_pool(row)
        fixed_text, fixed, dropped, unresolved = repair_text(text, pool)
        if fixed or dropped or unresolved:
            detail[row.get("id")] = {"fixed": [list(x) for x in fixed], "dropped": dropped, "unresolved": unresolved}
            total_fixed += len(fixed)
            total_dropped += len(dropped)
            summary["human_summary"] = fixed_text
    print(json.dumps({"rows": len(rows), "fixed": total_fixed, "dropped": total_dropped,
                      "cases": len(detail), "detail": detail}, ensure_ascii=False, indent=1))
    if args.apply:
        with open(args.results, "w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print("applied")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())