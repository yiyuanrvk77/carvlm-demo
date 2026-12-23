# -*- coding: utf-8 -*-
"""Audit available carvlm candidates for multi-scenario annotation."""
import csv, json, os, re, collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
cases = json.load(open(os.path.join(ROOT, "eval", "cases-all.json"), encoding="utf-8")).get("cases", [])
merged = {r["id"]: r for r in json.load(open(os.path.join(ROOT, "_merged37_v2.json"), encoding="utf-8"))}
merged_by_title = {str(r.get("原文") or "").strip(): r for r in merged.values() if str(r.get("原文") or "").strip()}

RULES = [
    ("交通/停车", ["停车", "违停", "车位", "车库", "通道", "压线", "占位", "堵", "逆行", "闯红灯", "加塞", "变道", "事故", "导流线"]),
    ("提车/交付", ["提车", "交付", "新车", "首提", "提车日记", "提车记录"]),
    ("车评/试驾", ["车评", "试驾", "评测", "体验", "对比", "配置", "空间", "智驾", "座舱"]),
    ("充电/补能", ["充电", "充电桩", "补能", "续航", "换电", "充电站"]),
    ("售后/维保", ["售后", "维修", "保养", "故障", "质保", "维修单", "4S"]),
    ("4S/门店/销售", ["4S", "门店", "销售", "优惠", "价格", "探店", "展厅"]),
    ("车品/改装", ["改装", "车品", "配件", "脚垫", "贴膜", "升级", "车衣"]),
    ("汽车新闻/维权", ["维权", "投诉", "召回", "曝光", "新闻", "官方回应", "事故"]),
    ("玩梗/汽车文化", ["理想进行曲", "玩梗", "梗", "车主", "自驾", "露营", "车友"]),
]

def tags(c):
    text = " ".join([str(c.get("title") or ""), str(c.get("review_note") or ""), str(c.get("ocr") or "")])
    return [name for name, kws in RULES if any(k in text for k in kws)]

def task_id(c):
    m = re.search(r"/tasks/([0-9a-f-]+)", str(c.get("maas_task") or ""))
    return m.group(1) if m else ""

rows = []
for c in cases:
    cid = str(c.get("id") or "")
    m = merged.get(cid) or merged_by_title.get(str(c.get("title") or "").strip()) or {}
    tags_main = tags(c) or ["未分类"]
    rows.append({
        "id": cid, "matched_37_id": m.get("id", ""), "platform": c.get("platform", ""), "title": c.get("title", ""),
        "url": c.get("url", ""), "task_id": task_id(c), "status": c.get("status", ""),
        "frames_reported": c.get("frames_reported", ""), "has_ocr": bool(c.get("ocr")),
        "scenario": "/".join(tags_main), "is_labeled": bool(m),
        "human_summary": bool(m.get("human_summary")), "human_act": m.get("人工行为类型", ""),
        "human_brand": m.get("人工品牌", ""), "cite": m.get("可引用性", ""),
        "maas": c.get("maas_task", ""), "fail_reason": c.get("fail_reason", "")
    })

out = os.path.join(ROOT, "标注候选审计-20261222.csv")
with open(out, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader(); w.writerows(rows)

by_scene = collections.Counter()
for r in rows:
    for s in r["scenario"].split("/"): by_scene[s] += 1
by_platform = collections.Counter(r["platform"] for r in rows)
stats = {
    "total": len(rows), "title_matched_37": sum(r["is_labeled"] for r in rows),
    "unlabeled": sum(not r["is_labeled"] for r in rows),
    "ocr": sum(r["has_ocr"] for r in rows), "with_task": sum(bool(r["task_id"]) for r in rows),
    "scenario": dict(by_scene), "platform": dict(by_platform),
}
open(os.path.join(ROOT, "标注候选审计-20261222.json"), "w", encoding="utf-8").write(json.dumps(stats, ensure_ascii=False, indent=1))
print(json.dumps(stats, ensure_ascii=False, indent=1))
print("written", out)
