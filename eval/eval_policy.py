# -*- coding: utf-8 -*-
"""评测与流程硬约束：把 10.3 的踩坑写成可执行断言。

这里不替代人做内容判断，只拦「会用错数据/把不稳定结果当结论/把摘要做成判定的附庸」
这类工程错误。所有对外指标和摘要评测都应先过这里的断言。
"""
from __future__ import annotations

from collections import Counter
import re
from typing import Any, Iterable

MIN_RUNS = 3
SUMMARY_MISSING = "画面未呈现"
SUMMARY_SLOTS = {
    "what_happened": "发生了什么（按时间段）",
    "brands_models": "涉及哪些品牌和产品（主体车、他车、门店、产品）",
    "location": "在哪（道路/停车场/出入口/店铺等）",
    "disposition": "是否需投诉/处置",
}
SOURCE_TYPES = {"visual", "ocr", "audio", "title_metadata", "platform_metadata", "none"}
SOURCE_ALIASES = {
    "on_screen_text": "ocr", "subtitle": "ocr", "screen_text": "ocr",
    "audio_transcript": "audio", "asr": "audio",
    "title": "title_metadata", "caption": "title_metadata",
    "platform": "platform_metadata",
}


class PolicyViolation(RuntimeError):
    """口径被绕过时抛出；调用方应统一映射为 exit 2。"""


def vote_runs(row: dict) -> int:
    wv = (row or {}).get("whole_vote") or {}
    try:
        return int(wv.get("runs") or 0)
    except Exception:
        return 0


def missing_vote_ids(rows: dict[str, dict], ids: Iterable[str], min_runs: int = MIN_RUNS) -> list[str]:
    """返回没有达到 N 跑多数票证据的用例 id。"""
    return [str(cid) for cid in ids if vote_runs(rows.get(str(cid)) or {}) < min_runs]


def assert_three_run_majority(rows: dict[str, dict], ids: Iterable[str], context: str = "指标") -> None:
    miss = missing_vote_ids(rows, ids)
    if miss:
        raise PolicyViolation(
            "%s必须基于 >=%d 跑多数票；缺少票数证据 %d 条：%s"
            % (context, MIN_RUNS, len(miss), ", ".join(miss[:12]))
        )


def majority_types(per_run: Iterable[Iterable[str]]) -> list[str]:
    """对每次跑出的违规类型做多数票；返回票数过半数且稳定的类型。"""
    runs = [list(x or []) for x in per_run]
    if not runs:
        return []
    need = len(runs) // 2 + 1
    cnt = Counter()
    for types in runs:
        for t in set(types):
            cnt[t] += 1
    return [t for t, c in cnt.items() if c >= need]


def classify_frame_path(*, all_frames_same: bool, duplicate_of: str | None = None) -> str:
    """首帧/抽帧前置分流。

    - 同一条内容内帧全相同：静态图，走单图摘要；
    - 与其他条目重复：复用原条摘要，不重复计成本；
    - 否则：正常视频多模态链路。
    """
    if duplicate_of:
        return "reuse_summary"
    if all_frames_same:
        return "single_image_summary"
    return "video_multimodal"


FRAME_CITATION_RE = re.compile(r"帧(\d+)（(\d+(?:\.\d+)?)s）")
_FRAME_CITATION_ANY_RE = re.compile(r"帧\s*(\d+)\s*[（(]\s*(\d+(?:\.\d+)?)\s*s\s*[）)]")
_INTERNAL_SUMMARY_RE = re.compile(r"(?:frame(?:_index)?|quote|machine_facts|human_summary|what_happened|brands_models)\b", re.I)


