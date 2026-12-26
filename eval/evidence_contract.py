# -*- coding: utf-8 -*-
"""证据契约：把“有结论但没证据”从自动处置里拦下来。

只做两件事：
1. 校验模型输出的字段是否可机器核对；
2. 为违规结论生成 decision_allowed / issues，供复核队列和后续处置层使用。

注意：本模块不替代 detection/segmentation。它只保证自动处置前，
违规结论至少携带帧号；几何类结论还要有线名/轮位证据。
"""
from __future__ import annotations

import re

ALLOWED_TYPES = {"压线", "占两个车位", "堵通道", "停禁停区",
                 "停人行道或黄线区", "逆行", "闯红灯", "变道加塞", "事故/碰撞"}
GEOMETRY_TYPES = {"压线", "占两个车位", "堵通道", "停禁停区", "停人行道或黄线区"}
DYNAMIC_TYPES = {"逆行", "闯红灯", "变道加塞", "事故/碰撞"}
SIDE_VALUES = {"线内", "线上", "线外"}
EMPTY_BRAND = {"", "unknown", "none", "null", "无", "未知", "看不清"}


def _issue(code, message, field="", severity="error", **extra):
    out = {"code": code, "message": message, "field": field, "severity": severity}
    out.update(extra)
    return out


def _to_int(v):
    try:
        n = int(v)
        return n if n > 0 else None
    except Exception:
        return None


def _frames(v):
    out = []
    if isinstance(v, list):
        for x in v:
            n = _to_int(x)
            if n is not None and n not in out:
                out.append(n)
    elif v is not None:
        n = _to_int(v)
        if n is not None:
            out = [n]
    return out


def _norm_lines(geometry):
    out = []
    if not isinstance(geometry, dict):
        return out
    for i, w in enumerate(geometry.get("wheel_line") or []):
        if not isinstance(w, dict):
            continue
        frame = _to_int(w.get("frame"))
        out.append({
            "index": i,
            "wheel": str(w.get("wheel") or "").strip(),
            "line": str(w.get("line") or "").strip(),
            "side": str(w.get("side") or "").strip(),
            "frame": frame,
            "valid": bool(frame and str(w.get("wheel") or "").strip()
                          and str(w.get("line") or "").strip()
                          and str(w.get("side") or "").strip() in SIDE_VALUES),
        })
    return out


def _violation_facts(violations):
    out = []
    if not isinstance(violations, list):
        return out
    for v in violations:
        if isinstance(v, dict) and v.get("type"):
            out.append(v)
    return out


def _line_evidence_matches(quote, violation_type, wheel_lines):
    q = str(quote or "")
    if violation_type == "压线":
        return any(k in q for k in ("压", "跨", "越", "轮", "线"))
    if violation_type == "占两个车位":
        return any(k in q for k in ("车位", "分隔", "线", "跨", "占"))
    if violation_type == "堵通道":
        return any(k in q for k in ("通道", "出入口", "消防", "堵", "占用", "停放"))
    if violation_type == "停禁停区":
        return any(k in q for k in ("禁停", "网格", "黄线", "线内", "区域"))
    if violation_type == "停人行道或黄线区":
        return any(k in q for k in ("人行道", "黄线", "路缘", "路肩", "盲道", "花坛"))
    return bool(q.strip())


