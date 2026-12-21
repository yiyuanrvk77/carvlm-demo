# -*- coding: utf-8 -*-
"""实验三：把「沉默」案例换成原生分辨率帧重看，能不能抽出违规事实。

为什么做：182 条里 51% 没有 facts/轮线，其中很多是「车小/画面糊」。
如果换高清帧就能抽出事实，那要改的是抽帧分辨率（frame_width），不是提示词。

只跑变体（沉默案例的基线已知为 0 条 facts / 0 条轮线），省一半 token。

用法（需要 ARK_API_KEY，且用例有本地视频）：
  python eval/exp_resolution_facts.py --limit 20
"""
from __future__ import annotations

import argparse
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
import exp_sahi_brand as EX  # noqa: E402
import exp_native_brand as NB  # noqa: E402

BASE_URL = EX.BASE_URL


def silent_cases(limit=0):
    out = []
    for c in EX.load_unknown(0):
        # 沉默 = 无 facts 无轮线（brand 单独看，这里不筛）
        vid = NB.find_video(c["id"])
        if not vid:
            continue
        out.append({"id": c["id"], "vid": vid})
    return out[:limit] if limit else out


def native_frames(vid, k=6, max_side=0):
    try:
        dur = F.probe(vid)["duration_s"]
    except Exception:
        return []
    outdir = os.path.join(ROOT, "_exp_res")
    os.makedirs(outdir, exist_ok=True)
    outs = []
    for i in range(k):
        frac = (i + 1) / (k + 1.0)
        t = max(0.2, min(dur - 0.2, dur * frac))
        p = os.path.join(outdir, "%s_%02d.jpg" % (os.path.basename(vid)[:-4], i))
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
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--frames", type=int, default=6)
    ap.add_argument("--max-side", type=int, default=1080)
    ap.add_argument("--out", default="原生帧-事实抽取实验-20261221.md")
    args = ap.parse_args(argv)
    if not os.environ.get("ARK_API_KEY"):
        print("缺 ARK_API_KEY")
        return 2
    cases = silent_cases(args.limit)
    print("沉默（无 facts 无轮线）且有本地视频：%d" % len(cases))
    rows = []
    got_facts = got_wl = got_types = 0
    tok = 0
    for i, c in enumerate(cases, 1):
        got = native_frames(c["vid"], args.frames, args.max_side)
        if not got:
            print("  跳过 %s：抽不到帧" % c["id"])
            continue
        frames = [(no, t, MODEL.data_url(p)) for no, t, p in got]
        msgs = P.build_messages(frames, "", "", "", compact=False)
        t0 = time.time()
        try:
            res = MODEL.call(msgs, model="doubao-seed-2-1-lite", base_url=BASE_URL, thinking_disabled=True)
        except Exception as e:
            print("  失败 %s：%s" % (c["id"], str(e)[:80]))
            continue
        secs = round(time.time() - t0, 1)
        ans = M.parse_answer(res.get("text") or "")
        facts = [f for f in (ans.get("facts") or []) if isinstance(f, dict)]
        wl = [w for w in ((ans.get("geometry") or {}).get("wheel_line") or []) if isinstance(w, dict)]
        types = VIO.types(ans)
        tok += res.get("total_tokens") or 0
        got_facts += 1 if facts else 0
        got_wl += 1 if wl else 0
        got_types += 1 if types else 0
        rows.append({"id": c["id"], "facts": len(facts), "wl": len(wl),
                     "types": "/".join(types), "tokens": res.get("total_tokens"), "s": secs})
        print("[%d/%d] %s 原生帧 %d 张 → facts %d / 轮线 %d / 判定 %s（%ss）" % (
            i, len(cases), c["id"], len(frames), len(facts), len(wl), "/".join(types) or "无", secs))
    n = len(rows)
    L = ["# 原生分辨率帧能否补出证据（2026-12-21）", "",
         "- 样本：%d 条**沉默**案例（基线：0 条 facts、0 条轮线）" % n,
         "- 变体：从原视频按均匀时间点抽 %d 张**原生分辨率**帧（长边压到 %d），同一套提示词重跑" % (args.frames, args.max_side),
         "",
         "| 指标 | 结果 |",
         "|---|---|",
         "| 抽出 facts 的案例 | %d/%d（%.1f%%） |" % (got_facts, n, 100.0 * got_facts / max(1, n)),
         "| 抽出轮线的案例 | %d/%d（%.1f%%） |" % (got_wl, n, 100.0 * got_wl / max(1, n)),
         "| 能判出违规的案例 | %d/%d（%.1f%%） |" % (got_types, n, 100.0 * got_types / max(1, n)),
         "| tokens 合计 | %d |" % tok,
         "", "| 用例 | facts | 轮线 | 判定 | tokens | 耗时s |", "|---|---|---|---|---|---|"]
    for r in rows:
        L.append("| %s | %d | %d | %s | %s | %s |" % (r["id"], r["facts"], r["wl"], r["types"] or "无", r["tokens"], r["s"]))
    out = os.path.join(ROOT, args.out)
    open(out, "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("\nfacts %d/%d ｜ 轮线 %d/%d ｜ 判定 %d/%d" % (got_facts, n, got_wl, n, got_types, n))
    print("已写 " + out)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
