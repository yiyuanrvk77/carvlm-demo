# -*- coding: utf-8 -*-
"""回填已跑任务详情中的 voiceprint needs_review 与 news_uuid matches。"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import platform_evidence as PE  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default=os.path.join(HERE, "results_sum45_v11_eng15", "results.jsonl"))
    ap.add_argument("--api-key", default=os.environ.get("MAAS_API_KEY", ""))
    args = ap.parse_args(argv)
    if not args.api_key:
        raise SystemExit("缺少 MAAS_API_KEY")
    rows = [json.loads(x) for x in open(args.results, encoding="utf-8") if x.strip()]
    checked = hits = 0
    for row in rows:
        pe = row.get("platform_evidence") or {}
        if (pe.get("task_stages") or {}).get("voiceprint") != "done":
            continue
        tid = pe.get("task_id")
        if not tid:
            continue
        checked += 1
        try:
            b = PE.build_evidence_bundle(tid, args.api_key)
            vp = b.get("voiceprint") or {}
        except Exception as e:
            vp = {"error": str(e)[:200], "items": [], "candidate_count": 0, "match_count": 0, "pending_review_count": 0}
        ep = row.get("event_pack") or {}
        ep["voiceprint"] = vp
        eng = ep.setdefault("engineering", {})
        eng["voiceprint"] = {"task_level_merged": bool(vp.get("task_level")),
                             "query_key": vp.get("query_key"),
                             "match_count": int(vp.get("match_count") or 0),
                             "candidate_count": int(vp.get("candidate_count") or 0),
                             "pending_review_count": int(vp.get("pending_review_count") or 0),
                             "items": vp.get("items") or [],
                             "note": vp.get("note")}
        pe["voiceprint_count"] = int(vp.get("candidate_count") or 0)
        row["platform_evidence"] = pe
        row["event_pack"] = ep
        if vp.get("candidate_count"):
            hits += 1
    with open(args.results, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(json.dumps({"checked": checked, "cases_with_voiceprint_candidates": hits}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
