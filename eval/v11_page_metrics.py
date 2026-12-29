# -*- coding: utf-8 -*-
"""v11 证据页的摘要侧检查：断句、冗余、ASR 引用、品牌可追溯、帧号口径。"""
from __future__ import annotations

import re

SENTENCE_END = "。！？；.!?;"


def end_complete(text):
    t = str(text or "").rstrip()
    return bool(t) and t[-1] in SENTENCE_END


def redundancy_pct(text):
    t = str(text or "")
    grams = [t[i:i + 8] for i in range(max(0, len(t) - 7))]
    if not grams:
        return 0.0
    return round(100.0 * (1 - len(set(grams)) / len(grams)), 1)


def asr_facts(event_pack, limit=8):
    return [t for t in ((event_pack or {}).get("timeline") or []) if t.get("source") == "asr"][:limit]


def asr_used(text, asr):
    """摘要里是否真的用了口播内容：要求至少 6 字原文连续命中。"""
    t = str(text or "")
    for item in asr or []:
        s = str(item.get("text") or "").strip()
        if len(s) < 6:
            continue
        if any(s[i:i + 10] in t for i in range(len(s) - 9)):
            return True
        if "口播" in t and any(s[i:i + 6] in t for i in range(len(s) - 5)):
            return True
    return False


def brand_trace(event_pack, machine_facts, limit=8):
    """把平台品牌候选对齐到「带帧的视觉/OCR 事实」，给出帧 + 依据 + 来源。

    依据优先取平台逐帧事实（event_pack.timeline，通常 source=visual/frame_ocr_carvlm），
    这些事实带 frame；摘要自己的 machine_facts 兜底。没有带帧事实时 basis 为空，
    页面会标「摘要未给帧级依据」，按规则摘要不应点名该品牌。
    """
    facts = []
    for fact in ((event_pack or {}).get("timeline") or []):
        if fact.get("frame") is not None:
            facts.append({"frame": fact.get("frame"), "time_s": fact.get("time_s"),
                          "source": fact.get("source") or "", "text": fact.get("text") or "", "from": "timeline"})
    for fact in machine_facts or []:
        if fact.get("frame") is not None:
            facts.append({"frame": fact.get("frame"), "time_s": fact.get("time_s"),
                          "source": fact.get("source") or "", "text": fact.get("text") or "", "from": "summary"})
    trace = []
    for cand in ((event_pack or {}).get("brand_candidates") or [])[:limit]:
        names = [str(n) for n in (cand.get("brands") or []) if str(n)]
        raw = str(cand.get("raw") or "").strip()
        keys = names + ([raw] if raw else [])
        hits = []
        seen = set()
        for fact in facts:
            text = str(fact.get("text") or "")
            if any(k and k in text for k in keys):
                flag = (fact["frame"], text[:40])
                if flag in seen:
                    continue
                seen.add(flag)
                hits.append(fact)
        basis = []
        for fact in hits[:2]:
            basis.append("%s 帧%s（%ss）：%s" % (fact["source"] or "fact", fact.get("frame"), fact.get("time_s"), str(fact.get("text"))[:90]))
        trace.append({
            "name": "/".join(names) or raw or "（未命名品牌线索）",
            "status": cand.get("status") or "",
            "platform_evidence": cand.get("evidence") or "平台未提供逐条依据（仅标题/平台摘要提及）",
            "basis": basis,
        })
    return trace


def duplicated_time_frames(event_pack):
    times = {}
    for ref in (((event_pack or {}).get("engineering") or {}).get("frame_refs") or []):
        try:
            t = round(float(ref.get("time_s")), 2)
            times.setdefault(t, []).append(int(ref.get("frame_index")))
        except (TypeError, ValueError):
            continue
    return {t: fs for t, fs in times.items() if len(fs) > 1}


def duplicated_time_citations(text, event_pack):
    """摘要里是否同时引用了同时间戳的两帧（可读性差，不是错误）。"""
    times = duplicated_time_frames(event_pack)
    cited = {int(m.group(1)) for m in re.finditer(r"帧(\d+)（", str(text or ""))}
    return {t: fs for t, fs in times.items() if len([f for f in fs if f in cited]) > 1}


def frame_contract_note(report, rows):
    lo = hi = None
    dup_cases = 0
    for case in (report or {}).get("cases") or []:
        eng = ((((rows or {}).get(case.get("id")) or {}).get("event_pack") or {}).get("engineering") or {})
        frames = (eng.get("frame_contract") or {}).get("valid_returned_frames") or []
        if frames:
            lo = min(frames) if lo is None else min(lo, min(frames))
            hi = max(frames) if hi is None else max(hi, max(frames))
        if duplicated_time_frames({"engineering": eng}):
            dup_cases += 1
    total = len((report or {}).get("cases") or [])
    if lo is None:
        return "帧号口径：按平台返回 frames[].frame_index 引用；本批未记录帧范围。"
    return ("帧号口径：按平台返回 frames[].frame_index 引用（本批实测 %s 起，范围 %s–%s；契约要求按返回值、不假设起点），摘要里的 帧N 即该值。%d/%d 条有同时间戳的两帧（封面/首帧重复时间），只作可读性提示，不是编号错误。"
            % (lo, lo, hi, dup_cases, total))