# -*- coding: utf-8 -*-
"""A4 三档 claim dry-run：复用 15 smoke event pack 与 claim_ledger，不调用模型。

输出 10 条代表性 claim 的判档结果；只验证函数与导出列，不改变二值判定，不接自动处置。
"""
from __future__ import annotations

import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import claim_ledger as CL  # noqa: E402
import claim_tier as CT  # noqa: E402
import subject_binding_probe as SB  # noqa: E402

SRC = os.path.join(HERE, "results_sum45_v11_frame_refs", "results.jsonl")
OUT = os.path.join(HERE, "a4_tier_dryrun_20261230.json")


def direct_binding(text):
    mentions = SB.vehicle_mentions(text)
    for p in SB.find_plates(text):
        if p.get("strength") != "valid":
            continue
        subject, level = SB.attribution_for(text, mentions, p["start"])
        if level in ("clause", "sentence_unique"):
            return "plate", p["norm"], p["display"], subject
    for h in SB.find_slots(text):
        subject, level = SB.attribution_for(text, mentions, h["start"])
        if level in ("clause", "sentence_unique"):
            return "slot", h["value"], h["value"] + "号", subject
    return None, None, None, None


def case_rows(row):
    pack = row.get("event_pack") or {}
    claims = CL.build_claims(pack)
    conflicts = CL.conflicts(claims)
    conflict_subjects = set()
    inside_vs_crossing = False
    for c in conflicts:
        conflict_subjects.update(c.get("subjects") or [])
        if c.get("type") == "inside_vs_crossing":
            inside_vs_crossing = True
    geometry_contract = ((pack.get("engineering") or {}).get("geometry_contract") or {})
    structured_geometry_n = int(geometry_contract.get("structured_wheel_line_n") or 0)
    sig_frames = defaultdict(set)
    for fact in pack.get("timeline") or []:
        text = str(fact.get("text") or "")
        fi = fact.get("frame")
        if fi is None:
            continue
        for p in SB.find_plates(text):
            if p.get("strength") == "valid":
                sig_frames[("plate", p["norm"])].add(int(fi))
        for h in SB.find_slots(text):
            sig_frames[("slot", h["value"])].add(int(fi))
    rows = []
    for claim in claims:
        text = str(claim.get("text") or "")
        mentions = SB.vehicle_mentions(text)
        binding, value, display, subject_label = direct_binding(text)
        frames = sig_frames.get((binding, value)) if binding else set()
        multi_frame = bool(frames and len(frames) >= 2)
        geometry = bool(structured_geometry_n > 0 and any(w in text for w in ("车轮", "轮", "压线", "车位线", "标线", "跨位", "压过")))
        subject_evidence = bool(mentions)
        conflict = bool(conflict_subjects and set(claim.get("subjects") or []) & conflict_subjects)
        platform_contradiction = bool(inside_vs_crossing and claim.get("source_type") == "platform_clue")
        tier, reasons = CT.assign_tier(subject_evidence=subject_evidence, binding=bool(binding), geometry=geometry,
                                       multi_frame=multi_frame, conflict=conflict, platform_contradiction=platform_contradiction)
        signals = {"binding": binding, "binding_value": display, "subject_label": subject_label,
                   "geometry": geometry, "multi_frame": multi_frame, "conflict": conflict,
                   "platform_contradiction": platform_contradiction}
        out = {"case_id": row["id"], "tier": tier, "tier_reason": reasons,
               "claim": claim, "signals": signals, "subject_mentions": [m["label"] for m in mentions],
               "structured_wheel_line_n": structured_geometry_n}
        rows.append(out)
    return rows


def pick_diverse(rows, limit=10):
    buckets = {"plate": [], "slot": [], "conflict": [], "vlm": [], "unclear": []}
    for r in rows:
        sig = r["signals"]
        if sig.get("conflict") or sig.get("platform_contradiction"):
            buckets["conflict"].append(r)
        elif sig.get("binding") == "plate":
            buckets["plate"].append(r)
        elif sig.get("binding") == "slot":
            buckets["slot"].append(r)
        elif r.get("subject_mentions"):
            buckets["vlm"].append(r)
        else:
            buckets["unclear"].append(r)
    order = ["plate", "slot", "conflict", "vlm", "unclear"]
    out = []
    seen = set()
    while len(out) < limit and any(buckets.values()):
        progressed = False
        for k in order:
            while buckets[k]:
                r = buckets[k].pop(0)
                key = (r["case_id"], r["claim"].get("claim_id"), r["claim"].get("text"))
                if key in seen:
                    continue
                seen.add(key)
                out.append(r)
                progressed = True
                break
            if len(out) >= limit:
                break
        if not progressed:
            break
    return out


def main():
    rows = [json.loads(line) for line in open(SRC, encoding="utf-8") if line.strip()]
    all_rows = []
    for row in rows:
        all_rows.extend(case_rows(row))
    picked = pick_diverse(all_rows, 10)
    dist = CT.tier_distribution(picked)
    report_rows = []
    for r in picked:
        c = r["claim"]
        report_rows.append({
            "case_id": r["case_id"],
            "claim_id": c.get("claim_id"),
            "claim_text": SB.redact_plates_text(c.get("text") or "")[:220],
            "source": c.get("source"),
            "source_type": c.get("source_type"),
            "subject_mentions": r["subject_mentions"][:4],
            "binding": r["signals"].get("binding") or "none",
            "binding_value": SB.redact_plates_text(r["signals"].get("binding_value") or "") if r["signals"].get("binding_value") else None,
            "subject_label": r["signals"].get("subject_label"),
            "geometry": r["signals"].get("geometry"),
            "multi_frame": r["signals"].get("multi_frame"),
            "conflict": r["signals"].get("conflict"),
            "platform_contradiction": r["signals"].get("platform_contradiction"),
            "tier": r["tier"],
            "tier_reason": r["tier_reason"],
            "structured_wheel_line_n": r["structured_wheel_line_n"],
        })
    out = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": os.path.relpath(SRC, ROOT),
        "total_claims": len(all_rows),
        "picked_n": len(report_rows),
        "tier_distribution": dist,
        "rows": report_rows,
    }
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("total_claims=%d picked=%d dist=%s" % (len(all_rows), len(report_rows), json.dumps(dist, ensure_ascii=False)))
    for r in report_rows:
        print("%s %s %s | %s | %s" % (r["case_id"], r["claim_id"], r["tier"], r["binding"], (r["tier_reason"] or [""])[0]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
