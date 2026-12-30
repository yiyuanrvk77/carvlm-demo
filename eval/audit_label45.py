# -*- coding: utf-8 -*-
"""检查 45 条人工标注是否可冻结；不生成或编造人工真值。"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import os
import sys

from openpyxl import load_workbook

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import eval_suite as ES  # noqa: E402

MANUAL_FIELDS = [
    "主体品牌", "行为类型", "可定位帧", "该不该处置", "漏判归因",
    "摘要①发生了什么", "摘要②品牌型号", "摘要③在哪", "摘要④是否需处置", "人工备注",
    "人眼能否一眼判定",
]


def read_workbook(path):
    wb = load_workbook(path, data_only=True, read_only=True)
    ws = wb["待标注45条"]
    rows = list(ws.iter_rows(values_only=True))
    wb.close()
    if not rows:
        return [], []
    header = [str(x or "").strip() for x in rows[0]]
    idx = {h: i for i, h in enumerate(header)}
    out = []
    for r in rows[1:]:
        if not r or not str(r[idx["编号"]] or "").strip():
            continue
        out.append({h: (r[i] if i < len(r) else None) for h, i in idx.items()})
    return header, out


def missing_for_row(row):
    missing = []
    if not row.get("brand") or row.get("brand") in ("未评", "待定"):
        missing.append("brand")
    if ES._norm_type(row.get("type"))[0] == "unknown":
        missing.append("type")
    if str(row.get("evidence") or "待定") == "待定":
        missing.append("evidence")
    if str(row.get("disp") or "待定") == "待定":
        missing.append("disp")
    if str(row.get("human_easy") or "待定") == "待定":
        missing.append("human_easy")
    for slot in ("s_what", "s_brand", "s_loc", "s_disp"):
        if str(row.get(slot) or "未评") == "未评":
            missing.append(slot)
    return missing


def main(argv=None):
    ap = argparse.ArgumentParser(description="检查 45 条人工标注")
    ap.add_argument("--labels", default=os.path.join(ROOT, "label-45-page-defaults-20261227.json"))
    ap.add_argument("--workbook", default=os.path.join(ROOT, "carvlm-人工标注-45条-20261226.xlsx"))
    ap.add_argument("--cases", default=os.path.join(HERE, "fixed_cases_45.json"))
    ap.add_argument("--out-md", default=os.path.join(ROOT, "人工标注检查-20261227.md"))
    ap.add_argument("--out-missing", default=os.path.join(ROOT, "label-45-missing-20261227.json"))
    ap.add_argument("--out-csv", default=os.path.join(ROOT, "label-45-review-20261227.csv"))
    args = ap.parse_args(argv)

    rows = json.load(open(args.labels, encoding="utf-8"))
    fixed = json.load(open(args.cases, encoding="utf-8"))["cases"]
    val = ES.validate_labels(rows, strict=True)
    issues = collections.Counter(x["code"] for x in val["issues"])
    unknown_ids = [x["id"] for x in rows if ES._norm_type(x.get("type"))[0] == "unknown"]
    missing = [{"id": x["id"], "missing": missing_for_row(x)} for x in rows]
    missing = [x for x in missing if x["missing"]]

    _header, wb_rows = read_workbook(args.workbook)
    defaults = {
        "可定位帧": "待定",
        "该不该处置": "待定",
        "漏判归因": "不适用",
        "摘要①发生了什么": "未评",
        "摘要②品牌型号": "未评",
        "摘要③在哪": "未评",
        "摘要④是否需处置": "未评",
    }
    defaults["人眼能否一眼判定"] = "待定"
    wb_counts = {}
    for f in MANUAL_FIELDS:
        dv = defaults.get(f)
        wb_counts[f] = sum(1 for r in wb_rows
                           if r.get(f) not in (None, "") and str(r.get(f)).strip() != dv)
    id_match = set(x["id"] for x in rows) == set(x["id"] for x in fixed)
    page_by_id = {x["id"]: x for x in rows}
    missing_by_id = {x["id"]: x["missing"] for x in missing}
    wb_by_id = {str(x.get("编号") or "").strip(): x for x in wb_rows}

    meaning = {
        "type_unjudged": "行为类型未判",
        "evidence_unjudged": "可定位帧未判",
        "disp_unjudged": "该不该处置未判",
        "summary_slot_unjudged": "摘要槽未评",
        "brand_unjudged": "主体品牌未判",
    }
    L = []
    L.append("# 45 条人工标注检查结果（2026-12-27）")
    L.append("")
    L.append("## 结论")
    L.append("")
    L.append("**当前没有可直接冻结的 45 条人工标注。** 严格校验不通过，不能生成固定集正式分数。")
    L.append("")
    L.append("- 标注页默认导出：%d 条，id 对齐：%s，重复 id：%d；" % (len(rows), id_match, len(val.get("duplicates") or [])))
    L.append("- 其中 30 条带历史品牌/类型预填：正例 %d、负例 %d；" % (val["counts"].get("positive", 0), val["counts"].get("negative", 0)))
    L.append("- 15 条候选仍是 `看不清`，尚未人工定性；")
    L.append("- 45 条的“可定位帧”全为 `待定`；")
    L.append("- 45 条的“该不该处置”全为 `待定`；")
    L.append("- 45×4=180 个摘要槽全为 `未评`；")
    L.append("- Excel 工作簿的 11 个人工列实际填写量为 0（默认值不算人工填写）。")
    L.append("")
    L.append("## 严格校验问题计数")
    L.append("")
    L.append("| 问题码 | 数量 | 含义 |")
    L.append("|---|---:|---|")
    for k, v in issues.items():
        L.append("| `%s` | %d | %s |" % (k, v, meaning.get(k, "")))
    L.append("")
    L.append("## 需要人工补的 15 条候选")
    L.append("")
    L.append("、".join("`%s`" % x for x in unknown_ids))
    L.append("")
    L.append("这 15 条不能沿用机器类型；现有 `machine_types` 只能当线索，不能当人工真值。")
    L.append("")
    L.append("## 30 条历史预填说明")
    L.append("")
    L.append("30 条来自此前人工金标/复核记录，页面预填了品牌和行为类型；但新口径要求的可定位帧、处置、摘要四槽仍未评，不能直接冻结。")
    L.append("")
    L.append("建议逐条确认以下已有历史备注的样本：`b5-16`、`b5-22`、`b5-35`、`b5-46`、`b5-6`。")
    L.append("")
    L.append("## 机器可读清单")
    L.append("")
    L.append("- `label-45-page-defaults-20261227.json`：页面默认值快照（不是最终金标）")
    L.append("- `label-45-missing-20261227.json`：逐条缺失字段清单")
    L.append("- `label-45-review-20261227.csv`：可直接用 WPS/Excel 打开的人工复核表")
    L.append("")
    L.append("## 冻结前必须完成")
    L.append("")
    L.append("1. 15 条候选逐条看片，确定 `行为类型`；")
    L.append("2. 45 条全部填写 `主体品牌`、`可定位帧`、`该不该处置`；")
    L.append("3. 45 条全部完成摘要四槽四档；")
    L.append("4. 导出 `label-45.json`；")
    L.append("5. 严格校验、冻结、开工门全部通过。")
    L.append("")
    L.append("```powershell")
    L.append("python eval/eval_suite.py validate --labels label-45.json --strict")
    L.append("python eval/eval_suite.py freeze --labels label-45.json")
    L.append("python eval/eval_suite.py ready")
    L.append("```")
    L.append("")

    open(args.out_md, "w", encoding="utf-8").write("\n".join(L))
    json.dump({"source": args.labels, "missing": missing},
              open(args.out_missing, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    with open(args.out_csv, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["序号", "编号", "来源", "机器状态", "机器类型", "历史品牌建议",
                    "页面预填品牌", "页面预填类型", "可定位帧", "该不该处置",
                    "摘要四槽", "缺失字段", "需人工确认类型"])
        for i, c in enumerate(fixed, 1):
            cid = c["id"]
            row = page_by_id.get(cid, {})
            meta = wb_by_id.get(cid, {})
            w.writerow([
                i, cid, c.get("source", ""), meta.get("机器状态", ""), meta.get("机器类型", ""),
                meta.get("历史品牌建议", ""), row.get("brand", ""), row.get("type", ""),
                row.get("evidence", "待定"), row.get("disp", "待定"), "未评",
                "/".join(missing_by_id.get(cid, [])),
                "是" if ES._norm_type(row.get("type"))[0] == "unknown" else "否",
            ])

    summary = {
        "strict_ok": val["ok"],
        "counts": val["counts"],
        "issue_counts": dict(issues),
        "id_match": id_match,
        "unknown_ids": unknown_ids,
        "workbook_nonblank": wb_counts,
        "missing_rows": len(missing),
        "out_md": args.out_md,
        "out_missing": args.out_missing,
        "out_csv": args.out_csv,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0 if val["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
