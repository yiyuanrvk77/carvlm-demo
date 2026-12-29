# -*- coding: utf-8 -*-
"""重跑 v11 摘要的确定性质检并生成 A/B 对照报告（不调用模型）。"""
from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import refresh_summaries as R  # noqa: E402
import video_evidence as V  # noqa: E402


def read_jsonl(path):
    return [json.loads(line) for line in open(path, encoding="utf-8") if line.strip()]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default=os.path.join(HERE, "results_sum45_v11_frame_refs", "results.jsonl"))
    ap.add_argument("--out-json", default=os.path.join(ROOT, "v11-ab15.json"))
    ap.add_argument("--out-md", default=os.path.join(ROOT, "v11-AB15-摘要对照-20261228.md"))
    ap.add_argument("--min-chars", type=int, default=500)
    args = ap.parse_args(argv)
    rows = read_jsonl(args.results)
    maas_cache = json.load(open(os.path.join(HERE, "maas-detail-cache.json"), encoding="utf-8"))
    out = []
    for row in rows:
        s = row.get("summary") or {}
        pack = row.get("event_pack") or {}
        eng = pack.setdefault("engineering", {})
        if not eng.get("geometry_contract"):
            corpus = " ".join(str(x.get("text") or "") for x in (pack.get("timeline") or []))
            terms = [x for x in ("车轮", "轮位", "车位线", "分隔线", "黄线", "实线", "通道", "出入口", "盲道", "斑马线") if x in corpus]
            eng["geometry_contract"] = {"engine_available": True, "structured_wheel_line_n": 0,
                                        "geometry_terms": terms, "decision_allowed": False,
                                        "reason": "有结构化轮位-线关系才允许进入确定性几何核验"}
        text = V.strip_banned_conclusions(R.sanitize_human_summary(s.get("human_summary") or ""))
        text = re.sub(r"工程核验：.*$", "", text, flags=re.S).strip()
        text = re.sub(r"证据缺口：.*$", "", text, flags=re.S).strip()
        text = re.sub(r"跨帧对象轨迹：.*$", "", text, flags=re.S).strip()
        # 不能把句末标点一起清掉：旧逻辑对整段 strip(" 。")，会把每条摘要的收尾句号都吃掉。
        text = text.rstrip("，,、；;：: \n")
        if text and text[-1] not in "。！？；":
            text += "。"
        decl = len(s.get("timeline_narrative") or [])
        val = V.validate_v11_text(text, pack, min_chars=args.min_chars, declared_stages=decl)
        if not val["ok"]:
            fb = V.strip_banned_conclusions(V.compose_fallback_summary(pack, s))
            fb_val = V.validate_v11_text(fb, pack, min_chars=args.min_chars, declared_stages=decl)
            if (fb_val["ok"], fb_val["metrics"].get("coverage", 0), len(fb)) > (val["ok"], val["metrics"].get("coverage", 0), len(text)):
                text, val, s["selected_source"] = fb, fb_val, "fallback_postprocess"
        s["human_summary"] = text
        s["validation_v11"] = val
        s["summary_chars"] = len(text)
        maas = str((maas_cache.get(row.get("id")) or {}).get("ai_summary") or "")
        s["maas_summary_chars"] = len(maas)
        s["chars_vs_maas"] = round(len(text) / max(1, len(maas)), 3)
        required = [x for x in (pack.get("required_terms") or []) if x]
        def cover(t, body):
            return any(a in body for a in V.TERM_ALIASES.get(t, [t]))
        v11_cov = [x for x in required if cover(x, text)]
        maas_cov = [x for x in required if cover(x, maas)]
        eng = pack.get("engineering") or {}
        row_summary = {
            "id": row.get("id"), "title": row.get("title"),
            "v11": text, "maas": maas,
            "v11_chars": len(text), "maas_chars": len(maas),
            "v11_validation": val,
            "v11_frame_refs": (val["metrics"].get("frame_refs") or []),
            "v11_required_coverage": round(100.0 * len(v11_cov) / max(1, len(required)), 1),
            "maas_required_coverage": round(100.0 * len(maas_cov) / max(1, len(required)), 1),
            "v11_covered_terms": v11_cov, "maas_covered_terms": maas_cov,
            "v11_banned": V.banned_hits(text), "maas_banned": V.banned_hits(maas),
            "v11_tracks": len(pack.get("tracks") or []),
            "v11_timeline_facts": len(pack.get("timeline") or []),
            "v11_event_stats": pack.get("stats") or {},
            "engineering": {
                "detection_modes": (eng.get("detection") or {}).get("modes"),
                "detection_fallback_frames": (eng.get("detection") or {}).get("fallback_frames"),
                "quality_gate": eng.get("quality_gate"),
                "shot_coverage": ((eng.get("frame_selection") or {}).get("shot_coverage") or {}),
                "frame_integrity": {k: (eng.get("frame_integrity") or {}).get(k) for k in ("ok", "transport", "unique_frame_hashes", "risky_pair_count")},
                "subject_crop": eng.get("subject_crop"),
                "rule_layer": eng.get("rule_layer"),
                "decision_policy": eng.get("decision_policy"),
                "catalog": eng.get("catalog") or {},
                "voiceprint": eng.get("voiceprint") or {},
                "facts": eng.get("facts") or [],
            },
            "selected_source": s.get("selected_source"),
        }
        out.append(row_summary)

    ok = [x for x in out if x["v11_validation"]["ok"]]
    with_maas = [x for x in out if x["maas_chars"]]
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "n": len(out), "gate_pass": len(ok),
        "v11_chars_p50": statistics.median([x["v11_chars"] for x in out]),
        "v11_chars_mean": round(statistics.mean([x["v11_chars"] for x in out]), 1),
        "maas_chars_p50": statistics.median([x["maas_chars"] for x in with_maas]) if with_maas else None,
        "maas_chars_mean": round(statistics.mean([x["maas_chars"] for x in with_maas]), 1) if with_maas else None,
        "v11_ge_maas": sum(1 for x in with_maas if x["v11_chars"] >= x["maas_chars"]),
        "v11_ge_maas_denominator": len(with_maas),
        "v11_req_coverage_mean": round(statistics.mean([x["v11_required_coverage"] for x in out]), 1),
        "maas_req_coverage_mean": round(statistics.mean([x["maas_required_coverage"] for x in out]), 1),
        "v11_frame_ref_cases": sum(1 for x in out if (x.get("v11_frame_refs") or [])),
        "v11_frame_ref_total": sum(len(x.get("v11_frame_refs") or []) for x in out),
        "v11_banned_cases": sum(1 for x in out if x["v11_banned"]),
        "maas_banned_cases": sum(1 for x in out if x["maas_banned"]),
        "engineering_counts": {
            "detection_fallback_cases": sum(1 for x in out if (x["engineering"].get("detection_fallback_frames") or 0) > 0),
            "detection_fallback_frames": sum(int(x["engineering"].get("detection_fallback_frames") or 0) for x in out),
            "shot_coverage_100_cases": sum(1 for x in out if (x["engineering"].get("shot_coverage") or {}).get("coverage_pct") == 100.0),
            "quality_gate_pass_cases": sum(1 for x in out if (x["engineering"].get("quality_gate") or {}).get("ok")),
            "subject_crop_cases": sum(1 for x in out if (x["engineering"].get("subject_crop") or {}).get("used")),
            "frame_integrity_risky_cases": sum(1 for x in out if (x["engineering"].get("frame_integrity") or {}).get("risky_pair_count")),
            "auto_disposition_allowed_cases": sum(1 for x in out if (x["engineering"].get("rule_layer") or {}).get("auto_disposition_allowed")),
            "kg_alias_total": sum(len(((x["engineering"].get("catalog") or {}).get("alias_matches") or [])) for x in out),
            "kg_entity_total": sum(len(((x["engineering"].get("catalog") or {}).get("entity_matches") or [])) for x in out),
            "kg_cases_with_hits": sum(1 for x in out if ((x["engineering"].get("catalog") or {}).get("alias_matches") or (x["engineering"].get("catalog") or {}).get("entity_matches"))),
            "voiceprint_candidate_cases": sum(1 for x in out if int((x["engineering"].get("voiceprint") or {}).get("candidate_count") or 0) > 0),
            "voiceprint_hits": sum(int((x["engineering"].get("voiceprint") or {}).get("match_count") or 0) for x in out),
            "voiceprint_pending_review": sum(int((x["engineering"].get("voiceprint") or {}).get("pending_review_count") or 0) for x in out),
        },
        "cases": out,
    }
    with open(args.out_json, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    with open(args.results, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    L = ["# v11 高密度摘要 A/B smoke（15 条）", "",
         "> 这轮不是固定集正式验收，只验证 v11 事实包/摘要/质检是否比 v10 更接近读摘要约等于看视频。", "",
         "## 总览", "",
         "| 指标 | v11 | MaaS ai_summary |", "|---|---:|---:|",
         "| 条数 | %d | %d |" % (len(out), len(with_maas)),
         "| 摘要长度 p50 | %s 字 | %s 字 |" % (report["v11_chars_p50"], report["maas_chars_p50"]),
         "| 摘要长度均值 | %s 字 | %s 字 |" % (report["v11_chars_mean"], report["maas_chars_mean"]),
         "| 必含事实覆盖均值 | %.1f%% | %.1f%% |" % (report["v11_req_coverage_mean"], report["maas_req_coverage_mean"]),
         "| 关键事实帧引用 | %d 条 / %d 处 | - |" % (report["v11_frame_ref_cases"], report["v11_frame_ref_total"]),
         "| 越权否定结论条数 | %d | %d |" % (report["v11_banned_cases"], report["maas_banned_cases"]),
         "| v11 长度 >= MaaS | %d/%d | - |" % (report["v11_ge_maas"], report["v11_ge_maas_denominator"]),
         "| 质检通过 | %d/%d | - |" % (report["gate_pass"], len(out)), "",
         "## 工程调优证据", "",
         "| 项 | 数值 |", "|---|---:|",
         "| 启用检测三级兜底 | %d 条 / %d 帧 |" % (report["engineering_counts"]["detection_fallback_cases"], report["engineering_counts"]["detection_fallback_frames"]),
         "| 平台镜头覆盖 100%% | %d/%d |" % (report["engineering_counts"]["shot_coverage_100_cases"], len(out)),
         "| 输入质量门通过 | %d/%d |" % (report["engineering_counts"]["quality_gate_pass_cases"], len(out)),
         "| 使用主体裁剪 | %d/%d |" % (report["engineering_counts"]["subject_crop_cases"], len(out)),
         "| 近似帧高风险提示 | %d 条 |" % report["engineering_counts"]["frame_integrity_risky_cases"],
         "| 自动处置放行 | %d 条 |" % report["engineering_counts"]["auto_disposition_allowed_cases"],
         "| maas-catalog 实体消歧 | %d 条 / %d 条（%d/%d 案例） |" % (report["engineering_counts"]["kg_alias_total"], report["engineering_counts"]["kg_entity_total"], report["engineering_counts"]["kg_cases_with_hits"], len(out)),
         "| 声纹二值命中 / pending review | %d 条 / %d 条（%d/%d 案例） |" % (report["engineering_counts"]["voiceprint_hits"], report["engineering_counts"]["voiceprint_pending_review"], report["engineering_counts"]["voiceprint_candidate_cases"], len(out)), "",
         "## 逐条", "",
         "| id | v11 字 | MaaS 字 | 必含覆盖 | 阶段 | 轨迹 | 质检 | 备注 |",
         "|---|---:|---:|---:|---:|---:|---|---|"]
    for x in out:
        m = x["v11_validation"]["metrics"]
        note = "；".join(x["v11_validation"]["errors"][:2]) or "通过"
        L.append("| %s | %d | %d | %.1f%% | %d | %d | %s | %s |" % (
            x["id"], x["v11_chars"], x["maas_chars"], x["v11_required_coverage"],
            m.get("stage_markers", 0), x["v11_tracks"], "通过" if x["v11_validation"]["ok"] else "未过", note))
    L += ["", "## 口径说明", "",
          "- 关键事实帧引用只接受“帧N（X.Xs）”，N 和 X 必须对应该条实际选帧；“越界/时间不一致/内部字段”会在生成阶段判失败。",
          "- 必含事实覆盖来自 v11 event pack 的 required_terms（品牌、地点、关键对象/证据词），同口径对 MaaS 摘要重算；不是人工四槽金标。",
          "- 越权否定结论是机器扫词，最终仍要人工看语境。",
          "- 15 条只用于 smoke，不能替代固定集 45 条人工标注和三跑指标。", ""]
    open(args.out_md, "w", encoding="utf-8").write("\n".join(L))
    print(json.dumps({k: v for k, v in report.items() if k != "cases"}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
