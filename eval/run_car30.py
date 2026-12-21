# -*- coding: utf-8 -*-
"""在 30 条 car 停车任务上跑 wheel_line：覆盖率和准确率。"""
from __future__ import annotations

import json
import os
import sys
import types

import openpyxl

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import fetch as FETCH  # noqa: E402
import run as R  # noqa: E402


def load():
    wb = openpyxl.load_workbook(os.path.join(ROOT, "car30_YOLO_AB-20261218.xlsx"), data_only=True)
    rows = list(wb.worksheets[0].iter_rows(values_only=True))
    head = [str(h) for h in rows[0]]
    idx = {h: i for i, h in enumerate(head)}
    out = []
    for r in rows[1:]:
        no = str(r[idx["#"]]).strip()
        out.append({"id": "c30-%02d" % int(no), "title": str(r[idx["标题"]] or ""),
                    "maas_task": str(r[idx["Maas任务"]] or ""), "seq": int(no)})
    return out


def args_for(vdir, out):
    return types.SimpleNamespace(
        videos=vdir, out=out, mock=False, synthetic=2, dump_prompts=False,
        api_key=os.environ.get("ARK_API_KEY", ""), model="doubao-seed-2-1-lite",
        base_url=os.environ.get("ARK_BASE_URL", "https://maas.zhiruicx.com/token/v1"),
        frames_source="video", maas_ak=os.environ.get("MAAS_AK", ""), thinking=False,
        brand_pass=False, brand_v2=False, prefilter=False, gate=False, hint_from_title=True,
        track=False, frame_seed=None, fixed_fps=False, select_peaks=False,
        two_pass=True, two_pass_windows=2, fine_fps=3.0, subject_score=True,
        wheel_vote=globals().get("WHEEL_VOTE", 0), wheel_vote_adaptive=globals().get("WHEEL_ADAPTIVE", False),
        max_frames=globals().get("MAX_FRAMES", 0), frame_width=globals().get("FRAME_WIDTH", 768),
        subject_crop=globals().get("SUBJECT_CROP", False),
        review_queue=True)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", default="")
    ap.add_argument("--out", default="car30_wheelline")
    ap.add_argument("--wheel-vote", type=int, default=0)
    ap.add_argument("--adaptive", action="store_true")
    ap.add_argument("--max-frames", type=int, default=0)
    ap.add_argument("--frame-width", type=int, default=768)
    ap.add_argument("--subject-crop", action="store_true")
    ns = ap.parse_args()
    global WHEEL_VOTE, WHEEL_ADAPTIVE
    WHEEL_VOTE = ns.wheel_vote
    WHEEL_ADAPTIVE = ns.adaptive
    global MAX_FRAMES, FRAME_WIDTH, SUBJECT_CROP
    MAX_FRAMES = ns.max_frames
    FRAME_WIDTH = ns.frame_width
    SUBJECT_CROP = ns.subject_crop
    out = os.path.join(HERE, "results", ns.out)
    vdir = os.path.join(HERE, "videos", "car30")
    os.makedirs(out, exist_ok=True)
    os.makedirs(vdir, exist_ok=True)
    ak = os.environ.get("MAAS_AK", "")
    cases = load()
    if ns.ids:
        want = set(ns.ids.split(","))
        cases = [c for c in cases if c["id"] in want]
    a = args_for(vdir, out)
    rows = []
    for c in cases:
        vid = os.path.join(vdir, c["id"] + ".mp4")
        if not (os.path.exists(vid) and os.path.getsize(vid) > 100 * 1024):
            if not (c["maas_task"] and FETCH.from_maas_video(c["maas_task"], ak, vid)):
                rows.append({"id": c["id"], "status": "no_video"})
                print(c["id"], "no_video", flush=True)
                continue
        rec = R.run_one(c, a)
        try:
            ans = json.loads(rec.get("answer") or "{}")
        except Exception:
            ans = {}
        g = ans.get("geometry") or {}
        rows.append({"id": c["id"], "title": c["title"], "maas": c["maas_task"],
                     "answer": rec.get("answer"),
                     "facts": ans.get("facts") or [],
                     "unknown_reasons": ans.get("unknown_reasons") or [],
                     "confidence": ans.get("confidence"),
                     "review": rec.get("review"),
                     "status": rec.get("status"),
                     "frames": rec.get("frames"), "tokens": rec.get("total_tokens"),
                     "total_s": rec.get("total_s"), "brand": rec.get("brand"),
                     "wheel_line": rec.get("wheel_line_merged") or (g.get("wheel_line") or []),
                     "boundary": g.get("boundary_relation"),
                     "slot_visible": g.get("slot_lines_visible"),
                     "wheels_visible": g.get("wheels_visible"),
                     "violations": rec.get("violation_types") or [],
                     "wheel_vote": rec.get("wheel_vote"),
                     "run_answers": rec.get("run_answers")})
        print(c["id"], rec.get("status"), len(rows[-1]["wheel_line"]), rows[-1]["violations"], flush=True)
    json.dump(rows, open(os.path.join(out, "car30.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()