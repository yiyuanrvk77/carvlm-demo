# -*- coding: utf-8 -*-
"""生成 20 条双标包（开标前一致性检验用）。

分层：违规 12 / 无违规 6 / 看不清 2；同层内固定随机种子，可复现。
每条只保留“标注人要判的字段”，不泄露模型结论（human_summary 也不给）。
"""
from __future__ import annotations

import json, os, random, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEED = 20261223

FIELDS = [
    "what_happened",      # 发生了什么（一句话，含时间/动作/结果）
    "brands_models",      # 涉及哪些品牌型号：主体车 / 他车 / 门店 / 产品 分开写
    "should_act",         # 要不要处置：要 / 不要 / 不确定
    "attribution",        # 归因：规则能解决 / 分析链路缺信息 / 信息本身拿不到 / 信息不足-人工也认不出
]
ATTRIBUTION_CHOICES = ["规则能解决", "分析链路缺信息", "信息本身拿不到", "信息不足-人工也认不出"]


def main():
    gold = json.load(open(os.path.join(ROOT, "_merged37_v2.json"), encoding="utf-8"))
    cache = json.load(open(os.path.join(ROOT, "eval", "maas-detail-cache.json"), encoding="utf-8"))
    pos = [r for r in gold if str(r.get("人工行为类型") or "").startswith("有·")]
    neg = [r for r in gold if (r.get("人工行为类型") or "").strip() == "无"]
    unc = [r for r in gold if (r.get("人工行为类型") or "").strip() in ("看不清", "—")]
    rnd = random.Random(SEED)
    rnd.shuffle(pos); rnd.shuffle(neg); rnd.shuffle(unc)
    picked = pos[:12] + neg[:6] + unc[:2]
    items = []
    for r in picked:
        cid = r["id"]
        c = cache.get(cid) or {}
        items.append({
            "id": cid,
            "task_url": (r.get("任务链接") or ""),
            "maas_task_id": c.get("task_id"),
            "title": r.get("原文") or c.get("title") or "",
            "media_url": c.get("url") or "",
            "frame_count": c.get("frame_count"),
            "stratum": ("违规" if str(r.get("人工行为类型") or "").startswith("有·")
                        else ("无违规" if (r.get("人工行为类型") or "").strip() == "无" else "看不清")),
            "annotator_a": {k: None for k in FIELDS},
            "annotator_b": {k: None for k in FIELDS},
            "arbiter": None,
            "arbiter_note": None,
        })
    out = {
        "schema": "double_label_pack_v1",
        "seed": SEED,
        "n": len(items),
        "fields": FIELDS,
        "attribution_choices": ATTRIBUTION_CHOICES,
        "rules": [
            "先各自独立标，不许看对方答案；",
            "brands_models 必须区分 主体车 / 他车 / 门店 / 产品，不许只写一个品牌；",
            "should_act 三档：要 / 不要 / 不确定；不确定必须写原因；",
            "attribution 必填，它是下一版工作清单的来源；",
            "标完用 kappa_agreement.py 算 kappa，>=0.6 才扩到 112 条。",
        ],
        "items": items,
    }
    p = os.path.join(ROOT, "双标包-20条-开标前一致性-20261223.json")
    json.dump(out, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    import collections
    print("wrote", p, "n =", len(items))
    print(dict(collections.Counter(x["stratum"] for x in items)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
