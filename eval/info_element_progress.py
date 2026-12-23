# -*- coding: utf-8 -*-
"""信息要素召回：人工标注聚合器（v2，与违规 P/R 分列）。

标注 schema v2：
- 每槽按实体条目拆开：主体车 / 他车 / 门店产品 / 环境；
- 每条 status = covered | partial | missing | wrong；
- hallucination 单独标记；
- 人工品牌状态 unidentifiable 的样本从违规召回分母剔除，但保留摘要质量标注。
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import eval_policy as EP  # noqa: E402

DEFAULT = os.path.join(ROOT, "信息要素标注-20261222.json")
OUT = os.path.join(ROOT, "信息要素召回-20261222.md")
TOTAL_ACTIVE = 149


def _load_json(path, default):
    if not os.path.exists(path):
        return default
    return json.load(open(path, encoding="utf-8"))


def make_template():
    v3 = {}
    p = os.path.join(ROOT, "_exp_v3_all.jsonl")
    if os.path.exists(p):
        for line in open(p, encoding="utf-8"):
            try:
                r = json.loads(line)
            except Exception:
                continue
            v3[str(r.get("id"))] = r
    meta = {x["id"]: x for x in _load_json(os.path.join(ROOT, "_merged37_v2.json"), [])}
    data = _load_json(os.path.join(ROOT, "_info_elements_data.json"), [])
    out = {}
    for d in data:
        cid = str(d.get("id"))
        m = meta.get(cid, {})
        r = v3.get(cid, {})
        raw_type = str(m.get("人工行为类型") or "")
        manual_types = [raw_type.split("·", 1)[1].strip()] if "·" in raw_type and raw_type.split("·", 1)[1].strip() not in ("", "无") else []
        out[cid] = {
            "schema_version": 2,
            "path": d.get("route") or m.get("path") or "video_multimodal",
            "title": d.get("title") or "",
            "scenario_tags": [],
            "difficulty_tags": [],
            "modality_flags": {"visual": True, "ocr": False, "asr": False, "bgm": False, "title_metadata": True},
            "human_summary": d.get("human") or m.get("human_summary") or "",
            "system_decision": m.get("对外判定（v3三跑）") or "未计入P/R",
            "vote_pattern": m.get("三跑票型") or "—",
            "run_brands": m.get("逐跑品牌") or "—",
            "run_types": m.get("逐跑类型") or "—",
            "system_types": m.get("系统类型") or [],
            "type_match": m.get("类型一致") or "—",
            "manual_types": manual_types,
            "human_brand_status": m.get("人工品牌状态") or "待人工确认",
            "exclude_from_recall": bool(m.get("是否从违规召回分母剔除")),
            "leak_attribution": m.get("漏判归因") or "—",
            "hallucination_note": "",
            "reviewed": False,
            "revealed": False,
            "unclear": False,
            "unclear_reason": "",
            "second_review_status": "not_required",
            "annotator_id": "",
            "what_happened": [],
            "brands_models": [],
            "location": [],
            "disposition": [],
            "hallucinations": [],
        }
    json.dump(out, open(DEFAULT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("已写标注模板：", DEFAULT)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--labels", default=DEFAULT)
    ap.add_argument("--template", action="store_true", help="从 v3 + 37 条元数据生成 v2 空模板")
    args = ap.parse_args(argv)
    if args.template or not os.path.exists(args.labels):
        return make_template()
    data = json.load(open(args.labels, encoding="utf-8"))
    rows = list(data.values())
    all_score = EP.score_info_elements(rows)
    by_path = {}
    for route in ("video_multimodal", "single_image_summary", "reuse_summary"):
        sub = [v for v in rows if (v.get("path") or "video_multimodal") == route]
        by_path[route] = EP.score_info_elements(sub)
    def group_scores(field):
        groups = collections.defaultdict(list)
        for v in rows:
            if field == "modality_flags":
                keys = [k for k, on in (v.get("modality_flags") or {}).items() if on]
            else:
                keys = v.get(field) or []
            for k in keys:
                groups[str(k)].append(v)
        return {k: EP.score_info_elements(vs) for k, vs in groups.items()}

    scenario_scores = group_scores("scenario_tags")
    modality_scores = group_scores("modality_flags")
    brand_status = collections.Counter(str(v.get("human_brand_status") or "未填") for v in rows)
    scenario_counts = collections.Counter(t for v in rows for t in (v.get("scenario_tags") or []))
    difficulty_counts = collections.Counter(t for v in rows for t in (v.get("difficulty_tags") or []))
    modality_counts = collections.Counter(k for v in rows for k, on in (v.get("modality_flags") or {}).items() if on)
    excluded = sum(1 for v in rows if v.get("exclude_from_recall"))
    typed = [v for v in rows if v.get("type_match") in ("一致", "不一致")]
    type_ok = sum(1 for v in typed if v.get("type_match") == "一致")
    type_rate = round(100.0 * type_ok / len(typed), 1) if typed else None
    filled = sum(1 for v in rows if any((v.get(k) or []) for k in EP.SUMMARY_SLOTS))

    def pct(v):
        return "-" if v is None else "%.1f%%" % v

    L = ["# 信息要素召回（人工标注 v2）", "",
         "> 与违规 P/R 分列。覆盖按条目计：covered / partial / missing / wrong 四档；hallucination 单独报。",
         "> 数据口径：149 条活跃样本；unclear/排除保留在标注进度中，但不进 P/R。人工品牌不可辨识样本单列，并从违规召回分母剔除。", "",
         "## 进度", "", "| 项 | 数值 |", "|---|---:|",
         f"| 数据总目标 | {TOTAL_ACTIVE} |",
         "| 全局已人工核对 | 37 |",
         "| 全局剩余待标 | 112 |",
         "| unclear/排除（保留进度、不计 P/R） | 11 |",
         f"| 本批 schema v2 模板 | {len(rows)} |",
         f"| 已填至少一个要素 | {filled} |",
         f"| 人工不可辨识（从违规召回分母剔除） | {excluded} |",
         f"| 类型一致率（有类型的命中样本） | {'-' if type_rate is None else '%.1f%%' % type_rate} |",
         f"| hallucination 涉及用例 | {all_score['hallucination_cases']} |", "",
         "## 品牌可辨识性分布", "", "| 状态 | 条数 |", "|---|---:|"]
    for k, n in brand_status.most_common():
        L.append(f"| {k} | {n} |")
    L += ["", "## 场景与模态覆盖", "", "| 维度 | 分布 |", "|---|---|",
          "| 场景标签 | %s |" % ("，".join("%s:%d" % kv for kv in scenario_counts.most_common()) or "未标"),
          "| 模态开启 | %s |" % ("，".join("%s:%d" % kv for kv in sorted(modality_counts.items())) or "未标"),
          "| 难度标签 | %s |" % ("，".join("%s:%d" % kv for kv in difficulty_counts.most_common()) or "未标")]
    L += ["", "## 四档结果", "", "| 指标 | 数值 |", "|---|---:|",
          f"| 要素总数 | {all_score['total']} |",
          f"| covered | {pct(all_score['covered_rate'])} |",
          f"| partial | {pct(all_score['partial_rate'])} |",
          f"| missing | {pct(all_score['missing_rate'])} |",
          f"| wrong | {pct(all_score['wrong_rate'])} |",
          f"| 加权覆盖（covered=1, partial=0.5） | {pct(all_score['weighted_coverage'])} |",
          f"| hallucination | {all_score['hallucination']} 条 / {pct(all_score['hallucination_rate'])} |", "",
          "## 分槽位", "",
          "| 槽位 | 要素数 | covered | partial | missing | wrong | 加权覆盖 | hallucination |",
          "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for k, d in all_score["by_slot"].items():
        L.append("| %s | %d | %d | %d | %d | %d | %s%% | %d |" % (
            EP.SUMMARY_SLOTS[k], d["total"], d["covered"], d["partial"], d["missing"], d["wrong"],
            d["weighted_coverage"] if d["weighted_coverage"] is not None else "-", d["hallucination"]))
    def pct(v):
        return "-" if v is None else "%.1f%%" % v

    def macro(items, key):
        vals = [s[key] for s in items.values() if s.get("total")]
        return round(sum(vals) / len(vals), 1) if vals else None
    L += ["", "## 分场景（等权宏平均，防单场景占比拉高）", "",
          "| 场景标签 | 用例 | 要素 | covered | weighted | wrong | hallucination |",
          "|---|---:|---:|---:|---:|---:|---:|"]
    for k, s in sorted(scenario_scores.items(), key=lambda kv: (-kv[1]["total"], kv[0])):
        L.append("| %s | %d | %d | %s%% | %s%% | %s%% | %d |" % (
            k, s["cases"], s["total"], s["covered_rate"] if s["covered_rate"] is not None else "-",
            s["weighted_coverage"] if s["weighted_coverage"] is not None else "-",
            s["wrong_rate"] if s["wrong_rate"] is not None else "-", s["hallucination"]))
    L.append("| **场景宏平均** | — | — | " + pct(macro(scenario_scores, "covered_rate")) + " | " + pct(macro(scenario_scores, "weighted_coverage")) + " | " + pct(macro(scenario_scores, "wrong_rate")) + " | — |")
    L += ["", "## 分模态", "",
          "| 模态 | 用例 | 要素 | covered | weighted | wrong | hallucination |",
          "|---|---:|---:|---:|---:|---:|---:|"]
    for k, s in sorted(modality_scores.items(), key=lambda kv: (-kv[1]["total"], kv[0])):
        L.append("| %s | %d | %d | %s%% | %s%% | %s%% | %d |" % (
            k, s["cases"], s["total"], s["covered_rate"] if s["covered_rate"] is not None else "-",
            s["weighted_coverage"] if s["weighted_coverage"] is not None else "-",
            s["wrong_rate"] if s["wrong_rate"] is not None else "-", s["hallucination"]))
    L.append("| **模态宏平均** | — | — | " + pct(macro(modality_scores, "covered_rate")) + " | " + pct(macro(modality_scores, "weighted_coverage")) + " | " + pct(macro(modality_scores, "wrong_rate")) + " | — |")

    L += ["", "## 分内容路径", "", "| 路径 | 要素数 | covered | weighted | wrong | hallucination |", "|---|---:|---:|---:|---:|---:|"]
    for route, s in by_path.items():
        L.append("| %s | %d | %s%% | %s%% | %s%% | %d |" % (
            route, s["total"], s["covered_rate"] if s["covered_rate"] is not None else "-",
            s["weighted_coverage"] if s["weighted_coverage"] is not None else "-",
            s["wrong_rate"] if s["wrong_rate"] is not None else "-", s["hallucination"]))
    L += ["", "## 判定归因字段", "",
          "标注表同时保留：逐跑品牌、逐跑类型、v3 票型、类型一致、漏判归因（品牌未识别 / 品牌对了但类型不符 / 摘要没提到违规事实 / 三跑多数票吃掉 / 人工也认不出）。",
          "", "> 注意：当前报告在标注数据为空时只展示 0 或空值，不代表模型质量分。"]
    open(OUT, "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("已写", OUT)
    print("cases", all_score["cases"], "elements", all_score["total"], "coverage", all_score["covered_rate"], "weighted", all_score["weighted_coverage"], "wrong", all_score["wrong_rate"], "hallucination", all_score["hallucination"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