def normalize_frame_citations(text: str) -> str:
    """统一为“帧N（X.Xs）”，只规范化模型已给出的帧号和时间，不补造。"""
    s = str(text or "")
    patterns = [
        r"第\s*(\d+)\s*帧\s*[（(]\s*(\d+(?:\.\d+)?)\s*(?:s|秒)\s*[）)]",
        r"[（(]?\s*第\s*(\d+)\s*帧\s*[，,:：]\s*(\d+(?:\.\d+)?)\s*(?:s|秒)\s*[）)]?",
        r"[（(]?\s*帧\s*(\d+)\s*[，,:：]\s*(\d+(?:\.\d+)?)\s*(?:s|秒)\s*[）)]?",
        r"帧\s*(\d+)\s*[（(]\s*(\d+(?:\.\d+)?)\s*(?:s|秒)\s*[）)]",
        r"第\s*(\d+)\s*帧\s*(\d+(?:\.\d+)?)\s*(?:s|秒)",
    ]
    for pat in patterns:
        s = re.sub(pat, lambda m: "帧%s（%ss）" % (m.group(1), m.group(2)), s)
    # 清掉规范化后可能留下的双层括号。
    s = re.sub(r"[（(]\s*(帧\d+（\d+(?:\.\d+)?s）)\s*[）)]", r"\1", s)
    return s


def extract_frame_citations(text: str) -> list[dict[str, Any]]:
    s = normalize_frame_citations(text)
    return [{"frame_index": int(m.group(1)), "time_s": float(m.group(2))}
            for m in FRAME_CITATION_RE.finditer(s)]


def _frame_ref_map(frame_refs: Iterable[dict[str, Any]] | None) -> dict[int, float | None]:
    out: dict[int, float | None] = {}
    for ref in frame_refs or []:
        if not isinstance(ref, dict):
            continue
        raw_i = ref.get("frame_index", ref.get("frame"))
        try:
            fi = int(raw_i)
        except Exception:
            continue
        raw_t = ref.get("time_s")
        if raw_t is None and ref.get("timestamp_ms") is not None:
            try:
                raw_t = float(ref.get("timestamp_ms")) / 1000.0
            except Exception:
                raw_t = None
        try:
            t = None if raw_t is None else round(float(raw_t), 3)
        except Exception:
            t = None
        out[fi] = t
    return out


def validate_frame_citations(text: str, frame_refs: Iterable[dict[str, Any]] | None = None,
                             *, require: bool = False, time_tolerance_s: float = 0.51) -> list[str]:
    """校验人读摘要里的“帧N（X.Xs）”。

    - 只接受完整格式，拒绝“第N帧”、裸“帧N”、frame_index/quote/schema 字段；
    - frame_refs 给定时，N 必须属于实际选帧，时间必须与该帧时间一致；
    - require=True 时至少要有 1 个合法引用。
    """
    s = normalize_frame_citations(text)
    refs = _frame_ref_map(frame_refs)
    citations = extract_frame_citations(s)
    errs: list[str] = []
    residual = FRAME_CITATION_RE.sub("", s)
    if re.search(r"帧\s*\d+|第\s*\d+\s*帧", residual) or _INTERNAL_SUMMARY_RE.search(residual):
        errs.append("invalid_frame_reference_format")
    if require and not citations:
        errs.append("missing_frame_citation")
    if frame_refs is not None:
        if require and not refs:
            errs.append("frame_refs_missing")
        for cite in citations:
            fi, got_t = int(cite["frame_index"]), float(cite["time_s"])
            if refs and fi not in refs:
                errs.append("frame_out_of_range:%d" % fi)
                continue
            want_t = refs.get(fi) if refs else None
            if want_t is None:
                errs.append("frame_time_unverifiable:%d" % fi)
            elif abs(got_t - float(want_t)) > time_tolerance_s:
                errs.append("frame_time_mismatch:%d:%.2f!=%.2f" % (fi, got_t, float(want_t)))
    return list(dict.fromkeys(errs))


