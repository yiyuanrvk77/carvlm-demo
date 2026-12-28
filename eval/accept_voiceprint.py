# -*- coding: utf-8 -*-
"""确认 voiceprint：任务结果里的 needs_review 与 matches 留痕里的 review_state 分离。"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import platform_evidence as PE  # noqa: E402

TASK_ID = "25b9659a-1459-4dcb-aa2a-056564676fff"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--task", default=TASK_ID)
    ap.add_argument("--api-key", default=os.environ.get("MAAS_API_KEY", ""))
    ap.add_argument("--out", default=os.path.join(ROOT, "v11-voiceprint-acceptance.json"))
    args = ap.parse_args(argv)
    if not args.api_key:
        raise SystemExit("缺少 MAAS_API_KEY")
    detail = PE.get_task(args.task, args.api_key)
    result = detail.get("result") or {}
    news_uuid = detail.get("news_uuid") or result.get("news_uuid") or ""
    vp = result.get("voiceprint") or {}
    if isinstance(vp, str):
        vp = json.loads(vp)
    bgm = vp.get("bgm_match") or {}
    raw = PE.get_voiceprint_matches(news_uuid, args.api_key) if news_uuid else {"items": []}
    matches = []
    for x in raw.get("items") or []:
        matches.append({
            "entry_id": x.get("entry_id"), "entry_name": x.get("entry_name"),
            "kind": x.get("kind"), "score": x.get("score"), "verdict": x.get("verdict"),
            "review_state": x.get("review_state"), "reviewed_at": x.get("reviewed_at"),
            "task_id_field": x.get("task_id"), "news_uuid": x.get("news_uuid"),
        })
    needs_review = bgm.get("needs_review")
    review_state = matches[0].get("review_state") if matches else None
    ok = needs_review is True and review_state in ("pending", "confirmed", "rejected")
    report = {
        "ok": ok,
        "task_id": detail.get("task_id"),
        "news_uuid": news_uuid,
        "voiceprint_lookup": {
            "endpoint": "GET /api/v1/voiceprint/matches?task_id=<news_uuid>",
            "query_key": "news_uuid",
            "note": "接口参数名为 task_id，实际存的是 news_uuid；不能传真 task_id",
        },
        "result_voiceprint": {
            "kind": "bgm",
            "entry_id": bgm.get("id"),
            "entry_name": bgm.get("name"),
            "score": bgm.get("score"),
            "needs_review": needs_review,
            "below_threshold": bgm.get("below_threshold"),
            "meaning": "needs_review=true 表示这是二值确认、必须人工核；不是 review_state",
        },
        "matches": matches,
        "review_state": review_state,
        "field_contract": {
            "needs_review": "任务结果对象字段；命中为 true、低于阈值为 false；不落库、不随复核变化",
            "review_state": "matches 留痕字段；声纹新写入为 pending，后续可 confirmed/rejected",
        },
    }
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())