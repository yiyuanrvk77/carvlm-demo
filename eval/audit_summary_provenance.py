# -*- coding: utf-8 -*-
"""核验 v10 固定集 45 条摘要是否都来自同一轮多源对齐模型生成。"""
from __future__ import annotations

import argparse
import collections
import json
import os
import statistics

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default=os.path.join(HERE, "results_sum45_v3", "results.jsonl"))
    ap.add_argument("--out-json", default=os.path.join(ROOT, "summary-provenance-45.json"))
    args = ap.parse_args(argv)
    rows = [json.loads(line) for line in open(args.run, encoding="utf-8") if line.strip()]
    fx = {x["id"]: x for x in load_json(os.path.join(ROOT, "_fx45v7.json"))}
    out = []
    for row in rows:
        cid = row.get("id")
        summary = row.get("summary") or {}
        target = str((fx.get(cid) or {}).get("summary_full") or "").strip()
        generated = str(summary.get("human_summary") or "").strip()
        out.append({
            "id": cid,
            "source_kind": "model_fresh_multisource_final",
            "source_file": "eval/results_sum45_v3/results.jsonl",
            "source_field": "summary.human_summary",
            "exact_match": bool(target and generated == target),
            "summary_chars": len(target),
            "model": row.get("model"),
            "prompt_template": row.get("prompt_template"),
            "temperature": row.get("temperature"),
            "thinking": row.get("thinking"),
            "frames": summary.get("frames"),
            "frame_source": summary.get("frame_source"),
            "tokens": summary.get("tokens"),
            "generated_at": row.get("generated_at"),
            "validation_errors": summary.get("validation_errors") or [],
            "platform_evidence": row.get("platform_evidence") or {},
        })
    with open(args.out_json, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    ok = [x for x in out if x["exact_match"] and not x["validation_errors"]]
    result = {
        "n": len(out),
        "exact_and_valid": len(ok),
        "source_counts": dict(collections.Counter(x["source_kind"] for x in out)),
        "tokens_sum": sum(x.get("tokens") or 0 for x in out),
        "tokens_p50": statistics.median([x["tokens"] for x in out if x.get("tokens")]),
        "frames": dict(collections.Counter(x.get("frames") for x in out)),
        "out_json": args.out_json,
    }
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0 if len(ok) == len(out) == 45 else 2


if __name__ == "__main__":
    raise SystemExit(main())
