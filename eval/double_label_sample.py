# -*- coding: utf-8 -*-
"""Create a deterministic double-label sample from the current 37-case audit."""
import csv, json, os, random, collections
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rows = json.load(open(os.path.join(ROOT, "_merged37_v2.json"), encoding="utf-8"))
v3ids = {json.loads(l)["id"] for l in open(os.path.join(ROOT, "_exp_v3_all.jsonl"), encoding="utf-8") if l.strip()}
rows = [r for r in rows if r["id"] in v3ids]

def kind(r):
    has_gold = str(r.get("人工行为类型") or "").startswith("有·")
    has_pred = str(r.get("对外判定（v3三跑）") or "").startswith("有·")
    if r.get("对外判定（v3三跑）") == "未计入P/R": return "EXCLUDED"
    return "TP" if has_gold and has_pred else "FN" if has_gold else "FP" if has_pred else "TN"

rng = random.Random(20261222)
groups = collections.defaultdict(list)
for r in rows: groups[kind(r)].append(r)
target = {"TP": 2, "FN": 12, "TN": 6}
picked = []
for k, n in target.items():
    arr = list(groups.get(k, []))
    rng.shuffle(arr)
    picked.extend(arr[:min(n, len(arr))])
picked.sort(key=lambda r: r["id"])

out = {"seed": 20261222, "purpose": "stratified random double-label agreement pilot within 26 scored cases; 20 cases", "method": "stratified_random", "n": 20, "cases": []}
for r in picked:
    out["cases"].append({
        "id": r["id"], "kind": kind(r), "title": r.get("原文", ""),
        "human_act": r.get("人工行为类型", ""), "human_brand": r.get("人工品牌", ""),
        "brand_status": r.get("人工品牌状态", ""), "system_v3": r.get("对外判定（v3三跑）", ""),
        "maas": r.get("任务链接", ""), "annotator_a": "", "annotator_b": "", "blind": True
    })
json.dump(out, open(os.path.join(ROOT, "双标抽样-20条-首批评测-20261222.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
with open(os.path.join(ROOT, "双标抽样-20条-首批评测-20261222.csv"), "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(out["cases"][0].keys()))
    w.writeheader(); w.writerows(out["cases"])
print(json.dumps({"n": len(picked), "by_kind": dict(collections.Counter(x["kind"] for x in out["cases"]))}, ensure_ascii=False, indent=1))
