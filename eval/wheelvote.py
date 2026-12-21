# -*- coding: utf-8 -*-
"""多跑投票：同一批帧跑 N 次，wheel_line 按 (wheel,line,side) 取多数。

为什么需要：c30-08 同视频同提示词，一次给 6 条通道线、一次 0 条。单次输出不能当结论。
"""
from __future__ import annotations

from collections import defaultdict


def merge(answers: list):
    """answers: 多次调用的解析结果。返回 (merged_answer, stats)。"""
    n = len(answers)
    need = n // 2 + 1
    counts, frames = defaultdict(int), defaultdict(set)
    for a in answers:
        geom = a.get("geometry") or {}
        seen = set()
        for w in (geom.get("wheel_line") or []):
            if not isinstance(w, dict):
                continue
            key = (str(w.get("wheel") or "?"), str(w.get("line") or "?"), str(w.get("side") or "?"))
            if key in seen:
                continue
            seen.add(key)
            counts[key] += 1
            try:
                frames[key].add(int(w.get("frame")))
            except Exception:
                pass
    kept = [k for k, c in counts.items() if c >= need]
    entries = []
    for k in kept:
        for fr in sorted(frames[k]):
            entries.append({"wheel": k[0], "line": k[1], "side": k[2], "frame": fr})
    sides = {k[2] for k in kept}
    if "线外" in sides or "线上" in sides:
        rel = "crossing"
    elif sides == {"线内"}:
        rel = "inside"
    else:
        rel = "unknown"
    merged = dict(answers[0])
    geom = dict(answers[0].get("geometry") or {})
    geom["wheel_line"] = entries
    geom["boundary_relation"] = rel
    merged["geometry"] = geom
    return merged, {"runs": n, "need": need, "kept": len(kept),
                    "dropped": len(counts) - len(kept), "entries": len(entries), "relation": rel}
