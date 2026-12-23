# -*- coding: utf-8 -*-
"""用型号字确定性映射，评估“平台视觉事实层”能定出多少品牌（不看标题）。

区别：
  facts_visual : 平台 analysis.facts（视觉描述）→ 可作品牌证据
  title_meta   : 标题/正文 → 只能作 metadata，不算证据
"""
from __future__ import annotations

import collections, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from modelname_map import match_all, brands_of  # noqa: E402


def main():
    cache = json.load(open(os.path.join(ROOT, "eval", "maas-detail-cache.json"), encoding="utf-8"))
    down = set((json.load(open(os.path.join(ROOT, "下架清单-20261221.json"), encoding="utf-8")) or {}).get("ids") or [])
    gold = {r["id"]: r for r in json.load(open(os.path.join(ROOT, "_merged37_v2.json"), encoding="utf-8"))}
    stat = collections.Counter()
    rows = []
    for cid, v in sorted(cache.items()):
        if cid in down:
            stat["down"] += 1
            continue
        facts = v.get("facts") or []
        visual_text = " ".join(str(x) for x in facts)
        title_text = (v.get("title") or "") + " " + (v.get("body") or "")
        vb = brands_of(visual_text)
        tb = brands_of(title_text)
        stat["total"] += 1
        if vb: stat["visual_brand_yes"] += 1
        else: stat["visual_brand_no"] += 1
        if tb: stat["title_brand_yes"] += 1
        if vb and not tb: stat["visual_only"] += 1
        if tb and not vb: stat["title_only"] += 1
        if len(vb) > 1: stat["visual_multi"] += 1
        g = gold.get(cid)
        if g:
            raw_brand = (g.get("人工品牌") or "").strip()
            human_brand = raw_brand.split("/")[0].strip()
            human_status = (g.get("人工品牌状态") or "").strip()
            stat["gold_rows"] += 1
            if human_status == "unidentifiable":
                stat["gold_unidentifiable"] += 1
            if human_brand and human_brand not in ("—", "unknown", "", "看不清"):
                stat["gold_brand_known"] += 1
                if human_brand in vb: stat["gold_brand_hit_visual"] += 1
                else: stat["gold_brand_miss_visual"] += 1
                if human_brand in tb: stat["gold_brand_hit_title"] += 1
                if len(vb) > 1: stat["gold_multibrand_visual"] += 1
            rows.append({"id": cid, "visual_brands": vb, "title_brands": tb,
                     "n_facts": len(facts), "human_brand": raw_brand, "human_status": human_status,
                     "hit_visual": bool(human_brand and human_brand in vb)})
    out = {"stat": dict(stat), "rows": rows}
    json.dump(out, open(os.path.join(ROOT, "_brand_from_modelname_audit.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(json.dumps(dict(stat), ensure_ascii=False, indent=1))
    n = max(1, stat["total"])
    print("视觉事实能定品牌 %d/%d = %.1f%%" % (stat["visual_brand_yes"], n, 100 * stat["visual_brand_yes"] / n))
    print("仅标题提到、视觉没有 %d 条（这些不能当证据）" % stat["title_only"])
    print("仅视觉命中、标题没有 %d 条" % stat["visual_only"])
    print("视觉多品牌 %d 条" % stat["visual_multi"])
    gk = max(1, stat["gold_brand_known"])
    print("37 条中人工品牌已知 %d 条，视觉型号字命中 %d = %.1f%%" % (
        stat["gold_brand_known"], stat["gold_brand_hit_visual"], 100 * stat["gold_brand_hit_visual"] / gk))
    return 0


if __name__ == "__main__":
    sys.exit(main())
