# -*- coding: utf-8 -*-
"""把 gold-review 页导出的 gold_review.json 应用到题面，并重建摘要组/视频组页面。

gold-review 页导出的结构：[{id, title, answers:{question1,gold1,frame1,time1,verified1,...}}]
只有 verified{i}=="yes" 的题算人工核对过；其余保留机器草案并标记 unverified。

用法：
  python eval/summary_equivalence_pilot/ingest_gold_review.py --gold gold_review.json --outdir _pilot_check
  python eval/summary_equivalence_pilot/ingest_gold_review.py --gold gold_review.json --publish
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EVAL = os.path.dirname(HERE)
ROOT = os.path.dirname(EVAL)
sys.path.insert(0, HERE)

import render_pilot as RP  # noqa: E402

DRAFT = json.load(open(os.path.join(HERE, "questions_draft.json"), encoding="utf-8"))


def apply_answers(draft, exported):
    """draft: questions_draft.json list; exported: gold_review.json list -> (items, audit)."""
    by_case = {x.get("id"): x for x in exported or []}
    items, audit = [], []
    for case in draft:
        answers = ((by_case.get(case.get("id")) or {}).get("answers") or {})
        questions = []
        verified_n = 0
        for i, q in enumerate(case.get("questions") or [], 1):
            verified = str(answers.get("verified%d" % i) or "").strip().lower() == "yes"
            new_q = dict(q)
            if verified:
                new_q["question"] = str(answers.get("question%d" % i) or q.get("question") or "").strip()
                new_q["draft_answer"] = str(answers.get("gold%d" % i) or q.get("draft_answer") or "").strip()
                frame = str(answers.get("frame%d" % i) or "").strip()
                stamp = str(answers.get("time%d" % i) or "").strip()
                if frame:
                    try:
                        new_q["evidence_frame"] = int(frame)
                    except ValueError:
                        new_q["evidence_frame"] = frame
                if stamp:
                    try:
                        new_q["evidence_time_s"] = float(stamp)
                    except ValueError:
                        new_q["evidence_time_s"] = stamp
                new_q["review_status"] = "human_verified"
                verified_n += 1
            else:
                new_q["review_status"] = "unverified"
            questions.append(new_q)
        item = dict(case)
        item["questions"] = questions
        items.append(item)
        audit.append({"id": case.get("id"), "verified": verified_n, "total": len(questions)})
    return items, audit


def render_pages(items, outdir):
    RP.Q = items
    os.makedirs(outdir, exist_ok=True)
    written = []
    for name, fn in [("summary-only.html", RP.summary_page), ("video-only.html", RP.video_page)]:
        path = os.path.join(outdir, name)
        open(path, "w", encoding="utf-8").write(fn())
        written.append(path)
    return written


def publish(outdir):
    pairs = [("summary-only.html", "summary-equivalence-summary.html"),
             ("video-only.html", "summary-equivalence-video.html")]
    copied = []
    for src, dst in pairs:
        shutil.copyfile(os.path.join(outdir, src), os.path.join(ROOT, dst))
        copied.append(dst)
    return copied


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--gold", default=os.path.join(ROOT, "gold_review.json"))
    ap.add_argument("--outdir", default=os.path.join(HERE, "gold_applied_pages"))
    ap.add_argument("--publish", action="store_true")
    args = ap.parse_args(argv)
    exported = json.load(open(args.gold, encoding="utf-8"))
    items, audit = apply_answers(DRAFT, exported)
    total_q = sum(a["total"] for a in audit)
    verified = sum(a["verified"] for a in audit)
    full_cases = [a["id"] for a in audit if a["verified"] == a["total"] and a["total"]]
    out_json = os.path.join(os.path.dirname(args.gold) or ".", "gold_review_applied.json")
    json.dump({"verified": verified, "total": total_q, "cases": audit,
               "items": items}, open(out_json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    pages = render_pages(items, args.outdir)
    copied = publish(args.outdir) if args.publish else []
    print(json.dumps({"verified": verified, "total": total_q, "full_cases": len(full_cases),
                      "pages": [os.path.relpath(p, ROOT) for p in pages],
                      "published": copied}, ensure_ascii=False))
    if verified == 0:
        print("警告：没有任何题被勾选“已看视频并核对”，页面仍用机器草案。", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
