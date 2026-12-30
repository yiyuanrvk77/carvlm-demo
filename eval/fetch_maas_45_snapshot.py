# -*- coding: utf-8 -*-
"""只读拉取固定集 45 的 MaaS 任务详情+stages，落成 A1 主体绑定探针可消费的快照。

密钥只从环境变量 MAAS_API_KEY 读取，不写入任何产物。
本脚本只调 GET：/api/v1/tasks/{id}、/api/v1/tasks/{id}/stages（及 voiceprint matches，若任务开启）。
不调用模型、不提交任务、不扣费。

用法：
  $env:MAAS_API_KEY = "ak_..."
  python eval/fetch_maas_45_snapshot.py
"""
from __future__ import annotations

import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import platform_evidence as PE  # noqa: E402
import video_evidence as VE  # noqa: E402

FIXED = os.path.join(HERE, "fixed_cases_45.json")
OUT = os.path.join(HERE, "maas_snapshot_45_20261230.json")


def one(case, ak):
    t0 = time.time()
    bundle = PE.build_evidence_bundle(case["maas_task"], ak)
    pack = VE.build_event_pack(bundle, [], use_yolo=False)
    timeline = []
    for f in pack.get("timeline") or []:
        timeline.append({k: f.get(k) for k in ("text", "source", "frame", "time_s", "confidence", "evidence", "end_s", "frame_range") if f.get(k) is not None})
    src = {}
    for f in timeline:
        src[f.get("source") or "?"] = src.get(f.get("source") or "?", 0) + 1
    stage_rows = []
    carocr_raw = []
    for s in bundle.get("stages") or []:
        items = s.get("items") or []
        stage_rows.append({"stage": s.get("stage"), "status": s.get("status"), "attempt": s.get("attempt"), "items_n": len(items)})
        if s.get("stage") == "carocr":
            for it in items:
                if isinstance(it, dict):
                    carocr_raw.append({"frame_index": it.get("frame_index"), "timestamp_ms": it.get("timestamp_ms"), "carocr_text": str(it.get("carocr_text") or "")[:2000]})
    return case["id"], {
        "id": case["id"],
        "title": case.get("title") or "",
        "source": case.get("source") or "",
        "task_id": bundle.get("task_id") or "",
        "status": bundle.get("status") or "",
        "task_stages": bundle.get("task_stages") or {},
        "stage_names": [s.get("stage") for s in (bundle.get("stages") or [])],
        "stages": stage_rows,
        "stage_error": bundle.get("stage_error") or "",
        "carocr_items_raw": carocr_raw,
        "channels": bundle.get("channels") or {},
        "counts": {
            "visual": len(bundle.get("visual") or []),
            "carocr": len(bundle.get("ocr") or []),
            "frame_ocr_carvlm": len(bundle.get("frame_ocr") or []),
            "asr": len(bundle.get("asr") or []),
            "scenes": len(bundle.get("scenes") or []),
            "events": len(bundle.get("event_timeline") or []),
            "platform_facts": len(bundle.get("platform_facts") or []),
            "violations": len(bundle.get("violations") or []),
            "timeline": len(timeline),
            "timeline_by_source": src,
        },
        "duration_sec": bundle.get("duration_sec"),
        "returned_frame_count": bundle.get("returned_frame_count"),
        "returned_frame_indices": bundle.get("returned_frame_indices") or [],
        "frame_count_reported": bundle.get("frame_count_reported"),
        "timeline": timeline,
        "fetch_seconds": round(time.time() - t0, 2),
    }


def main():
    ak = os.environ.get("MAAS_API_KEY", "").strip()
    if not ak:
        print("缺 MAAS_API_KEY")
        return 2
    cases = json.load(open(FIXED, encoding="utf-8"))["cases"]
    rows = {}
    errors = {}
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = {ex.submit(one, c, ak): c["id"] for c in cases}
        for fut in as_completed(futs):
            cid = futs[fut]
            try:
                _, row = fut.result()
                rows[cid] = row
            except Exception as e:
                errors[cid] = str(e)[:200]
    ordered = {c["id"]: rows[c["id"]] for c in cases if c["id"] in rows}
    out = {
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "scope": "fixed45",
        "source": "MaaS 只读 GET /tasks/{id} + /tasks/{id}/stages；不调用模型",
        "n": len(ordered),
        "errors": errors,
        "cases": ordered,
    }
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    car = [cid for cid, r in ordered.items() if (r["counts"].get("carocr") or 0) > 0]
    print("写出 %s：%d/%d 条，失败 %d；有 carocr 文本 %d 条（%d 项）" % (
        os.path.basename(OUT), len(ordered), len(cases), len(errors), len(car),
        sum((ordered[c]["counts"].get("carocr") or 0) for c in car)))
    if errors:
        print("失败：", json.dumps(errors, ensure_ascii=False)[:500])
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
