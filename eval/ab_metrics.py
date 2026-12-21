# -*- coding: utf-8 -*-
"""A/B 结果统计：品牌、规则层违规类型、成本。"""
from __future__ import annotations

import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))

HUMAN_MAP = {
    "占两个车位": ["占两个车位", "压线"],
    "压线/跨位": ["压线", "占两个车位"],
    "停人行道或黄线区": ["停人行道或黄线区"],
    "堵出入口": ["堵通道"],
}


def main():
    d = json.load(open(os.path.join(HERE, "results", "ab_twopass", "ab.json"), encoding="utf-8"))
    rows = d["rows"]
    lines = ["# 两遍式 A/B（真实模型，规则层 v1.0）", "",
             "| 用例 | 人工品牌 | 人工违规 | A品牌 | A违规类型 | B品牌 | B违规类型 | 命中A/B | tokens A/B |",
             "|---|---|---|---|---|---|---|---|---|"]
    n = len(rows)
    typed = [r for r in rows if HUMAN_MAP.get((r.get("label") or {}).get("r"))]
    hit_a = hit_b = 0
    brand_n = brand_a = brand_b = 0
    tok_a = tok_b = 0
    for r in rows:
        h = r.get("label") or {}
        hb, hr = h.get("b"), h.get("r")
        a, b = r["A"], r["B"]
        ta = a.get("violation_types") or []
        tb = b.get("violation_types") or []
        want = HUMAN_MAP.get(hr) or []
        ha = int(bool(set(ta) & set(want)))
        hbb = int(bool(set(tb) & set(want)))
        hit_a += ha
        hit_b += hbb
        if hb in ("理想", "特斯拉", "问界", "比亚迪", "小米", "宝马", "奥迪", "雷克萨斯", "红旗", "捷途"):
            brand_n += 1
            brand_a += int(a.get("brand") == hb)
            brand_b += int(b.get("brand") == hb)
        tok_a += a.get("total_tokens") or 0
        tok_b += b.get("total_tokens") or 0
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %d/%d | %s/%s |" % (
            r["id"], hb, hr, a.get("brand") or "-", "/".join(ta) or "-",
            b.get("brand") or "-", "/".join(tb) or "-", ha, hbb,
            a.get("total_tokens") or "-", b.get("total_tokens") or "-"))
    lines += ["", "## 汇总", "",
              "- 有效样本：%d" % n,
              "- 有明确违规类型的样本：%d（A 命中 %d / B 命中 %d）" % (len(typed), hit_a, hit_b),
              "- 违规类型产出：A %d 条 / B %d 条" % (sum(len(r["A"].get("violation_types") or []) for r in rows),
                                                   sum(len(r["B"].get("violation_types") or []) for r in rows)),
              "- tokens 合计：A %d / B %d" % (tok_a, tok_b)]
    if brand_n:
        lines.append("- 品牌准确率：A %d/%d / B %d/%d" % (brand_a, brand_n, brand_b, brand_n))
    open(os.path.join(HERE, "results", "ab_twopass", "metrics.md"), "w", encoding="utf-8").write("\n".join(lines))
    print("\n".join(lines[6:]))


if __name__ == "__main__":
    main()