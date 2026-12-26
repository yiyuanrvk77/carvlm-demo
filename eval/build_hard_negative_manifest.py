# -*- coding: utf-8 -*-
"""汇总现有负例候选，生成硬负例清单（不自动宣布金标）。

来源：
  _neg_prelim.json        12/25 的 29 条初判（有/待/无）
  _fp_neg_cases.json      既有视检负例

输出只是候选清单；ambiguous 必须人工定，不能混入验收集。
"""
from __future__ import annotations

import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRELIM = os.path.join(ROOT, "_neg_prelim.json")
FP_NEG = os.path.join(ROOT, "_fp_neg_cases.json")
OUT = os.path.join(ROOT, "eval", "hard_negative_manifest.json")


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main():
    prelim = load(PRELIM)
    fp = load(FP_NEG)
    why = prelim.get("why") or {}
    cases = []
    seen = set()
    for cid in (prelim.get("prelim") or {}).get("wu") or []:
        if cid in seen:
            continue
        seen.add(cid)
        cases.append({"id": cid, "group": "likely_clean_negative",
                      "expected": "无", "reason": why.get(cid) or "",
                      "source": "_neg_prelim:wu", "needs_human": False})
    for cid in (prelim.get("prelim") or {}).get("dai") or []:
        if cid in seen:
            continue
        seen.add(cid)
        cases.append({"id": cid, "group": "ambiguous",
                      "expected": None, "reason": why.get(cid) or "",
                      "source": "_neg_prelim:dai", "needs_human": True})
    for cid in (prelim.get("prelim") or {}).get("you") or []:
        if cid in seen:
            continue
        seen.add(cid)
        cases.append({"id": cid, "group": "positive_control",
                      "expected": "有·停禁停区", "reason": why.get(cid) or "",
                      "source": "_neg_prelim:you", "needs_human": False})
    skip = {"b5-91", "b5-252"}
    for x in fp.get("cases") or []:
        cid = str(x.get("id") or "").strip()
        if not cid or cid in seen or cid in skip:
            continue
        seen.add(cid)
        cases.append({"id": cid, "group": "likely_clean_negative",
                      "expected": "无", "reason": "既有视觉负例",
                      "source": "_fp_neg_cases", "needs_human": False,
                      "title": x.get("title") or "", "maas_task": x.get("maas_task") or ""})
    counts = {}
    for c in cases:
        counts[c["group"]] = counts.get(c["group"], 0) + 1
    out = {
        "version": "hard-neg-v1-candidates",
        "n": len(cases),
        "counts": counts,
        "note": "likely_clean_negative 可先做误报回归；ambiguous 必须人工定后才能进固定集；positive_control 只做反向检查。",
        "cases": cases,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("wrote", OUT)
    print("n=%d counts=%s" % (len(cases), counts))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
