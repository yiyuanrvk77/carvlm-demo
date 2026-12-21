# -*- coding: utf-8 -*-
"""造硬数据集：34 条真实内容，原生分辨率均匀 6 帧重跑，把答案存下来。

为什么需要：换帧后新增的误报（b5-41、b5-49）只在「新答案」上出现，
而旧答案里 FP=0，没法测「收紧事实→类型」的效果。先把新答案存下来，
才能在同一个数据集上比「现行规则 vs 收紧规则」。

用法：
  python eval/exp_fact_gate.py            # 采集 + 存 _exp_fact/answers.json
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
import metrics as M  # noqa: E402
import model as MODEL  # noqa: E402
import prompts as P  # noqa: E402
import violations as VIO  # noqa: E402

BASE_URL = os.environ.get("ARK_BASE_URL") or "https://maas.zhiruicx.com/token/v1"
OUT = os.path.join(ROOT, "_exp_fact")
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


def gold_map():
    files = [os.path.expanduser("~/Downloads/第五批-21条-金标-20261221-全填.xlsx"),
             os.path.join(ROOT, "第五批-新增13条-金标-20261221.xlsx")]
    gold = {}
    for p in files:
        try:
            for k, v in M.load_gold(p).items():
                t = M._norm(v.get("title"))
                if t:
                    gold.setdefault(t, v)
        except Exception:
            continue
    return gold


def native_frames(vid, k=6, max_side=1080):
    try:
        dur = F.probe(vid)["duration_s"]
    except Exception:
        return []
    outdir = os.path.join(OUT, "frames", os.path.basename(vid)[:-4])
    os.makedirs(outdir, exist_ok=True)
    outs = []
    for i in range(k):
        frac = (i + 1) / (k + 1.0)
        t = max(0.2, min(dur - 0.2, dur * frac))
        p = os.path.join(outdir, "%02d.jpg" % i)
        try:
            F.extract_native(vid, t, p)
        except Exception:
            continue
        if not os.path.exists(p):
            continue
        if max_side:
            try:
                from PIL import Image
                im = Image.open(p)
                if max(im.size) > max_side:
                    r = max_side / float(max(im.size))
                    im = im.resize((int(im.width * r), int(im.height * r)), Image.LANCZOS)
                    im.save(p, quality=88)
            except Exception:
                pass
        outs.append((i + 1, round(t, 1), p))
    return outs


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", type=int, default=6)
    ap.add_argument("--max-side", type=int, default=1080)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args(argv)
    if not os.environ.get("ARK_API_KEY"):
        print("缺 ARK_API_KEY")
        return 2
    os.makedirs(OUT, exist_ok=True)
    cases = real_cases()
    if args.limit:
        cases = cases[:args.limit]
    gold = gold_map()
    print("真实用例（有本地视频）：%d" % len(cases))
    store = {}
    t_all = time.time()
    for i, c in enumerate(cases, 1):
        cid = c["id"]
        got = native_frames(find_video(cid), args.frames, args.max_side)
        if not got:
            print("  跳过 %s：抽不到帧" % cid)
            continue
        frames = [(no, t, MODEL.data_url(p)) for no, t, p in got]
        msgs = P.build_messages(frames, "", "", "", compact=False)
        t0 = time.time()
        try:
            res = MODEL.call(msgs, model="doubao-seed-2-1-lite", base_url=BASE_URL,
                             thinking_disabled=True, timeout=180)
        except Exception as e:
            print("  失败 %s：%s" % (cid, str(e)[:80]))
            continue
        raw = res.get("text") or ""
        ans = M.parse_answer(raw)
        g = gold.get(M._norm(c.get("title"))) or {}
        store[cid] = {"id": cid, "title": c.get("title"), "raw": raw,
                      "frames": [no for no, _t, _p in got],
                      "gold_has": str(g.get("has") or ""), "gold_type": str(g.get("type") or ""),
                      "types_current": VIO.types(ans),
                      "tokens": res.get("total_tokens"), "s": round(time.time() - t0, 1)}
        print("[%d/%d] %s facts=%d 轮线=%d 当前判定=%s" % (
            i, len(cases), cid, len(ans.get("facts") or []),
            len((ans.get("geometry") or {}).get("wheel_line") or []),
            "/".join(VIO.types(ans)) or "无"))
    json.dump(store, open(os.path.join(OUT, "answers.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("\n已存 %d 条答案到 _exp_fact/answers.json，用时 %.0fs" % (len(store), time.time() - t_all))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
