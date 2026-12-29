# -*- coding: utf-8 -*-
"""生成可点击标注页：并集题面裁表 / 品牌复核。

数据源：
- eval/summary_equivalence_pilot/union_adjudication.csv（并集候选）
- eval/summary_equivalence_pilot/brand_visibility_review.csv（15 条目标品牌）
- eval/summary_equivalence_pilot/brand_trace_audit.csv（42 行品牌审计）
- eval/results_sum45_v11_frame_refs/results.jsonl（取 carocr 地名做路名建议）

输出：仓库根目录 review-union.html / review-brand.html（review-index.html 为静态入口）。
"""
from __future__ import annotations

import csv
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
EVAL = os.path.dirname(HERE)
ROOT = os.path.dirname(EVAL)
RESULTS = os.path.join(EVAL, "results_sum45_v11_frame_refs", "results.jsonl")

BRANDS = "华为 智界 小鹏 蔚来 极氪 特斯拉 理想 比亚迪 长安 路虎 日产 奔驰 宝马 奥迪 大众 丰田 本田 吉利 问界 AITO 赛力斯 小米 五菱 别克 奇瑞 埃安 深蓝 岚图 领克 腾势 凯迪拉克 宝骏 极越 智己".split()
NON_VEHICLE = ["Wahaha", "漫花", "广东城裕达", "龙膜"]


def read_csv(name):
    with open(os.path.join(HERE, name), encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def ocr_roads():
    out = {}
    for line in open(RESULTS, encoding="utf-8"):
        if not line.strip():
            continue
        row = json.loads(line)
        names = []
        for fact in ((row.get("event_pack") or {}).get("timeline") or []):
            if "carocr" not in str(fact.get("source") or ""):
                continue
            for name in re.findall(r"[\u4e00-\u9fa5]{2,4}路", str(fact.get("text") or "")):
                if name not in names:
                    names.append(name)
        out[row.get("id")] = names
    return out


def suggest(row, roads):
    term, case, note = row["term"], row["case_id"], row["note"] or ""
    if row["evidence_grounded"] == "0":
        return "drop", "证据文本无落点（推断词或未存盘的平台正文）"
    if term in NON_VEHICLE:
        return "drop", "非整车品牌，不进题面"
    if term.endswith("路"):
        if term in (roads.get(case) or []):
            return "keep", "OCR 实读到该地名"
        return "drop", "只出现在平台 scene 线索，OCR 未读到"
    if "同族变体" in note:
        return "drop", "同族变体，合并到短词"
    if row["source"] == "MaaS" and term not in BRANDS:
        return "drop", "MaaS 侧候选，证据落点弱"
    return "keep", row["source"] + " 题面，证据有落点"


def union_rows():
    roads = ocr_roads()
    out = []
    for row in read_csv("union_adjudication.csv"):
        sug, why = suggest(row, roads)
        out.append({"id": row["case_id"] + "|" + row["term"], "case": row["case_id"], "term": row["term"],
                    "source": row["source"], "grounded": row["evidence_grounded"] == "1",
                    "v11": row["v11_has"] == "1", "maas": row["maas_has"] == "1",
                    "note": row["note"], "sug": sug, "why": why})
    rep = json.load(open(os.path.join(ROOT, "v11-ab15.json"), encoding="utf-8"))
    order = {c["id"]: i for i, c in enumerate(rep["cases"])}
    out.sort(key=lambda r: (order.get(r["case"], 99), r["term"]))
    return out


def render(template, out_name, pairs):
    text = open(os.path.join(HERE, template), encoding="utf-8").read()
    for key, value in pairs:
        text = text.replace(key, value)
    path = os.path.join(ROOT, out_name)
    open(path, "w", encoding="utf-8").write(text)
    return os.path.getsize(path)


def main():
    rows = union_rows()
    vis = read_csv("brand_visibility_review.csv")
    audit = [r for r in read_csv("brand_trace_audit.csv") if r.get("cited_in_v11") == "yes"]
    union_bytes = render("review_union_template.html", "review-union.html", [
        ("@@DATA@@", json.dumps(rows, ensure_ascii=False)),
        ("@@KEEP@@", str(sum(1 for r in rows if r["sug"] == "keep"))),
        ("@@DROP@@", str(sum(1 for r in rows if r["sug"] == "drop"))),
    ])
    brand_bytes = render("review_brand_template.html", "review-brand.html", [
        ("@@DATA_A@@", json.dumps(vis, ensure_ascii=False)),
        ("@@DATA_B@@", json.dumps(audit, ensure_ascii=False)),
    ])
    print(json.dumps({"union_rows": len(rows), "union_bytes": union_bytes,
                      "brand_vis": len(vis), "brand_rows": len(audit), "brand_bytes": brand_bytes}, ensure_ascii=False))


if __name__ == "__main__":
    main()