def validate_answer(answer, violations=None, max_frames=None, target_brand="理想"):
    """校验一次模型回答及规则抽取结果。

    返回：
      schema_ok: 顶层结构与 frames 是否基本合法
      decision_allowed: 是否允许进入自动处置；False 时应进复核
      issues: 机器可读问题列表
      evidence_frames: 可用于复核的帧号集合
    """
    issues = []
    if not isinstance(answer, dict):
        return {"ok": False, "schema_ok": False, "decision_allowed": False,
                "issues": [_issue("answer_not_object", "answer 不是 JSON 对象")],
                "evidence_frames": [], "fact_types": [], "wheel_lines": []}
    subject = answer.get("subject")
    if not isinstance(subject, dict):
        issues.append(_issue("subject_missing", "subject 必须是对象", "subject"))
        subject = {}
    facts = answer.get("facts")
    if facts is None:
        facts = []
    if not isinstance(facts, list):
        issues.append(_issue("facts_not_list", "facts 必须是数组", "facts"))
        facts = []
    geometry = answer.get("geometry") if isinstance(answer.get("geometry"), dict) else {}
    wheel_lines = _norm_lines(geometry)
    for w in wheel_lines:
        if not w["valid"]:
            issues.append(_issue("bad_wheel_line", "wheel_line 缺 wheel/line/side 或 frame 非法",
                                 "geometry.wheel_line", index=w["index"]))
        elif max_frames and w["frame"] > int(max_frames):
            issues.append(_issue("wheel_frame_out_of_range", "wheel_line.frame 超出模型可见帧号",
                                 "geometry.wheel_line", frame=w["frame"], max_frames=int(max_frames)))
    evidence_frames = set(w["frame"] for w in wheel_lines if w["frame"])
    valid_fact_types = []
    for i, f in enumerate(facts):
        if not isinstance(f, dict):
            issues.append(_issue("fact_not_object", "fact 必须是对象", "facts", index=i))
            continue
        ft = str(f.get("type") or "").strip()
        if ft and ft != "other" and ft not in ALLOWED_TYPES:
            issues.append(_issue("fact_type_invalid", "fact.type 不在枚举内", "facts.type",
                                 index=i, value=ft))
        fs = _frames(f.get("frames"))
        evidence_frames.update(fs)
        if not str(f.get("quote") or "").strip():
            issues.append(_issue("fact_quote_empty", "fact.quote 不能为空", "facts.quote",
                                 index=i, severity="warning"))
        if not fs:
            issues.append(_issue("fact_frames_empty", "fact 必须带至少一个帧号", "facts.frames",
                                 index=i))
        elif max_frames and any(x > int(max_frames) for x in fs):
            issues.append(_issue("fact_frame_out_of_range", "fact.frames 超出可见帧号",
                                 "facts.frames", index=i, frames=fs, max_frames=int(max_frames)))
        if str(f.get("subject") or "target") != "target":
            issues.append(_issue("fact_subject_not_target", "fact.subject 必须是 target",
                                 "facts.subject", index=i, value=f.get("subject")))
        if ft in ALLOWED_TYPES:
            valid_fact_types.append(ft)
    brand = str(subject.get("brand") or "").strip()
    brand_ev = str(subject.get("brand_evidence") or "").strip().lower()
    if target_brand:
        if brand != target_brand:
            issues.append(_issue("target_brand_mismatch",
                                 "主体品牌不是当前 target_brand，不能自动下违规结论",
                                 "subject.brand", severity="warning", value=brand))
        if not brand_ev or brand_ev in EMPTY_BRAND:
            issues.append(_issue("brand_evidence_missing",
                                 "target_brand 没有可视品牌证据，不能自动下违规结论",
                                 "subject.brand_evidence", severity="warning"))
    selected = _violation_facts(violations)
    if not selected:
        selected = [f for f in facts if isinstance(f, dict) and f.get("type") in ALLOWED_TYPES]
    for i, v in enumerate(selected):
        vt = str(v.get("type") or "").strip()
        fs = _frames(v.get("frames"))
        q = str(v.get("quote") or "").strip()
        rule = str(v.get("rule") or "").strip()
        evidence_frames.update(fs)
        if vt not in ALLOWED_TYPES:
            issues.append(_issue("violation_type_invalid", "违规类型不在枚举内",
                                 "violations.type", index=i, value=vt))
            continue
        if not fs:
            issues.append(_issue("violation_no_frame", "违规结论没有证据帧",
                                 "violations.frames", index=i, type=vt))
        elif max_frames and any(x > int(max_frames) for x in fs):
            issues.append(_issue("violation_frame_out_of_range", "违规证据帧超出可见帧号",
                                 "violations.frames", index=i, type=vt, frames=fs,
                                 max_frames=int(max_frames)))
        if not q:
            issues.append(_issue("violation_quote_empty", "违规结论没有事实引文",
                                 "violations.quote", index=i, type=vt))
        if vt in GEOMETRY_TYPES:
            has_line = any(w["valid"] and w["line"] for w in wheel_lines)
            if rule == "wheel_line" and "wheel_line:" in q:
                has_line = True
            if not has_line:
                issues.append(_issue("violation_missing_geometry",
                                     "几何类违规缺少 wheel_line(轮位/线名/侧别/帧号)",
                                     "violations", index=i, type=vt))
            if not _line_evidence_matches(q, vt, wheel_lines):
                issues.append(_issue("violation_quote_weak",
                                     "违规引文没有点到对应线/区域/轮位，自动处置需复核",
                                     "violations.quote", index=i, type=vt, severity="warning"))
        if vt in DYNAMIC_TYPES and len(fs) < 2:
            issues.append(_issue("dynamic_single_frame",
                                 "动态类违规至少需要 2 帧连续证据",
                                 "violations.frames", index=i, type=vt))
        if vt == "占两个车位":
            wheels = {w["wheel"] for w in wheel_lines if w["valid"] and w["side"] in ("线上", "线外")}
            if len(wheels) < 2 and len(fs) < 2:
                issues.append(_issue("two_slot_insufficient_evidence",
                                     "占两个车位需要两个车轮压线或至少 2 帧证据",
                                     "violations", index=i))
        if vt == "堵通道" and not _line_evidence_matches(q, vt, wheel_lines):
            issues.append(_issue("blocked_passage_unproven",
                                 "堵通道没有证明通行被阻断",
                                 "violations.quote", index=i))
    errors = [x for x in issues if x.get("severity") != "warning"]
    warnings = [x for x in issues if x.get("severity") == "warning"]
    # 品牌证据和弱引文属于安全告警：不破坏 schema，但不足以自动处置。
    blocking_warnings = {x["code"] for x in warnings} & {
        "target_brand_mismatch", "brand_evidence_missing", "violation_quote_weak"}
    decision_allowed = not errors and not blocking_warnings
    return {
        "ok": not errors,
        "schema_ok": not any(x["code"] in {
            "answer_not_object", "subject_missing", "facts_not_list",
            "fact_not_object", "fact_type_invalid", "fact_frames_empty",
            "fact_frame_out_of_range", "fact_subject_not_target",
            "bad_wheel_line", "wheel_frame_out_of_range"
        } for x in issues),
        "decision_allowed": decision_allowed,
        "issues": issues,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "evidence_frames": sorted(evidence_frames),
        "fact_types": sorted(set(valid_fact_types)),
        "wheel_lines": wheel_lines,
        "target_brand": target_brand,
    }


def review_reasons(contract, prefix="evidence_contract"):
    """把契约问题变成 review.reasons 的稳定短文本。"""
    out = []
    for x in (contract or {}).get("issues") or []:
        if x.get("severity") == "warning" and x.get("code") not in {
                "target_brand_mismatch", "brand_evidence_missing", "violation_quote_weak"}:
            continue
        out.append("%s:%s" % (prefix, x.get("code")))
    return sorted(set(out))
