# -*- coding: utf-8 -*-
"""给已有 v11 smoke 结果回填 maas-catalog 安全实体线索（不调用摘要模型）。"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import catalog_evidence as CATALOG  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default=os.path.join(HERE, "results_sum45_v11_eng15", "results.jsonl"))
    ap.add_argument("--api-key", default=os.environ.get("MAAS_API_KEY", ""))
    ap.add_argument("--max-queries", type=int, default=3)
    args = ap.parse_args(argv)
    if not args.api_key:
        raise SystemExit("缺少 MAAS_API_KEY")
    rows = [json.loads(x) for x in open(args.results, encoding="utf-8") if x.strip()]
    for row in rows:
        pe = row.get("platform_evidence") or {}
        ep = row.get("event_pack") or {}
        bundle = {"metadata": ep.get("metadata") or {}, "brand_mentions": pe.get("brand_mentions") or []}
        try:
            cat = CATALOG.enrich_bundle(bundle, args.api_key, max_queries=args.max_queries)
        except Exception as e:
            cat = {"enabled": True, "error": str(e)[:200], "queries": [], "alias_matches": [], "entity_matches": [], "stats": {"error_n": 1}}
        ep["catalog"] = cat
        ep.setdefault("engineering", {})["catalog"] = cat
        row["event_pack"] = ep
    with open(args.results, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    stats = {
        "n": len(rows),
        "alias_total": sum(len((r.get("event_pack") or {}).get("catalog", {}).get("alias_matches") or []) for r in rows),
        "entity_total": sum(len((r.get("event_pack") or {}).get("catalog", {}).get("entity_matches") or []) for r in rows),
        "cases_with_hits": sum(1 for r in rows if ((r.get("event_pack") or {}).get("catalog", {}).get("alias_matches") or (r.get("event_pack") or {}).get("catalog", {}).get("entity_matches"))),
    }
    print(json.dumps(stats, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
