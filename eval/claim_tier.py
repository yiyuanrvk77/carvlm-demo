# -*- coding: utf-8 -*-
"""A4 三档 claim 判档函数（纯函数，不接自动处置）。

档位挂在单条 claim 上：
  可确认 = 车牌/车位号绑定 + 车轮与车位线几何可见 + 多帧一致；
  疑似   = 只有 VLM 描述，或有绑定但缺几何/多帧一致；
  无法确认 = 主体冲突、平台线索与画面矛盾、或车标/车位号不可读。

导出保留原二值判定，tier 只是新增列；本模块不改变任何二值结论。
"""
from __future__ import annotations

TIERS = ("可确认", "疑似", "无法确认")


def assign_tier(*, subject_evidence: bool, binding: bool, geometry: bool, multi_frame: bool,
                conflict: bool = False, platform_contradiction: bool = False):
    """返回 (tier, reasons)。判档顺序：冲突/矛盾先降无法确认，再判可确认三条件，最后疑似。"""
    if conflict:
        return "无法确认", ["主体冲突未解决"]
    if platform_contradiction:
        return "无法确认", ["平台线索与画面观察矛盾"]
    if binding and geometry and multi_frame:
        return "可确认", ["车牌/车位号绑定", "车轮-车位线几何可见", "多帧一致"]
    if binding and not geometry:
        return "疑似", ["有车牌/车位号绑定", "缺车轮-车位线几何"]
    if binding and geometry and not multi_frame:
        return "疑似", ["有绑定和几何", "多帧一致性不足"]
    if subject_evidence:
        return "疑似", ["只有 VLM 描述或硬绑定不足", "未达到可确认三条件"]
    return "无法确认", ["主体不可识别或车标/车位号不可读"]


def export_row(claim, signals, binary_verdict, tier, reasons):
    """导出列：原二值 + 新增档位/原因；二进制结论不因 tier 改变。"""
    return {
        "claim_id": claim.get("claim_id"),
        "claim_text": claim.get("text") or "",
        "source": claim.get("source") or "",
        "source_type": claim.get("source_type") or "",
        "binary_verdict": binary_verdict,
        "tier": tier,
        "tier_reason": list(reasons or []),
        "subject_binding": signals.get("binding") or "none",
        "binding_value": signals.get("binding_value"),
        "subject_label": signals.get("subject_label"),
        "geometry_visible": bool(signals.get("geometry")),
        "multi_frame": bool(signals.get("multi_frame")),
        "conflict": bool(signals.get("conflict")),
        "platform_contradiction": bool(signals.get("platform_contradiction")),
    }


def tier_distribution(rows):
    out = {t: 0 for t in TIERS}
    for row in rows:
        t = row.get("tier")
        if t in out:
            out[t] += 1
    return out
