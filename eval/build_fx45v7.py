# -*- coding: utf-8 -*-
"""合并 results_sum45_v3 的最终多源摘要到 _fx45v7.json。"""
from __future__ import annotations

import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    fx = json.load(open(os.path.join(ROOT, "_fx45v6.json"), encoding="utf-8"))
    rows = {
        r["id"]: r
        for r in [
            json.loads(line)
            for line in open(os.path.join(ROOT, "eval", "results_sum45_v3", "results.jsonl"), encoding="utf-8")
            if line.strip()
        ]
    }
    out = []
    for item in fx:
        row = rows[item["id"]]
        summary = row.get("summary") or {}
        slots = summary.get("slots") or {}
        what = slots.get("what_happened") or {}
        merged = dict(item)
        merged["summary_legacy_full"] = item.get("summary_full") or ""
        merged["summary_full"] = str(summary.get("human_summary") or "")
        merged["summary"] = str(what.get("value") if isinstance(what, dict) else what or "")
        merged["summary_slots"] = slots
        merged["summary_machine_facts"] = summary.get("machine_facts") or []
        merged["summary_validation_errors"] = summary.get("validation_errors") or []
        merged["summary_provenance"] = {
            "kind": "model_fresh_multisource_final",
            "run_dir": "eval/results_sum45_v3",
            "model": row.get("model"),
            "prompt_template": row.get("prompt_template"),
            "temperature": row.get("temperature"),
            "thinking": row.get("thinking"),
            "generated_at": row.get("generated_at"),
            "frames": summary.get("frames"),
            "frame_source": summary.get("frame_source"),
            "tokens": summary.get("tokens"),
            "finish_reason": summary.get("finish_reason"),
            "platform_evidence": row.get("platform_evidence") or {},
        }
        out.append(merged)
    json.dump(out, open(os.path.join(ROOT, "_fx45v7.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps({"n": len(out), "validation_bad": sum(1 for x in out if x["summary_validation_errors"]),
                      "all_multisource": all(x["summary_provenance"]["kind"] == "model_fresh_multisource_final" for x in out)},
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
