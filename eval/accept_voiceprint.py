# -*- coding: utf-8 -*-
"""确认 voiceprint 匹配结果与 needs_review 归一。"""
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
    ap.add_argument("--api-key", default=os.environ.get("MAAS_API_KEY", ""))
    ap.add_argument("--out", default=os.path.join(ROOT, "v11-voiceprint-acceptance.json"))
    args = ap.parse_args(argv)
    if not args.api_key:
        raise SystemExit("缺少 MAAS_API_KEY")
    raw = PE.api_get("/api/v1/voiceprint/matches", args.api_key)
    items = raw.get("items") or []
    norm = []
    for x in items:
        state = str(x.get("review_state") or "")
        norm.append({"task_id": x.get("task_id"), "news_uuid": x.get("news_uuid"),
                     "entry_id": x.get("entry_id"), "entry_name": x.get("entry_name"),
                     "kind": x.get("kind"), "score": x.get("score"), "verdict": x.get("verdict"),
                     "review_state": state or None,
                     "needs_review": bool(x.get("needs_review") or state == "pending")})
    ok = any(x.get("verdict") == "match" and x.get("needs_review") for x in norm)
    report = {"ok": ok, "endpoint": "GET /api/v1/voiceprint/matches", "total": raw.get("total"), "items": norm[:20],
              "note": "声纹只做指定人物/BGM二值确认，不是ASR；pending review由review_state派生needs_review"}
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print(json.dumps({"ok": ok, "total": raw.get("total"), "first": norm[:3]}, ensure_ascii=False, indent=1))
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
