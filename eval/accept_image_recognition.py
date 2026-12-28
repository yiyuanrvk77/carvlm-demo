# -*- coding: utf-8 -*-
"""验收任务级 image_recognition 读接口、视频帧命中与 v11 event pack 合并。"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import platform_evidence as PE  # noqa: E402
import video_evidence as VE  # noqa: E402


TASK_ID = "b840b613-487c-413a-aa3b-72094647a632"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--task", default=TASK_ID)
    ap.add_argument("--api-key", default=os.environ.get("MAAS_API_KEY", ""))
    ap.add_argument("--out", default=os.path.join(ROOT, "v11-imagerec-acceptance.json"))
    args = ap.parse_args(argv)
    if not args.api_key:
        raise SystemExit("缺少 MAAS_API_KEY")
    bundle = PE.build_evidence_bundle(args.task, args.api_key)
    outdir = os.path.join(HERE, "results_imagerec_acceptance", "frames")
    got, frame_source, live = PE.download_task_frames(args.task, args.api_key, outdir, n=12)
    if live:
        bundle = live
    times = {x.get("frame_index"): x.get("timestamp_ms") for x in (bundle.get("visual") or [])}
    records = [(idx, float(times.get(idx) or 0) / 1000.0, path) for idx, path in got]
    pack = VE.build_event_pack(bundle, records, use_yolo=False)
    ir = bundle.get("image_recognition") or {}
    hits = [x for x in (pack.get("timeline") or []) if x.get("source") == "image_recognition_match"]
    ok = bool(ir.get("frame_hit_count", 0) >= 4 and ir.get("match_count", 0) >= 1 and hits)
    report = {
        "ok": ok,
        "task_id": bundle.get("task_id"),
        "task_level_endpoint": "/api/v1/tasks/%s/image-recognition" % bundle.get("task_id"),
        "strategy_id": bundle.get("strategy_id"),
        "frame_source": frame_source,
        "returned_frame_indices": bundle.get("returned_frame_indices") or [],
        "frame_index_semantics": bundle.get("frame_index_semantics"),
        "image_recognition": {
            "image_recognition_enabled": ir.get("image_recognition_enabled"),
            "task_level": ir.get("task_level"),
            "frame_hit_count": ir.get("frame_hit_count"),
            "match_count": ir.get("match_count"),
            "results_count": len(ir.get("items") or []),
            "matches": ir.get("matches") or [],
            "result_descriptions": [x.get("description") for x in (ir.get("items") or [])],
        },
        "event_pack": {
            "stats": pack.get("stats"),
            "image_recognition": pack.get("engineering", {}).get("image_recognition"),
            "image_match_facts": hits[:10],
            "engineering_facts": pack.get("engineering_facts") or [],
        },
    }
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in report.items() if k != "event_pack"}, ensure_ascii=False, indent=1))
    print(json.dumps({"pack_stats": pack.get("stats"), "image_match_facts": hits[:5]}, ensure_ascii=False, indent=1))
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())