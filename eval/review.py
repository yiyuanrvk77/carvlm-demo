# -*- coding: utf-8 -*-
"""证据不稳 -> unknown + 人工复核队列。

为什么不投票：实测 2 跑就 48–50s，打穿 30s；而且按精确 key 投票，side 一翻转就全丢。
更便宜的做法是单跑，把“说不准”的案例标出来，进人工队列。
"""
from __future__ import annotations

from collections import defaultdict

KEYWORDS = ("通道", "斑马线", "车位线", "压线", "跨位", "盲道", "网格线", "消防通道")


def assess(answer):
    reasons = []
    if not isinstance(answer, dict):
        return {"uncertain": True, "reasons": ["empty_answer"]}
    geom = answer.get("geometry") or {}
    wl = geom.get("wheel_line") or []
    facts = answer.get("facts") or []
    quotes = " ".join(str(f.get("quote") or "") for f in facts if isinstance(f, dict))

    if geom.get("slot_lines_visible") is True and not wl:
        reasons.append("slot_visible_no_wheel_line")

    by = defaultdict(set)
    for w in wl:
        if isinstance(w, dict):
            by[(str(w.get("wheel") or "?"), str(w.get("line") or "?"))].add(str(w.get("side") or "?"))
    for (wheel, line), sides in by.items():
        if len(sides) > 1:
            reasons.append("side_conflict:%s/%s" % (wheel, line))

    if geom.get("boundary_relation") == "crossing" and wl and all(
            isinstance(w, dict) and w.get("side") == "线内" for w in wl):
        reasons.append("relation_vs_evidence")

    # 低置信只有在“已经给了 wheel_line 证据”时才值得入队；
    # 单独的低置信在 162 条金标上队列精确率只有 9.6%，是噪音主力。
    conf = answer.get("confidence")
    if wl and isinstance(conf, (int, float)) and conf < 0.4:
        reasons.append("low_confidence")

    if not wl and any(k in quotes for k in KEYWORDS):
        reasons.append("keyword_without_wheel_line")

    # 车位分隔线 线上/线外：类型在「压线 / 占两个车位」之间摇摆（4 例类型错全来自这里），
    # 有没有违规不受影响，把"是哪一类"交人工定（实测 8/182 = 4.4% 入队）。
    if any(isinstance(w, dict) and "分隔线" in str(w.get("line") or "")
           and str(w.get("side") or "") in ("线上", "线外") for w in wl):
        reasons.append("parking_type_uncertain")

    if any(isinstance(w, dict) and ("斑马" in str(w.get("line") or "") or
                                    "人行横道" in str(w.get("line") or "")) for w in wl):
        reasons.append("crosswalk_inside")

    return {"uncertain": bool(reasons), "reasons": sorted(set(reasons))}