def normalize_summary_packet(packet: dict[str, Any]) -> dict[str, Any]:
    """把模型常见来源别名归一为枚举；不改槽位文本。"""
    def norm_list(xs):
        out = []
        for x in (xs or []):
            v = SOURCE_ALIASES.get(str(x), str(x))
            if v in SOURCE_TYPES and v not in out:
                out.append(v)
        return out or ["visual"]
    for item in (packet.get("slots") or {}).values():
        if isinstance(item, dict):
            item["sources"] = norm_list(item.get("sources"))
            if SUMMARY_MISSING in str(item.get("value") or ""):
                item["sources"] = ["none"]
    for fact in packet.get("machine_facts") or []:
        if isinstance(fact, dict):
            fact["source"] = SOURCE_ALIASES.get(str(fact.get("source")), str(fact.get("source")))
    return packet


def validate_summary_packet(packet: dict[str, Any], *, human: bool = False,
                            frame_refs: Iterable[dict[str, Any]] | None = None,
                            require_frame_citations: bool = False) -> list[str]:
    """校验摘要槽位；返回错误列表，空列表表示通过。

    packet["slots"][slot] = {"value": str, "sources": [source...]}
    缺信息时 value 必须明确写「画面未呈现」，不允许留空让人猜。
    """
    errs: list[str] = []
    slots = packet.get("slots")
    if not isinstance(slots, dict):
        return ["slots 缺失或不是对象"]
    for key in SUMMARY_SLOTS:
        item = slots.get(key)
        if not isinstance(item, dict):
            errs.append("缺少槽位：" + key)
            continue
        value = item.get("value")
        if not isinstance(value, str) or not value.strip():
            errs.append("槽位为空：" + key)
            continue
        srcs = item.get("sources")
        if not isinstance(srcs, list) or not srcs:
            errs.append("槽位没有来源：" + key)
        elif any(s not in SOURCE_TYPES for s in srcs):
            errs.append("槽位来源非法：" + key + " -> " + repr(srcs))
        if SUMMARY_MISSING in value and "none" not in (srcs or []):
            errs.append("缺失槽位必须标来源 none：" + key)
    if human:
        text = normalize_frame_citations(str(packet.get("human_summary") or ""))
        if not text.strip():
            errs.append("缺少 human_summary")
        else:
            errs.extend(validate_frame_citations(text, frame_refs, require=require_frame_citations))
    return errs


