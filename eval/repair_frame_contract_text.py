# -*- coding: utf-8 -*-
"""把旧的「分析过的任务从 1 起」帧号声明改成按本任务实际返回帧范围，避免与摘要帧号自相矛盾。

只改已存结果里的文本，不改事实：帧号仍以平台返回的 frames[].frame_index 为准。
用法：python eval/repair_frame_contract_text.py [--apply]
"""
from __future__ import annotations

import argparse
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
OLD_CLAUSE = re.compile(r"（分析过的任务实测从 1 起，只采集未分析的任务实测从 0 起）")


def frame_range(eng):
    frames = sorted((eng.get("frame_contract") or {}).get("valid_returned_frames") or [])
    return (frames[0], frames[-1], len(frames)) if frames else None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default=os.path.join(HERE, "results_sum45_v11_frame_refs", "results.jsonl"))
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args(argv)
    rows = [json.loads(line) for line in open(args.results, encoding="utf-8") if line.strip()]
    changed = {}
    for row in rows:
        eng = ((row.get("event_pack") or {}).get("engineering") or {})
        rng = frame_range(eng)
        if not rng:
            continue
        lo, hi, n = rng
        clause = "（本任务返回帧 %d–%d，共 %d 帧）" % (lo, hi, n)
        hits = 0
        # engineering_facts 既可能在 event_pack 顶层，也可能在 engineering 里，两处都扫。
        for facts in (row.get("event_pack") or {}).get("engineering_facts"), eng.get("engineering_facts"):
            if not isinstance(facts, list):
                continue
            for i, fact in enumerate(facts):
                new = OLD_CLAUSE.sub(clause, str(fact))
                if new != fact:
                    facts[i] = new
                    hits += 1
        contract = eng.get("frame_contract") or {}
        want = "use returned frames[].frame_index; do not assume a start index; this task returns %d-%d" % (lo, hi)
        if contract and contract.get("index_semantics") != want:
            contract["index_semantics"] = want
            hits += 1
        if hits:
            changed[row.get("id")] = {"frames": [lo, hi, n], "hits": hits}
    print(json.dumps({"rows": len(rows), "changed": changed}, ensure_ascii=False, indent=1))
    if args.apply:
        with open(args.results, "w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print("applied")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())