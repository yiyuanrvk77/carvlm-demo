# -*- coding: utf-8 -*-
"""33 条可算样本上 even vs adaptive 的三跑对比（presence 与类型两层口径 + 回退拆分）。"""
from __future__ import annotations

import io, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(tag):
    p = os.path.join(ROOT, "eval", "results_v3_33_vote_%s" % tag, "results.jsonl")
    out = {}
    for line in io.open(p, encoding="utf-8"):
        if line.strip():
            r = json.loads(line)
            out[r["id"]] = r
    return out


def main():
    gold = {r["id"]: r for r in json.load(io.open(os.path.join(ROOT, "_merged37_v2.json"), encoding="utf-8"))}
    E, A = load("even"), load("adaptive")
    ids = sorted(set(E) & set(A))
    common = [i for i in ids if E[i].get("status") == "ok" and A[i].get("status") == "ok"]

    def layer(name, rows):
        pres_tp = pres_fp = type_tp = type_fp = 0
        pos = neg = 0
        for i in rows:
            g = (gold.get(i) or {}).get("人工行为类型") or ""
            g = g.strip()
            types = [str(x) for x in (name[i].get("violation_types") or [])]
            has = bool(types)
            if g.startswith("有·"):
                pos += 1
                want = g.split("·", 1)[1]
                if has: pres_tp += 1
                if want in types: type_tp += 1
            elif g == "无":
                neg += 1
                if has: pres_fp += 1
                if types: type_fp += 1
        return {"pos": pos, "neg": neg, "presence_tp": pres_tp, "presence_fp": pres_fp,
                "presence_recall": round(100.0 * pres_tp / pos, 1) if pos else None,
                "type_tp": type_tp, "type_fp": type_fp,
                "type_recall": round(100.0 * type_tp / pos, 1) if pos else None}

    rep = {
        "all33": {"even": layer("even", E), "adaptive": layer("adaptive", A)},
        "intersection": {"n": len(common),
                         "even": layer("even", {i: E[i] for i in common}),
                         "adaptive": layer("adaptive", {i: A[i] for i in common})},
    }
    # 回退拆分：只看 adaptive 且三跑有类型命中的
    fb_hit, nofb_hit, fb_fp, nofb_fp = [], [], [], []
    for i in ids:
        g = ((gold.get(i) or {}).get("人工行为类型") or "").strip()
        types = [str(x) for x in (A[i].get("violation_types") or [])]
        fb = A[i].get("frame_fallback_used")
        if g.startswith("有·") and g.split("·", 1)[1] in types:
            (fb_hit if fb else nofb_hit).append(i)
        if g == "无" and types:
            (fb_fp if fb else nofb_fp).append(i)
    rep["fallback_split"] = {"hit_with_fallback": fb_hit, "hit_without_fallback": nofb_hit,
                             "fp_with_fallback": fb_fp, "fp_without_fallback": nofb_fp,
                             "fallback_cases": [i for i in ids if A[i].get("frame_fallback_used")]}
    print(json.dumps(rep, ensure_ascii=False, indent=1))
    json.dump(rep, io.open(os.path.join(ROOT, "_ab33_report.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