def score_info_elements(rows: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """聚合人工信息要素标注（v2 schema）。

    每个要素：{"text": str, "entity": "主体车/他车/门店产品/环境",
                  "status": "covered|partial|missing|wrong", "hallucination": bool}

    - covered：摘要完整覆盖且正确
    - partial：覆盖一部分或表述过泛
    - missing：摘要没写
    - wrong：写了但与视频矛盾
    - hallucination：摘要写了视频里不存在的内容；单独统计，不并入 wrong
    - weighted_coverage：covered=1，partial=0.5，missing/wrong=0
    """
    statuses = ("covered", "partial", "missing", "wrong")
    def status_of(item: dict[str, Any]) -> str:
        st = str(item.get("status") or "").strip().lower()
        if st in statuses:
            return st
        if item.get("wrong"):
            return "wrong"
        if item.get("covered"):
            return "covered"
        return "missing"

    def blank():
        return {k: 0 for k in ("total", "covered", "partial", "missing", "wrong", "hallucination")}

    totals = {k: blank() for k in SUMMARY_SLOTS}
    hallucination_cases = 0
    seen_cases = 0
    for row in rows:
        seen_cases += 1
        row_has_hallucination = bool(row.get("hallucinations") or [])
        for slot in SUMMARY_SLOTS:
            for item in row.get(slot) or []:
                d = totals[slot]
                d["total"] += 1
                d[status_of(item)] += 1
                if item.get("hallucination"):
                    d["hallucination"] += 1
                    row_has_hallucination = True
        if row_has_hallucination:
            hallucination_cases += 1

    def finish(d: dict[str, Any]) -> dict[str, Any]:
        total = d["total"]
        d["covered_rate"] = round(100.0 * d["covered"] / total, 1) if total else None
        d["partial_rate"] = round(100.0 * d["partial"] / total, 1) if total else None
        d["missing_rate"] = round(100.0 * d["missing"] / total, 1) if total else None
        d["wrong_rate"] = round(100.0 * d["wrong"] / total, 1) if total else None
        d["hallucination_rate"] = round(100.0 * d["hallucination"] / total, 1) if total else None
        d["coverage"] = d["covered_rate"]
        d["weighted_coverage"] = round(100.0 * (d["covered"] + 0.5 * d["partial"]) / total, 1) if total else None
        return d

    for d in totals.values():
        finish(d)
    grand = blank()
    for d in totals.values():
        for k in grand:
            grand[k] += d[k]
    finish(grand)
    return {
        "by_slot": totals,
        "total": grand["total"],
        "coverage": grand["coverage"],
        "covered_rate": grand["covered_rate"],
        "partial_rate": grand["partial_rate"],
        "missing_rate": grand["missing_rate"],
        "wrong_rate": grand["wrong_rate"],
        "weighted_coverage": grand["weighted_coverage"],
        "hallucination": grand["hallucination"],
        "hallucination_rate": grand["hallucination_rate"],
        "hallucination_cases": hallucination_cases,
        "cases": seen_cases,
    }
def self_test() -> None:
    """开工门内跑的最小断言集，防止策略文件写回文档后没人执行。"""
    good = {"a": {"whole_vote": {"runs": 3}}}
    assert missing_vote_ids(good, ["a"]) == []
    try:
        assert_three_run_majority({"a": {"whole_vote": {"runs": 1}}}, ["a"])
    except PolicyViolation:
        pass
    else:
        raise AssertionError("single-run metrics should be blocked")
    assert majority_types([["压线"], ["压线", "堵通道"], []]) == ["压线"]
    assert classify_frame_path(all_frames_same=True) == "single_image_summary"
    assert classify_frame_path(all_frames_same=False, duplicate_of="b5-1") == "reuse_summary"
    assert classify_frame_path(all_frames_same=False) == "video_multimodal"
    packet = {"slots": {
        "what_happened": {"value": "车辆在停车场堵住通道", "sources": ["visual"]},
        "brands_models": {"value": "理想 L9", "sources": ["visual", "title_metadata"]},
        "location": {"value": "地下停车场", "sources": ["visual", "ocr"]},
        "disposition": {"value": "需投诉处置", "sources": ["visual"]},
    }, "human_summary": "一辆理想 L9 在地下车库堵住通道，建议转人工处置。"}
    packet["slots"]["what_happened"]["sources"] = ["on_screen_text"]
    normalize_summary_packet(packet)
    assert packet["slots"]["what_happened"]["sources"] == ["ocr"]
    assert validate_summary_packet(packet, human=True) == []
    refs = [{"frame_index": 2, "time_s": 1.2}, {"frame_index": 3, "time_s": 2.0}]
    cited = dict(packet, human_summary="车辆在停车场堵住通道，帧2（1.2s）可见车头朝向通道。帧3（2.0s）仍保持静止。")
    assert validate_summary_packet(cited, human=True, frame_refs=refs, require_frame_citations=True) == []
    assert validate_summary_packet(dict(cited, human_summary="车辆在停车场堵住通道，帧99（99s）可见。"), human=True, frame_refs=refs, require_frame_citations=True)
    assert validate_summary_packet(dict(cited, human_summary="frame_index=2, quote=车辆"), human=True, frame_refs=refs, require_frame_citations=True)
    bad = {"slots": {"what_happened": {"value": "", "sources": []}}, "human_summary": "第 3 帧可见"}
    assert validate_summary_packet(bad, human=True)
    scored = score_info_elements([{
        "what_happened": [{"status": "covered"}, {"status": "partial"}],
        "brands_models": [{"status": "wrong"}, {"status": "covered", "hallucination": True}],
        "location": [{"status": "missing"}],
        "disposition": [{"status": "covered"}],
    }])
    assert scored["total"] == 6
    assert scored["covered_rate"] == 50.0 and scored["partial_rate"] == 16.7
    assert scored["wrong_rate"] == 16.7 and scored["hallucination_rate"] == 16.7
    assert scored["hallucination_cases"] == 1
