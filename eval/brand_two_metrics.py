# -*- coding: utf-8 -*-
"""Separate summary-side brand identification from decision-side brand evidence."""
import json, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
v3 = {r["id"]: r for r in (json.loads(l) for l in open(os.path.join(ROOT, "_exp_v3_all.jsonl"), encoding="utf-8") if l.strip())}
merged = {r["id"]: r for r in json.load(open(os.path.join(ROOT, "_merged37_v2.json"), encoding="utf-8"))}
TARGET = os.environ.get("CARVLM_TARGET_BRAND", "理想").strip() or "理想"

def ev(x):
    s = str(x or "").strip().lower()
    return bool(s) and s not in ("unknown", "none", "n/a", "null", "无")

confirmed = [cid for cid, r in merged.items() if cid in v3 and str(r.get("人工行为类型") or "").startswith("有") and r.get("人工品牌状态") == "confirmed_target"]
summary_mention = []
summary_visual = []
label_any = []
label_2of3 = []
evidence_any = []
evidence_2of3 = []
for cid in confirmed:
    r = v3[cid]
    slot = ((r.get("summary") or {}).get("slots") or {}).get("brands_models") or {}
    if TARGET in str(slot.get("value") or ""): summary_mention.append(cid)
    if TARGET in str(slot.get("value") or "") and "visual" in (slot.get("sources") or []): summary_visual.append(cid)
    ans = r.get("run_answers_all") or []
    labels = [str((a.get("subject") or {}).get("brand") or "") == TARGET for a in ans]
    evs = [str((a.get("subject") or {}).get("brand") or "") == TARGET and ev((a.get("subject") or {}).get("brand_evidence")) for a in ans]
    if any(labels): label_any.append(cid)
    if sum(labels) >= 2: label_2of3.append(cid)
    if any(evs): evidence_any.append(cid)
    if sum(evs) >= 2: evidence_2of3.append(cid)
out = {
    "target_brand": TARGET,
    "denominator": "人工确认目标品牌且人工判有违规的 26 条内样本",
    "n": len(confirmed),
    "summary_brand_mention": {"n": len(summary_mention), "rate": round(len(summary_mention)/len(confirmed), 4) if confirmed else 0, "ids": summary_mention},
    "summary_brand_visual_source": {"n": len(summary_visual), "rate": round(len(summary_visual)/len(confirmed), 4) if confirmed else 0, "ids": summary_visual},
    "run_brand_label_any": {"n": len(label_any), "rate": round(len(label_any)/len(confirmed), 4) if confirmed else 0, "ids": label_any},
    "run_brand_label_2of3": {"n": len(label_2of3), "rate": round(len(label_2of3)/len(confirmed), 4) if confirmed else 0, "ids": label_2of3},
    "run_brand_evidence_any": {"n": len(evidence_any), "rate": round(len(evidence_any)/len(confirmed), 4) if confirmed else 0, "ids": evidence_any},
    "run_brand_evidence_2of3": {"n": len(evidence_2of3), "rate": round(len(evidence_2of3)/len(confirmed), 4) if confirmed else 0, "ids": evidence_2of3},
    "loose_tp_ids": ["b5-6", "b5-93", "b5-218", "b5-265"],
    "strict_evidence_tp_ids": ["b5-93", "b5-218"],
    "note": "摘要认出率可含标题/元数据；判定可举证率只看同跑 brand_evidence 非 unknown。两者不得合并为一个品牌分。"
}
json.dump(out, open(os.path.join(ROOT, "品牌双指标-20261222.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
lines = [
    "# 品牌双指标 · 2026-12-22", "",
    f"> 目标品牌：{TARGET}；分母：{len(confirmed)} 条人工确认目标品牌且人工判有违规的样本。", "",
    "| 指标 | 数值 | 说明 |", "|---|---:|---|",
    f"| 摘要品牌提及 | {len(summary_mention)}/{len(confirmed)} = {100*len(summary_mention)/len(confirmed):.1f}% | brands_models 槽包含目标品牌 |",
    f"| 摘要品牌含 visual 来源 | {len(summary_visual)}/{len(confirmed)} = {100*len(summary_visual)/len(confirmed):.1f}% | 不等于判定可举证 |",
    f"| 至少一跑 brand 标签=目标 | {len(label_any)}/{len(confirmed)} = {100*len(label_any)/len(confirmed):.1f}% | 只看标签 |",
    f"| ≥2/3 跑 brand 标签=目标 | {len(label_2of3)}/{len(confirmed)} = {100*len(label_2of3)/len(confirmed):.1f}% | 只看标签 |",
    f"| 至少一跑 brand+evidence | {len(evidence_any)}/{len(confirmed)} = {100*len(evidence_any)/len(confirmed):.1f}% | 判定侧最小可举证口径 |",
    f"| ≥2/3 跑 brand+evidence | {len(evidence_2of3)}/{len(confirmed)} = {100*len(evidence_2of3)/len(confirmed):.1f}% | 接近三跑自动处置门 |", "",
    "宽松品牌标签口径 TP：b5-6、b5-93、b5-218、b5-265（R 21.1%）。  ",
    "严格可举证口径 TP：b5-93、b5-218（R 10.5%）。  ", "",
    f"结论：R 从 21.1% 到 10.5% 是判定门收紧的结果；不能写成品牌识别能力下降。摘要侧品牌提及仍为 {len(summary_mention)}/{len(confirmed)}，要单独报。",
]

open(os.path.join(ROOT, "品牌双指标-20261222.md"), "w", encoding="utf-8").write("\n".join(lines)+"\n")
print(json.dumps(out, ensure_ascii=False, indent=1))
