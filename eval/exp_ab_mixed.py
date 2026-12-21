# -*- coding: utf-8 -*-
"""公平版 A/B 的 B 臂：标题提示 + 混合帧（事件窗 + 均匀），原生分辨率。

上一版 A/B 有两个 confound：A 臂带标题提示、B 臂没带；B 臂只有均匀帧、没有事件窗。
这一臂把两个都补上：
  · 帧：事件窗（两遍式 plan_windows 取峰）最多 3 张 + 全片均匀 3 张，原生 1080；
  · 提示：和 run.py 默认一致，用标题里的主体指向（HINTS.extract）。

用法：
  python eval/exp_ab_mixed.py            # 采集 34 条，存 _exp_ab/arm_mixed_answers.json
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import frames as F  # noqa: E402
import hints as HINTS  # noqa: E402
import metrics as M  # noqa: E402
import model as MODEL  # noqa: E402
import prompts as P  # noqa: E402
import twopass as TWOPASS  # noqa: E402

BASE_URL = os.environ.get("ARK_BASE_URL") or "https://maas.zhiruicx.com/token/v1"
OUT = os.path.join(ROOT, "_exp_ab")
VIDEO_DIRS = [os.path.join(HERE, "videos", d) for d in ("b5", "b5x", "car30", "p0", "")]


def find_video(cid):
    for d in VIDEO_DIRS:
        p = os.path.join(d, cid + ".mp4")
        if os.path.exists(p):
            return p
    return None


def real_cases():
    ids = [r["id"] for r in M.ok_rows(M.load_rows("real42"))]
    cases = {}
    for fn in glob.glob(os.path.join(HERE, "*cases*.json")) + glob.glob(os.path.join(HERE, "import-*.json")):
        try:
            d = json.load(open(fn, encoding="utf-8"))
        except Exception:
            continue
        for c in (d.get("cases") or []) if isinstance(d, dict) else []:
            if c.get("id") in ids:
                cases.setdefault(c["id"], c)
    return [cases[i] for i in ids if i in cases and find_video(i)]


def mixed_times(vid, dur, n_even=3, max_event=3, gap=0.8):
    """事件窗取峰附近 + 全片均匀，合起来按时间排序去重。"""
    times = []
    try:
        plan = TWOPASS.plan_windows(vid, dur, max_windows=2)
    except Exception:
        plan = {"windows": []}
    for w in (plan.get("windows") or [])[:max_event]:
        peak = float(w.get("peak") or 0)
        times.append(max(0.2, min(dur - 0.2, peak)))
        times.append(max(0.2, min(dur - 0.2, peak + 0.7)))
    times = times[:max_event]
    for i in range(n_even):
        times.append(max(0.2, min(dur - 0.2, dur * (i + 1) / (n_even + 1.0))))
    times.sort()
    picked = []
    for t in times:
        if not picked or t - picked[-1] >= gap:
            picked.append(t)
    return picked


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--max-side", type=int, default=1080)
    ap.add_argument("--n-even", type=int, default=3, help="均匀帧数")
    ap.add_argument("--max-event", type=int, default=3, help="事件窗帧数")
    ap.add_argument("--out-name", default="arm_mixed_answers.json")
    args = ap.parse_args(argv)
    if not os.environ.get("ARK_API_KEY"):
        print("缺 ARK_API_KEY")
        return 2
    os.makedirs(OUT, exist_ok=True)
    cases = real_cases()
    if args.limit:
        cases = cases[:args.limit]
    print("用例：%d（混合帧 + 标题提示）" % len(cases))
    store = {}
    t_all = time.time()
    for i, c in enumerate(cases, 1):
        cid = c["id"]
        vid = find_video(cid)
        try:
            dur = F.probe(vid)["duration_s"]
        except Exception:
            print("  跳过 %s：读不了时长" % cid)
            continue
        times = mixed_times(vid, dur, n_even=args.n_even, max_event=args.max_event)
        outdir = os.path.join(OUT, "mixed_frames", cid)
        os.makedirs(outdir, exist_ok=True)
        got = []
        for k, t in enumerate(times, 1):
            p = os.path.join(outdir, "%02d.jpg" % k)
            try:
                F.extract_native(vid, t, p)
            except Exception:
                continue
            if not os.path.exists(p):
                continue
            if args.max_side:
                try:
                    from PIL import Image
                    im = Image.open(p)
                    if max(im.size) > args.max_side:
                        r = args.max_side / float(max(im.size))
                        im = im.resize((int(im.width * r), int(im.height * r)), Image.LANCZOS)
                        im.save(p, quality=88)
                except Exception:
                    pass
            got.append((k, round(t, 1), p))
        if not got:
            print("  跳过 %s：抽不到帧" % cid)
            continue
        hint = HINTS.extract(c.get("title", ""))
        if hint and not HINTS.is_safe(hint):
            hint = ""
        frames = [(no, t, MODEL.data_url(p)) for no, t, p in got]
        msgs = P.build_messages(frames, "", hint, "", compact=False)
        t0 = time.time()
        try:
            res = MODEL.call(msgs, model="doubao-seed-2-1-lite", base_url=BASE_URL,
                             thinking_disabled=True, timeout=180)
        except Exception as e:
            print("  失败 %s：%s" % (cid, str(e)[:80]))
            continue
        secs = round(time.time() - t0, 1)
        store[cid] = {"id": cid, "title": c.get("title"), "hint": hint,
                      "raw": res.get("text") or "",
                      "frames": [no for no, _t, _p in got], "times": [t for _n, t, _p in got],
                      "tokens": res.get("total_tokens"), "s": secs}
        print("[%d/%d] %s 帧 %d（%s）hint=%s tokens=%s %.1fs" % (
            i, len(cases), cid, len(got), "、".join("%.0fs" % t for _n, t, _p in got),
            (hint[:14] or "-"), res.get("total_tokens"), secs))
    out = os.path.join(OUT, args.out_name)
    json.dump(store, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("\n已存 %d 条到 %s，用时 %.0fs" % (len(store), out, time.time() - t_all))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
