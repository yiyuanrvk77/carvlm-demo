# -*- coding: utf-8 -*-
"""合并品牌三级可见度人工标注，并按严格/宽松两种口径算两臂品牌 precision / recall。

输入：
- --filled review-brand 页导出的 CSV（case_id,visibility_3level,note；值 clear/partial/invisible）
- brand_visibility_review.csv（已有 MaaS / v11 的 ideal_status）
- brand_audit.json（与 v11-ab15.json cases 同序的 maas/v11 审校结果）

口径：
- 真值 positive：strict = 仅“清晰可见”；broad = “清晰可见 + 部分可见”。
- 预测 positive：该臂 ideal_status == confirmed_visible。
- 输出 strict / broad 两套 precision / recall，并列出每例对照，不伪造单一数字。
"""
from __future__ import annotations

import argparse
import csv
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
EVAL = os.path.dirname(HERE)
ROOT = os.path.dirname(EVAL)
LABELS = {"clear": "清晰可见", "partial": "部分可见", "invisible": "不可见"}


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def merge(filled):
    base = {r["case_id"]: r for r in read_csv(os.path.join(HERE, "brand_visibility_review.csv"))}
    out = {}
    for row in filled:
        cid = row.get("case_id")
        level = str(row.get("visibility_3level") or "").strip()
        if cid in base and level in LABELS:
            out[cid] = {"level": level, "label": LABELS[level], "note": row.get("note") or ""}
    return base, out


def arm_scores(cases, truth, arm, positive_levels):
    tp = fp = fn = tn = 0
    for c in cases:
        cid = c["id"]
        if cid not in truth:
            continue
        gt_pos = truth[cid]["level"] in positive_levels
        status = str(((c.get(arm) or {}).get("ideal_status")) or "")
        pred_pos = status == "confirmed_visible"
        if gt_pos and pred_pos:
            tp += 1
        elif pred_pos:
            fp += 1
        elif gt_pos:
            fn += 1
        else:
            tn += 1
    precision = round(100.0 * tp / (tp + fp), 1) if (tp + fp) else None
    recall = round(100.0 * tp / (tp + fn), 1) if (tp + fn) else None
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": precision, "recall": recall}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--filled", required=True)
    ap.add_argument("--out", default=os.path.join(HERE, "brand_visibility_scores.json"))
    args = ap.parse_args(argv)
    base, truth = merge(read_csv(args.filled))
    rep = json.load(open(os.path.join(ROOT, "v11-ab15.json"), encoding="utf-8"))
    cases = rep["cases"]
    audit = json.load(open(os.path.join(HERE, "brand_audit.json"), encoding="utf-8"))
    by_arm = []
    for c, a in zip(cases, audit):
        by_arm.append({"id": c["id"], "maas": a.get("maas") or {}, "v11": a.get("v11") or {}})
    rows = []
    for c in cases:
        cid = c["id"]
        t = truth.get(cid)
        if not t:
            continue
        a = next((x for x in by_arm if x["id"] == cid), {})
        rows.append({"case_id": cid, "gt": t["label"], "maas": str(((a.get("maas") or {}).get("ideal_status")) or ""),
                     "v11": str(((a.get("v11") or {}).get("ideal_status")) or "")})
    result = {"n_labelled": len(truth), "n_cases": len(cases),
              "strict": {"gt": "仅清晰可见", "maas": arm_scores(by_arm, truth, "maas", {"clear"}),
                         "v11": arm_scores(by_arm, truth, "v11", {"clear"})},
              "broad": {"gt": "清晰可见+部分可见", "maas": arm_scores(by_arm, truth, "maas", {"clear", "partial"}),
                        "v11": arm_scores(by_arm, truth, "v11", {"clear", "partial"})},
              "rows": rows}
    json.dump(result, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps({k: result[k] for k in ("n_labelled", "strict", "broad")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
