# -*- coding: utf-8 -*-
"""A2 争议窗口触发：从 A1 候选表冻结“jetour 同类争议案”池。

规则（与 A2 设计稿 §3.1 一致）：
  T1 同一候选组出现 >=2 个不同主体候选；
  T2 存在弱归属（整句多主体、信号分句无主体）；
  T3 案例存在明确车位号候选；
  T4 同案出现 >=2 个不同有效号牌值（含 OCR 变体值）。

这是模型前触发，不读模型输出。输出默认脱敏号牌中间位，供 A2 选案与配对帧准备。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_IN = os.path.join(HERE, "subject_binding_45_20261230.json")
DEFAULT_OUT = os.path.join(HERE, "a2_windows_20261230.json")


def mask_plate(s):
    s = str(s or "")
    if "·" in s:
        head, rest = s.split("·", 1)
    elif len(s) > 2:
        head, rest = s[:2], s[2:]
    else:
        return s
    if len(rest) <= 2:
        return head + "·" + "*" * len(rest)
    return head + "·" + rest[0] + "*" * (len(rest) - 2) + rest[-1]


def case_candidates(data, cid):
    return [x for x in (data.get("candidates") or []) if x.get("case_id") == cid]


def detect_triggers(candidates):
    reasons = []
    groups = list(candidates or [])
    if any(len(g.get("subject_candidates") or []) >= 2 for g in groups):
        reasons.append("T1_主体多候选")
    if any(str(g.get("verdict") or "").startswith("弱归属") for g in groups):
        reasons.append("T2_弱归属")
    if any(g.get("signal_type") == "slot" for g in groups):
        reasons.append("T3_车位号")
    plates = [g for g in groups if g.get("signal_type") == "plate"]
    if len({str(g.get("value") or "") for g in plates}) >= 2:
        reasons.append("T4_同案多号牌值")
    return reasons


def build_windows(data):
    per_case = data.get("per_case") or {}
    pool = []
    for cid, row in per_case.items():
        cands = case_candidates(data, cid)
        reasons = detect_triggers(cands)
        if not reasons:
            continue
        groups = []
        for g in cands:
            groups.append({
                "signal_type": g.get("signal_type"),
                "display": mask_plate(g.get("display")) if g.get("signal_type") == "plate" else g.get("display"),
                "frames": g.get("frames") or [],
                "sources": g.get("sources") or {},
                "subject_candidates": g.get("subject_candidates") or [],
                "verdict": g.get("verdict"),
            })
        pool.append({
            "id": cid,
            "reasons": reasons,
            "parking_subject_claims": row.get("parking_subject_claims"),
            "parking_direct_bound": row.get("parking_direct_bound"),
            "groups": groups,
        })
    return pool


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=DEFAULT_IN)
    ap.add_argument("--out", default=DEFAULT_OUT)
    args = ap.parse_args(argv)
    if not os.path.exists(args.input):
        print("缺 A1 明细：" + args.input, file=sys.stderr)
        return 2
    data = json.load(open(args.input, encoding="utf-8"))
    pool = build_windows(data)
    out = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "rule": "A2 §3.1 T1–T4；模型前可见证据，不看模型输出",
        "source": os.path.relpath(args.input, ROOT),
        "pool_size": len(pool),
        "pool": pool,
        "jetour_canary": {"id": "jetour-01", "note": "不进统计分母；仅验证成对 crop 输入与弃权行为"},
    }
    json.dump(out, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("pool=%d: %s" % (len(pool), ", ".join(x["id"] for x in pool)))
    print("out=" + args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
