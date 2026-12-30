# -*- coding: utf-8 -*-
"""固定验收集：标注校验、冻结、多跑聚合与分层评分。

设计约束：
1. 45 条固定集必须先人工标注并冻结，之后只做验收，不参与调参；
2. 对外指标必须来自 >=3 跑多数票；单跑只允许 --allow-single-run 做开发诊断；
3. 违规存在性、违规类型、证据锚定、处置一致、摘要四槽分开报；
4. 缺预测不能被当成 TN；明确单列为 missing。

用法：
  python eval/eval_suite.py validate --labels label-45.json --strict
  python eval/eval_suite.py freeze --labels label-45.json
  python eval/eval_suite.py score --labels label-45.json --pred eval/results_vb3_x
  python eval/eval_suite.py score --labels label-45.json --pred run1 --pred run2 --pred run3 --out-md eval/score.md
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import io
import json
import math
import os
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import metrics as METRICS  # noqa: E402

SUMMARY_SLOTS = ("s_what", "s_brand", "s_loc", "s_disp")
SUMMARY_SLOT_ALIASES = {
    "s_what": ("what_happened", "发生了什么", "s_what"),
    "s_brand": ("brands_models", "品牌型号", "s_brand"),
    "s_loc": ("location", "在哪", "s_loc"),
    "s_disp": ("disposition", "是否需处置", "s_disp"),
}
KNOWN_TYPES = {"压线", "占两个车位", "堵通道", "停禁停区",
               "停人行道或黄线区", "逆行", "闯红灯", "变道加塞", "事故/碰撞"}
SUMMARY_LEVELS = {"未评", "没提", "说全了", "说了一半", "说错了"}
EVIDENCE_VALUES = {"有", "无", "待定"}
DISP_VALUES = {"待定", "可处置", "不可处置"}
HUMAN_EASY_VALUES = {"待定", "能", "不能", "犹豫"}


def wilson_ci(k: int, n: int, z: float = 1.96):
    """Wilson 95% 区间，返回百分数。n=0 时返回 None。"""
    if n <= 0:
        return None
    p = k / float(n)
    den = 1.0 + z * z / n
    centre = (p + z * z / (2.0 * n)) / den
    half = z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * n)) / n) / den
    lo = max(0.0, centre - half)
    hi = min(1.0, centre + half)
    return [round(lo * 100.0, 1), round(hi * 100.0, 1)]


def _pct(k: int, n: int):
    return round(100.0 * k / n, 1) if n else None


def _json_load(path: str):
    with io.open(path, encoding="utf-8") as f:
        return json.load(f)


def load_label_rows(path: str):
    obj = _json_load(path)
    rows = obj.get("cases") if isinstance(obj, dict) else obj
    if not isinstance(rows, list):
        raise ValueError("标注文件必须是 JSON 数组，或 {cases:[...]}")
    return rows


def _norm_type(value):
    s = str(value or "").strip()
    if s.startswith("有·"):
        return "positive", s.split("·", 1)[1].strip()
    if s.startswith("有-"):
        return "positive", s.split("-", 1)[1].strip()
    if s == "有":
        return "positive", ""
    if s == "无":
        return "negative", ""
    if s in ("", "看不清", "unclear", "待定", "未知"):
        return "unknown", ""
    return "unknown", s


def validate_labels(rows, strict: bool = False):
    """返回结构化校验结果。strict=True 用于冻结前检查。"""
    issues = []
    ids = []
    counts = collections.Counter()
    for i, row in enumerate(rows):
        cid = str(row.get("id") or "").strip()
        if not cid:
            issues.append({"code": "missing_id", "index": i})
            continue
        ids.append(cid)
        kind, typ = _norm_type(row.get("type"))
        counts["total"] += 1
        counts[kind] += 1
        if kind == "unknown":
            issues.append({"code": "type_unjudged", "id": cid, "value": row.get("type")})
        elif kind == "positive" and typ not in KNOWN_TYPES:
            issues.append({"code": "type_unknown_enum", "id": cid, "value": row.get("type")})
        brand = str(row.get("brand") or "").strip()
        if not brand or brand in ("未评", "待定"):
            issues.append({"code": "brand_unjudged", "id": cid})
        evidence = str(row.get("evidence") or "待定").strip()
        if evidence not in EVIDENCE_VALUES:
            issues.append({"code": "evidence_invalid", "id": cid, "value": evidence})
        elif strict and evidence == "待定":
            issues.append({"code": "evidence_unjudged", "id": cid})
        disp = str(row.get("disp") or "待定").strip()
        if disp not in DISP_VALUES:
            issues.append({"code": "disp_invalid", "id": cid, "value": disp})
        elif strict and disp == "待定":
            issues.append({"code": "disp_unjudged", "id": cid})
        easy = str(row.get("human_easy") or "待定").strip()
        if easy not in HUMAN_EASY_VALUES:
            issues.append({"code": "human_easy_invalid", "id": cid, "value": easy})
        elif strict and easy == "待定":
            issues.append({"code": "human_easy_unjudged", "id": cid})
        for slot in SUMMARY_SLOTS:
            val = str(row.get(slot) or "未评").strip()
            if val not in SUMMARY_LEVELS:
                issues.append({"code": "summary_slot_invalid", "id": cid, "slot": slot, "value": val})
            elif strict and val == "未评":
                issues.append({"code": "summary_slot_unjudged", "id": cid, "slot": slot})
    dup = sorted(k for k, v in collections.Counter(ids).items() if v > 1)
    for cid in dup:
        issues.append({"code": "duplicate_id", "id": cid})
    if len(rows) != 45:
        issues.append({"code": "expected_45", "actual": len(rows)})
    hard = [x for x in issues if x["code"] not in
            ("type_unjudged", "brand_unjudged", "evidence_unjudged",
             "disp_unjudged", "human_easy_unjudged", "summary_slot_unjudged")]
    ok = not issues if strict else not hard
    return {
        "ok": ok,
        "strict": bool(strict),
        "n": len(rows),
        "counts": dict(counts),
        "duplicates": dup,
        "issues": issues,
        "hard_issues": hard,
    }


def freeze_rows(rows):
    """冻结成稳定、可复用格式。指纹覆盖所有标注字段。"""
    clean = []
    for row in sorted(rows, key=lambda x: str(x.get("id") or "")):
        kind, typ = _norm_type(row.get("type"))
        clean.append({
            "id": str(row.get("id") or "").strip(),
            "brand": str(row.get("brand") or "看不清").strip(),
            "type": str(row.get("type") or "看不清").strip(),
            "type_kind": kind,
            "type_name": typ,
            "evidence": str(row.get("evidence") or "待定").strip(),
            "disp": str(row.get("disp") or "待定").strip(),
            "cause": str(row.get("cause") or "不适用").strip(),
            "human_easy": str(row.get("human_easy") or "待定").strip(),
            "s_what": str(row.get("s_what") or "未评").strip(),
            "s_brand": str(row.get("s_brand") or "未评").strip(),
            "s_loc": str(row.get("s_loc") or "未评").strip(),
            "s_disp": str(row.get("s_disp") or "未评").strip(),
        })
    body = json.dumps(clean, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    fp = hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]
    return {
        "version": "fixed-eval-v1",
        "fingerprint": fp,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "n": len(clean),
        "note": "固定验收集：冻结后只用于验收；调参只在开发池。",
        "cases": clean,
    }


def load_results(target: str):
    p = target
    if os.path.isdir(p):
        p = os.path.join(p, "results.jsonl")
    if not os.path.exists(p):
        raise FileNotFoundError("找不到预测结果：%s" % target)
    rows = []
    with io.open(p, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def _types_for_row(row):
    """返回 (run_types, source)。已有 run_types 则保留逐跑结果。"""
    rt = row.get("run_types")
    if isinstance(rt, list) and rt and all(isinstance(x, list) for x in rt):
        return [list(x) for x in rt], "run_types"
    return [list(row.get("violation_types") or [])], "violation_types"


def _aggregate_types(run_types):
    n = len(run_types)
    need = n // 2 + 1
    votes = collections.Counter()
    any_types = set()
    for types in run_types:
        uniq = []
        seen = set()
        for t in types or []:
            if t and t not in seen:
                seen.add(t)
                uniq.append(t)
        for t in uniq:
            votes[t] += 1
            any_types.add(t)
    majority = [t for t, c in votes.items() if c >= need]
    presence_votes = sum(1 for x in run_types if x)
    return {
        "runs": n,
        "need": need,
        "majority_types": majority,
        "any_types": sorted(any_types),
        "presence_votes": presence_votes,
        "has_violation": presence_votes >= need,
        "type_votes": dict(votes),
    }


def _input_audit_for_rows(rows):
    """汇总一例的输入运输/帧完整性证据；只观察，不改业务预测。"""
    transports = []
    integrities = []
    summary_integrities = []
    for row in rows:
        tx = row.get("input_transport")
        if isinstance(tx, dict):
            transports.append(tx)
        ii = row.get("input_integrity")
        if isinstance(ii, dict):
            integrities.append(ii)
        summ = row.get("summary")
        if isinstance(summ, dict) and isinstance(summ.get("input_integrity"), dict):
            summary_integrities.append(summ.get("input_integrity"))
    expected = len(rows)
    transport_complete = len(transports) == expected
    integrity_complete = len(integrities) == expected
    transport_safe = bool(transports) and transport_complete and all(
        bool(x.get("safe")) for x in transports)
    transport_mode_ok = bool(transports) and transport_complete and all(
        str(x.get("transport") or "") == "independent_image_blocks" for x in transports)
    transport_images_ok = bool(transports) and transport_complete and all(
        int(x.get("image_blocks") or 0) >= 2 for x in transports)
    integrity_ok = bool(integrities) and integrity_complete and all(
        x.get("ok") is True for x in integrities)
    frame_counts = []
    risky_pair_total = 0
    exact_duplicate_pair_total = 0
    for x in integrities:
        try:
            frame_counts.append(int(x.get("frame_count") or 0))
        except Exception:
            pass
        try:
            risky_pair_total += int(x.get("risky_pair_count") or 0)
        except Exception:
            pass
        try:
            exact_duplicate_pair_total += int(x.get("exact_duplicate_pair_count") or 0)
        except Exception:
            pass
    return {
        "expected_rows": expected,
        "transport_covered": bool(transports),
        "transport_complete": transport_complete,
        "transport_safe": transport_safe,
        "transport_mode_ok": transport_mode_ok,
        "transport_images_ok": transport_images_ok,
        "integrity_covered": bool(integrities),
        "integrity_complete": integrity_complete,
        "integrity_ok": integrity_ok,
        "integrity_frame_counts": frame_counts,
        "summary_integrity_covered": bool(summary_integrities),
        "risky_pair_total": risky_pair_total,
        "exact_duplicate_pair_total": exact_duplicate_pair_total,
    }


def _input_audit_failures(audit, require_input_integrity=True):
    """返回输入门失败码。允许 legacy 缺字段时，已出现的坏证据仍必须拦截。"""
    reasons = []
    if not audit.get("transport_covered"):
        if require_input_integrity:
            reasons.append("transport_missing")
    else:
        if not audit.get("transport_complete"):
            reasons.append("transport_incomplete")
        if not audit.get("transport_safe"):
            reasons.append("transport_unsafe")
        if not audit.get("transport_mode_ok"):
            reasons.append("transport_not_independent_image_blocks")
        if not audit.get("transport_images_ok"):
            reasons.append("transport_fewer_than_2_images")
    if not audit.get("integrity_covered"):
        if require_input_integrity:
            reasons.append("input_integrity_missing")
    else:
        if not audit.get("integrity_complete"):
            reasons.append("input_integrity_incomplete")
        if not audit.get("integrity_ok"):
            reasons.append("input_integrity_failed")
        if audit.get("integrity_frame_counts") and any(n < 2 for n in audit["integrity_frame_counts"]):
            reasons.append("input_integrity_fewer_than_2_frames")
    return reasons


def load_predictions(targets):
    """按 id 聚合多个预测目录/文件。一个目录视为一次跑批；目录内 run_types 可再展开。"""
    by_id = collections.defaultdict(list)
    sources = []
    for target in targets:
        rows = load_results(target)
        sources.append({"target": target, "rows": len(rows)})
        for row in rows:
            cid = str(row.get("id") or "").strip()
            if cid:
                by_id[cid].append(row)
    out = {}
    for cid, rows in by_id.items():
        run_types = []
        evidence_frames = set()
        summaries = []
        decisions = []
        statuses = []
        for row in rows:
            types, _src = _types_for_row(row)
            run_types.extend(types)
            statuses.append(row.get("status"))
            evidence_frames.update(_pred_evidence_frames(row))
            summ = _pred_summary(row)
            if summ:
                summaries.append(summ)
            dec = _pred_decision(row)
            if dec is not None:
                decisions.append(dec)
        agg = _aggregate_types(run_types)
        out[cid] = {
            "id": cid,
            "run_types": run_types,
            "aggregate": agg,
            "evidence_frames": sorted(evidence_frames),
            "summary": summaries[0] if summaries else {},
            "decision": _majority_decision(decisions),
            "statuses": statuses,
            "n_result_rows": len(rows),
            "input_audit": _input_audit_for_rows(rows),
        }
    return out, sources


def _frame_ints(value):
    out = set()
    if isinstance(value, list):
        for v in value:
            try:
                out.add(int(v))
            except Exception:
                pass
    return out


def _parse_jsonish(value):
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        return METRICS.parse_answer(value)
    return {}


def _pred_evidence_frames(row):
    frames = set()
    for v in row.get("violations") or []:
        if isinstance(v, dict):
            frames.update(_frame_ints(v.get("frames")))
    ans = _parse_jsonish(row.get("answer"))
    for f in ans.get("facts") or []:
        if isinstance(f, dict):
            frames.update(_frame_ints(f.get("frames")))
    geom = ans.get("geometry") or {}
    if isinstance(geom, dict):
        for w in geom.get("wheel_line") or []:
            if isinstance(w, dict):
                try:
                    frames.add(int(w.get("frame")))
                except Exception:
                    pass
    return frames


def _slot_value(v):
    if isinstance(v, dict):
        v = v.get("value")
    s = str(v or "").strip()
    return "" if s in ("画面未呈现", "unknown", "none", "null") else s


def _pred_summary(row):
    summ = row.get("summary")
    out = {}
    if isinstance(summ, dict):
        for slot, aliases in SUMMARY_SLOT_ALIASES.items():
            for a in aliases:
                if a in summ:
                    out[slot] = _slot_value(summ.get(a))
                    break
        slots = summ.get("slots")
        if isinstance(slots, dict):
            for slot, aliases in SUMMARY_SLOT_ALIASES.items():
                if slot in out:
                    continue
                for a in aliases:
                    if a in slots:
                        out[slot] = _slot_value(slots.get(a))
                        break
    ans = _parse_jsonish(row.get("summary_answer"))
    from_summary_answer = bool(ans)
    if not ans:
        ans = _parse_jsonish(row.get("answer"))
    if isinstance(ans, dict):
        for slot, aliases in SUMMARY_SLOT_ALIASES.items():
            if slot in out:
                continue
            for a in aliases:
                if a in ans and (a != "disposition" or from_summary_answer):
                    out[slot] = _slot_value(ans.get(a))
                    break
    return out


def _normalize_decision(v):
    s = str(v or "").strip()
    if s in ("可处置", "需处置", "需投诉处置", "处置"):
        return "可处置"
    if s in ("不可处置", "无需处置", "不需处置", "不处置"):
        return "不可处置"
    return None


def _pred_decision(row):
    for key in ("decision", "disposition", "machine_disposition"):
        d = _normalize_decision(row.get(key))
        if d:
            return d
    rv = row.get("review")
    if isinstance(rv, dict):
        for key in ("decision", "disposition"):
            d = _normalize_decision(rv.get(key))
            if d:
                return d
    return None


def _majority_decision(values):
    if not values:
        return None
    c = collections.Counter(values)
    v, n = c.most_common(1)[0]
    return v if n >= len(values) // 2 + 1 else None


def _type_matches(gold_type, pred_types):
    if not gold_type:
        return False
    return METRICS.type_hit(gold_type, pred_types, strict=True)


def score(labels, preds, require_runs: int = 3, require_input_integrity: bool = True):
    rows = []
    missing = []
    cases = []
    conf = collections.Counter()
    type_cases = []
    evidence_den = evidence_hit = 0
    disp_den = disp_hit = 0
    summary_labeled = summary_filled = 0
    single_run_cases = []
    input_conf = collections.Counter()
    input_invalid_cases = []
    risky_pair_total = 0
    exact_duplicate_pair_total = 0
    summary_integrity_covered = 0
    for gold in labels:
        cid = str(gold.get("id") or "").strip()
        kind, gold_type = _norm_type(gold.get("type"))
        p = preds.get(cid)
        if not p:
            missing.append(cid)
            if kind == "positive":
                conf["fn"] += 1
            continue
        agg = p["aggregate"]
        if agg["runs"] < int(require_runs or 1):
            single_run_cases.append({"id": cid, "runs": agg["runs"]})
        pred_types = agg["majority_types"]
        pred_any = agg["any_types"]
        has_pred = agg["has_violation"]
        audit = p.get("input_audit") or {}
        input_failures = _input_audit_failures(audit, require_input_integrity=require_input_integrity)
        input_conf["predicted_cases"] += 1
        input_conf["transport_covered_cases"] += int(bool(audit.get("transport_covered")))
        input_conf["transport_safe_cases"] += int(bool(audit.get("transport_safe")))
        input_conf["integrity_covered_cases"] += int(bool(audit.get("integrity_covered")))
        input_conf["integrity_ok_cases"] += int(bool(audit.get("integrity_ok")))
        input_conf["valid_cases"] += int(not input_failures)
        if audit.get("summary_integrity_covered"):
            summary_integrity_covered += 1
        risky_pair_total += int(audit.get("risky_pair_total") or 0)
        exact_duplicate_pair_total += int(audit.get("exact_duplicate_pair_total") or 0)
        if input_failures:
            input_invalid_cases.append({"id": cid, "reasons": input_failures})
        rec = {"id": cid, "gold": gold.get("type"), "kind": kind,
               "runs": agg["runs"], "pred_majority": pred_types,
               "pred_any": pred_any, "evidence_frames": p["evidence_frames"],
               "decision": p["decision"], "summary_filled": {},
               "input_integrity_status": "valid" if not input_failures else "invalid",
               "input_integrity_failures": input_failures}
        if kind == "positive":
            if has_pred:
                conf["tp"] += 1
            else:
                conf["fn"] += 1
            if gold_type:
                hit = _type_matches(gold_type, pred_types)
                any_hit = _type_matches(gold_type, pred_any)
                type_cases.append({"id": cid, "gold": gold_type, "pred": pred_types,
                                   "strict_hit": hit, "any_hit": any_hit})
            if str(gold.get("evidence") or "") == "有":
                evidence_den += 1
                if p["evidence_frames"]:
                    evidence_hit += 1
            if str(gold.get("disp") or "") in ("可处置", "不可处置"):
                if p["decision"] is not None:
                    disp_den += 1
                    if p["decision"] == gold.get("disp"):
                        disp_hit += 1
        elif kind == "negative":
            if has_pred:
                conf["fp"] += 1
            else:
                conf["tn"] += 1
            if str(gold.get("disp") or "") in ("可处置", "不可处置"):
                if p["decision"] is not None:
                    disp_den += 1
                    if p["decision"] == gold.get("disp"):
                        disp_hit += 1
        for slot in SUMMARY_SLOTS:
            if str(gold.get(slot) or "未评") not in ("未评", "跳过"):
                summary_labeled += 1
                filled = bool(p["summary"].get(slot))
                if filled:
                    summary_filled += 1
                rec["summary_filled"][slot] = filled
        cases.append(rec)
    tp, fp, fn, tn = conf["tp"], conf["fp"], conf["fn"], conf["tn"]
    pos = tp + fn
    neg = fp + tn
    pred_pos = tp + fp
    precision = _pct(tp, pred_pos)
    recall = _pct(tp, pos)
    f1 = None
    if precision is not None and recall is not None and (precision + recall) > 0:
        f1 = round(2 * precision * recall / (precision + recall), 1)
    exact = sum(1 for c in type_cases if c["strict_hit"])
    any_hit = sum(1 for c in type_cases if c["any_hit"])
    input_n = input_conf["predicted_cases"]
    input_gate_ok = not input_invalid_cases
    input_integrity = {
        "required": bool(require_input_integrity),
        "gate_ok": input_gate_ok,
        "gate_mode": "required" if require_input_integrity else "allow_missing_legacy_input_audit",
        "n_predicted_cases": input_n,
        "transport_covered_cases": input_conf["transport_covered_cases"],
        "transport_safe_cases": input_conf["transport_safe_cases"],
        "integrity_covered_cases": input_conf["integrity_covered_cases"],
        "integrity_ok_cases": input_conf["integrity_ok_cases"],
        "valid_cases": input_conf["valid_cases"],
        "invalid_cases": input_invalid_cases,
        "transport_coverage_rate": _pct(input_conf["transport_covered_cases"], input_n),
        "integrity_coverage_rate": _pct(input_conf["integrity_covered_cases"], input_n),
        "gate_pass_rate": _pct(input_conf["valid_cases"], input_n),
        "summary_integrity_covered_cases": summary_integrity_covered,
        "risky_pair_total": risky_pair_total,
        "exact_duplicate_pair_total": exact_duplicate_pair_total,
        "required_fields": [
            "input_transport.safe=true",
            "input_transport.transport=independent_image_blocks",
            "input_transport.image_blocks>=2",
            "input_integrity.ok=true",
            "input_integrity.frame_count>=2",
        ],
        "note": ("高风险近似帧对只作输入诊断，不自动判业务错；"
                 "缺失/视频块/非独立图片运输才阻断对外计分。"),
    }

    return {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "n_labels": len(labels),
        "n_predictions": len(preds),
        "n_missing": len(missing),
        "missing_ids": missing,
        "presence": {
            "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "positive_n": pos, "negative_n": neg,
            "precision": precision, "recall": recall, "f1": f1,
            "recall_wilson95": wilson_ci(tp, pos),
            "fp_rate": _pct(fp, neg),
            "fp_rate_wilson95": wilson_ci(fp, neg),
        },
        "type": {
            "n": len(type_cases),
            "strict_hit": exact,
            "strict_rate": _pct(exact, len(type_cases)),
            "any_run_hit": any_hit,
            "any_run_rate": _pct(any_hit, len(type_cases)),
            "strict_wilson95": wilson_ci(exact, len(type_cases)),
        },
        "evidence": {
            "labeled_positive_with_evidence": evidence_den,
            "prediction_has_any_frame": evidence_hit,
            "presence_rate": _pct(evidence_hit, evidence_den),
            "note": "只验是否有证据帧；帧与画面是否一致仍需人工/帧级金标，不能冒充锚定准确率",
        },
        "disposition": {
            "evaluable_n": disp_den,
            "correct": disp_hit,
            "accuracy": _pct(disp_hit, disp_den),
            "note": "预测里没有独立 decision/disposition 字段时不计入分母，不把缺字段当错",
        },
        "summary": {
            "labeled_slots": summary_labeled,
            "filled_slots": summary_filled,
            "fill_rate": _pct(summary_filled, summary_labeled),
            "quality_metric": "not_computed",
            "note": "fill_rate 只表示槽位非空；语义是否说全仍按人工四档评分",
        },
        "run_quality": {
            "required_runs": int(require_runs or 1),
            "single_run_cases": single_run_cases,
            "input_integrity_gate_ok": input_gate_ok,
        },
        "input_integrity": input_integrity,
        "type_cases": type_cases,
        "cases": cases,
    }, missing


def render_markdown(result, sources=None, label_path=""):
    p = result["presence"]
    t = result["type"]
    e = result["evidence"]
    d = result["disposition"]
    s = result["summary"]
    ii = result.get("input_integrity") or {}
    L = []
    L.append("# carvlm 固定集验收报告")
    L.append("")
    L.append("- labels: `%s`" % label_path)
    L.append("- 生成时间: %s" % result["created_at"])
    if sources:
        L.append("- predictions: %s" % ", ".join("`%s`" % x["target"] for x in sources))
    L.append("")
    L.append("## 判定层（存在性）")
    L.append("")
    L.append("| 项 | 值 |")
    L.append("|---|---:|")
    L.append("| TP / FP / FN / TN | %d / %d / %d / %d |" % (p["tp"], p["fp"], p["fn"], p["tn"]))
    L.append("| Precision | %s%% |" % (p["precision"] if p["precision"] is not None else "-"))
    L.append("| Recall | %s%% |" % (p["recall"] if p["recall"] is not None else "-"))
    L.append("| F1 | %s%% |" % (p["f1"] if p["f1"] is not None else "-"))
    L.append("| Recall Wilson 95%% | %s |" % (p["recall_wilson95"] or "-"))
    L.append("| 误报率 | %s%% |" % (p["fp_rate"] if p["fp_rate"] is not None else "-"))
    L.append("| 缺预测 | %d |" % result["n_missing"])
    L.append("")
    L.append("## 类型层")
    L.append("")
    L.append("- 严格类型命中：%d/%d（%s%%）" % (t["strict_hit"], t["n"], t["strict_rate"]))
    L.append("- 任跑命中：%d/%d（%s%%）" % (t["any_run_hit"], t["n"], t["any_run_rate"]))
    L.append("- 说明：严格命中用于对外；任跑只用于复核队列召回，不能当自动处置口径。")
    L.append("")
    L.append("## 证据层")
    L.append("")
    L.append("- 标为“有证据”的正例：%d" % e["labeled_positive_with_evidence"])
    L.append("- 预测至少给出一个证据帧：%d（%s%%）" % (e["prediction_has_any_frame"], e["presence_rate"]))
    L.append("- **这不是证据锚定准确率**：%s" % e["note"])
    L.append("")
    L.append("## 处置层")
    L.append("")
    L.append("- 可评估：%d；正确：%d；准确率：%s%%" % (d["evaluable_n"], d["correct"], d["accuracy"]))
    L.append("- %s" % d["note"])
    L.append("")
    L.append("## 摘要层")
    L.append("")
    L.append("- 已评槽位：%d；非空：%d；填充率：%s%%" % (s["labeled_slots"], s["filled_slots"], s["fill_rate"]))
    L.append("- 语义质量：%s" % s["quality_metric"])
    L.append("- %s" % s["note"])
    L.append("")
    L.append("## 输入完整性")
    L.append("")
    L.append("| 项 | 值 |")
    L.append("|---|---:|")
    L.append("| 输入门模式 | %s |" % ii.get("gate_mode", "-"))
    L.append("| 输入门结果 | %s |" % ("通过" if ii.get("gate_ok") else "不通过"))
    L.append("| 有输入运输审计的样本 | %s/%s |" % (ii.get("transport_covered_cases", 0), ii.get("n_predicted_cases", 0)))
    L.append("| 有帧完整性审计的样本 | %s/%s |" % (ii.get("integrity_covered_cases", 0), ii.get("n_predicted_cases", 0)))
    L.append("| 输入门通过率 | %s%% |" % (ii.get("gate_pass_rate") if ii.get("gate_pass_rate") is not None else "-"))
    L.append("| 高风险近似帧对 | %s |" % ii.get("risky_pair_total", 0))
    L.append("| 完全相同帧对 | %s |" % ii.get("exact_duplicate_pair_total", 0))
    L.append("- 高风险近似帧对只作诊断，不自动判业务错。")
    if ii.get("invalid_cases"):
        names = ", ".join("%s(%s)" % (x["id"], "/".join(x["reasons"])) for x in ii["invalid_cases"][:20])
        L.append("- **输入门不通过样本 %d 条**：%s" % (len(ii["invalid_cases"]), names))
    L.append("")
    L.append("## 跑次合规")
    L.append("")
    L.append("- 要求每例至少 %d 跑" % result["run_quality"]["required_runs"])
    if result["run_quality"]["single_run_cases"]:
        names = ", ".join("%s(%d)" % (x["id"], x["runs"]) for x in result["run_quality"]["single_run_cases"][:30])
        L.append("- **不合规样本 %d 条**：%s" % (len(result["run_quality"]["single_run_cases"]), names))
    else:
        L.append("- 全部满足")
    if result["missing_ids"]:
        L.append("")
        L.append("## 缺预测")
        L.append("")
        L.append("- %s" % ", ".join(result["missing_ids"]))
    L.append("")
    L.append("## 逐条类型")
    L.append("")
    L.append("| id | gold | pred(majority) | strict | any |")
    L.append("|---|---|---|---|---|")
    for c in result["type_cases"]:
        L.append("| %s | %s | %s | %s | %s |" % (
            c["id"], c["gold"], "/".join(c["pred"]) or "—",
            "✓" if c["strict_hit"] else "✗", "✓" if c["any_hit"] else "✗"))
    L.append("")
    return "\n".join(L) + "\n"


def cmd_ready(args):
    """P0 开工门：cases/labels/frozen 三者一致且标注完整。"""
    issues = []
    try:
        cases_obj = _json_load(args.cases)
        cases = cases_obj.get("cases") if isinstance(cases_obj, dict) else cases_obj
    except Exception as e:
        print("cases 读取失败：%s" % e, file=sys.stderr)
        return 2
    if not isinstance(cases, list) or len(cases) != 45:
        issues.append("cases 不是 45 条")
        cases = cases if isinstance(cases, list) else []
    case_ids = [str(x.get("id") or "").strip() for x in cases]
    if len(set(case_ids)) != len(case_ids):
        issues.append("cases id 有重复")
    try:
        rows = load_label_rows(args.labels)
    except Exception as e:
        print("label 读取失败：%s" % e, file=sys.stderr)
        print("P0 未就绪：先完成 45 条人工标注并导出 label-45.json", file=sys.stderr)
        return 2
    val = validate_labels(rows, strict=True)
    if not val["ok"]:
        issues.append("标注未完成或有硬错误")
    label_ids = [str(x.get("id") or "").strip() for x in rows]
    if set(label_ids) != set(case_ids):
        issues.append("labels 与 cases 的 id 集合不一致")
    if not os.path.exists(args.frozen):
        issues.append("fixed_eval_set_v1.json 未生成")
    else:
        try:
            frozen = _json_load(args.frozen)
            expect = freeze_rows(rows)["fingerprint"]
            if frozen.get("fingerprint") != expect:
                issues.append("frozen 指纹与当前标注不一致，需重新 freeze")
        except Exception as e:
            issues.append("frozen 读取失败：%s" % e)
    result = {
        "ok": not issues,
        "n_cases": len(cases),
        "n_labels": len(rows),
        "label_validation": val,
        "frozen": args.frozen,
        "issues": issues,
    }
    print(json.dumps(result, ensure_ascii=False, indent=1))
    if issues:
        print("P0 未就绪：" + "；".join(issues), file=sys.stderr)
        return 2
    print("P0 就绪：45 条固定集已标注、已冻结、指纹一致")
    return 0

def cmd_validate(args):
    rows = load_label_rows(args.labels)
    res = validate_labels(rows, strict=args.strict)
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0 if res["ok"] else 2


def cmd_freeze(args):
    rows = load_label_rows(args.labels)
    val = validate_labels(rows, strict=True)
    if not val["ok"]:
        print("冻结失败：标注未完成或存在硬错误")
        print(json.dumps(val, ensure_ascii=False, indent=1))
        return 2
    frozen = freeze_rows(rows)
    out = args.out or os.path.join(HERE, "fixed_eval_set_v1.json")
    with io.open(out, "w", encoding="utf-8") as f:
        json.dump(frozen, f, ensure_ascii=False, indent=1)
    print("frozen %d | fingerprint %s" % (frozen["n"], frozen["fingerprint"]))
    print("->", out)
    return 0


def cmd_score(args):
    if not args.pred:
        print("至少给一个 --pred", file=sys.stderr)
        return 2
    labels = load_label_rows(args.labels)
    val = validate_labels(labels, strict=False)
    if not val["ok"]:
        print(json.dumps(val, ensure_ascii=False, indent=1), file=sys.stderr)
        return 2
    preds, sources = load_predictions(args.pred)
    require_ii = not bool(getattr(args, "allow_missing_input_integrity", False))
    res, missing = score(labels, preds, require_runs=args.require_runs,
                         require_input_integrity=require_ii)
    res["label_file"] = args.labels
    res["sources"] = sources
    if args.out_json:
        with io.open(args.out_json, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=1)
    if args.out_md:
        with io.open(args.out_md, "w", encoding="utf-8") as f:
            f.write(render_markdown(res, sources, args.labels))
    ii = res["input_integrity"]
    print("presence TP/FP/FN/TN = %d/%d/%d/%d | type %d/%d | missing %d | single-run cases %d | input gate %s (%d/%d)" % (
          res["presence"]["tp"], res["presence"]["fp"], res["presence"]["fn"], res["presence"]["tn"],
          res["type"]["strict_hit"], res["type"]["n"], res["n_missing"],
          len(res["run_quality"]["single_run_cases"]),
          "PASS" if ii.get("gate_ok") else "FAIL", ii.get("valid_cases", 0), ii.get("n_predicted_cases", 0)))
    if args.out_md:
        print("->", args.out_md)
    if args.out_json:
        print("->", args.out_json)
    if not ii.get("gate_ok"):
        print("错误：输入完整性门不通过，对外指标不可用；仅 legacy 诊断可用 --allow-missing-input-integrity", file=sys.stderr)
        return 4
    if res["run_quality"]["single_run_cases"] and args.require_runs > 1:
        print("警告：存在少于 %d 跑的样本，对外指标不可用" % args.require_runs, file=sys.stderr)
        return 3
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="carvlm 固定集校验/冻结/评分")
    sub = ap.add_subparsers(dest="cmd", required=True)
    pv = sub.add_parser("validate")
    pv.add_argument("--labels", required=True)
    pv.add_argument("--strict", action="store_true", help="冻结前：不允许未评/待定")
    pv.set_defaults(func=cmd_validate)
    pr = sub.add_parser("ready")
    pr.add_argument("--labels", default=os.path.join(ROOT, "label-45.json"))
    pr.add_argument("--cases", default=os.path.join(HERE, "fixed_cases_45.json"))
    pr.add_argument("--frozen", default=os.path.join(HERE, "fixed_eval_set_v1.json"))
    pr.set_defaults(func=cmd_ready)
    pf = sub.add_parser("freeze")
    pf.add_argument("--labels", required=True)
    pf.add_argument("--out", default="")
    pf.set_defaults(func=cmd_freeze)
    ps = sub.add_parser("score")
    ps.add_argument("--labels", required=True)
    ps.add_argument("--pred", action="append", default=[])
    ps.add_argument("--require-runs", type=int, default=3)
    ps.add_argument("--out-json", default="")
    ps.add_argument("--out-md", default="")
    ps.add_argument("--allow-missing-input-integrity", action="store_true",
                    help="仅用于旧结果诊断：允许历史结果缺少输入审计；已存在的不安全运输仍会拦截")
    ps.set_defaults(func=cmd_score)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
