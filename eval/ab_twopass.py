# -*- coding: utf-8 -*-
"""两遍式 A/B：同一批人工标注样本，A=现有 1fps 预算抽帧，B=两遍式+主体打分。

用法：
  set MAAS_AK=...   set ARK_API_KEY=...
  python eval/ab_twopass.py --limit 5
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import fetch as FETCH  # noqa: E402
import run as R  # noqa: E402


def load_cases():
    ann = json.load(open(os.path.join(HERE, "results", "review30", "annotations.json"), encoding="utf-8"))
    meta = json.load(open(os.path.join(HERE, "results", "review30.json"), encoding="utf-8"))
    allc = {c["id"]: c for c in json.load(open(os.path.join(HERE, "cases-all.json"), encoding="utf-8"))["cases"]}
    out = []
    for m in meta:
        cid = m["id"]
        if cid not in ann:
            continue
        base = allc.get(cid, {})
        out.append({"id": cid, "title": m.get("title", ""), "url": base.get("url", ""),
                    "maas_task": m.get("maas", ""), "ocr": base.get("ocr", ""),
                    "human": ann[cid]})
    return out


def ensure_video(c, outdir, ak):
    dst = os.path.join(outdir, c["id"] + ".mp4")
    if os.path.exists(dst) and os.path.getsize(dst) > 100 * 1024:
        return dst, "cached"
    if ak and c.get("maas_task") and FETCH.from_maas_video(c["maas_task"], ak, dst):
        return dst, "maas"
    if c.get("url") and "douyin" in c["url"] and FETCH.from_douyin(c["url"], dst):
        return dst, "douyin"
    return None, "fail"


def args_for(videos, out, arm, api_key):
    return types.SimpleNamespace(
        videos=videos, out=os.path.join(out, arm), mock=False, synthetic=2, dump_prompts=False,
        api_key=api_key, model="doubao-seed-2-1-lite",
        base_url=os.environ.get("ARK_BASE_URL", "https://maas.zhiruicx.com/token/v1"),
        frames_source="video", maas_ak=os.environ.get("MAAS_AK", ""), thinking=False,
        brand_pass=False, brand_v2=False, prefilter=False, gate=False, hint_from_title=True,
        track=False, frame_seed=None, fixed_fps=False, select_peaks=False,
        two_pass=(arm == "B"), two_pass_windows=2, fine_fps=3.0,
        subject_score=(arm == "B"),
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--ids", default="")
    ap.add_argument("--out", default=os.path.join(HERE, "results", "ab_twopass"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    vdir = os.path.join(HERE, "videos", "ab")
    os.makedirs(vdir, exist_ok=True)
    cases = load_cases()
    if a.ids:
        want = set(a.ids.split(","))
        cases = [c for c in cases if c["id"] in want]
    if a.limit:
        cases = cases[:a.limit]

    ak = os.environ.get("MAAS_AK", "")
    got, skipped = [], []
    for c in cases:
        vid, how = ensure_video(c, vdir, ak)
        if not vid:
            skipped.append({"id": c["id"], "reason": "no_video"})
            continue
        c["video"] = vid
        c["source"] = how
        got.append(c)
    print(json.dumps({"cases": len(cases), "with_video": len(got), "skipped": len(skipped)}, ensure_ascii=False))

    argsA = args_for(vdir, a.out, "A", os.environ.get("ARK_API_KEY", ""))
    argsB = args_for(vdir, a.out, "B", os.environ.get("ARK_API_KEY", ""))
    rows = []
    for i, c in enumerate(got, 1):
        ra = R.run_one(c, argsA)
        rb = R.run_one(c, argsB)
        rows.append({"id": c["id"], "label": c["human"], "source": c["source"],
                     "A": ra, "B": rb})
        print("%d/%d %s A=%s B=%s" % (i, len(got), c["id"], ra.get("status"), rb.get("status")), flush=True)
    json.dump({"rows": rows, "skipped": skipped}, open(os.path.join(a.out, "ab.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()