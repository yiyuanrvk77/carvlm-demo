# -*- coding: utf-8 -*-
"""按问题类型生成帧预算建议；不直接改 run.py 的线上路径。

目的：把“全局加帧”改成“按证据需求分配帧”。
当前只做规划与 A/B 记录，默认决策预算仍由 run.py 参数控制。
"""
from __future__ import annotations


def _clip(n, lo, hi):
    return max(lo, min(hi, int(n)))


def choose_frame_policy(case=None, duration_s=None, scene=None, signals=None):
    """返回 decision/summary 两条帧策略。

    signals 可包含：
      stopped, line_contact, lane_change, parking_scene, text_heavy, long_video
    """
    case = case or {}
    signals = dict(signals or {})
    dur = float(duration_s if duration_s is not None else (case.get("duration_s") or 0) or 0)
    scene = str(scene or case.get("scene") or "").strip()
    parking = bool(signals.get("parking_scene")) or ("停车" in scene) or ("车库" in scene)
    dynamic = bool(signals.get("lane_change")) or bool(signals.get("stopped") is False and signals.get("lane_contact"))
    geometry = bool(signals.get("stopped")) or bool(signals.get("line_contact")) or parking
    if geometry:
        mode = "parking_geometry"
        decision_budget = _clip(6 + (2 if dur >= 30 else 0), 6, 8)
        pair_count = 2 if decision_budget >= 6 else 1
        reason = "停车几何优先：轮位-线-车身关系需要成对连续帧"
    elif dynamic:
        mode = "dynamic_sequence"
        decision_budget = _clip(8 + (2 if dur >= 30 else 0), 8, 10)
        pair_count = 0
        reason = "动态违规优先：需要事件前后连续帧，单帧不够"
    else:
        mode = "general"
        decision_budget = 6
        pair_count = 0
        reason = "常规判定：保持 6 帧，不全局加密度"
    summary_budget = _clip(12 + (4 if dur >= 60 else 0), 12, 16)
    if signals.get("text_heavy"):
        summary_budget = _clip(summary_budget + 2, 12, 18)
    return {
        "mode": mode,
        "reason": reason,
        "decision": {
            "budget": decision_budget,
            "pair_count": pair_count,
            "max_side": 0,
            "allow_global_density_increase": False,
        },
        "summary": {
            "budget": summary_budget,
            "strategy": "shot_or_uniform",
        },
        "cost_guard": {
            "max_frames_total": decision_budget + summary_budget,
            "fallback_budget": 6,
        },
    }


def plan_from_case(case):
    return choose_frame_policy(case=case, duration_s=case.get("duration_s"),
                               scene=case.get("scene"), signals=case.get("signals"))
