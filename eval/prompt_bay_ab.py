# -*- coding: utf-8 -*-
"""实验：让模型直接给「占几个车位」字段，看能不能把"跨位"和"压线"分开。

背景：文本规则分不开这两类（实测规则提升会把 20 条压线错判成占位，类型正确率
90%→75%）。所以换个思路：不改规则，让模型在 geometry 里显式报
  bay_span.bays_occupied  1|2|unknown
  bay_span.divider_crossed true|false|unknown
再用规则读这个字段。这个脚本只在存量帧上跑小样本验证，验证通过才改正式提示词。

用法：
  python eval/prompt_bay_ab.py                 # 30 条：6 条占位 + 24 条压线
  python eval/prompt_bay_ab.py --limit 10
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import metrics as M  # noqa: E402
import model as MODEL  # noqa: E402
import prompts as P  # noqa: E402
import replay_rules as R  # noqa: E402
import violations as VIO  # noqa: E402

SYSTEM = P.SYSTEM

USER_BAY = """这是同一段视频的 {n} 帧，按时间顺序排列（第 1 帧最靠前）。
{frame_lines}

请只输出 JSON：
{{
  "subject": {{"present": true|false|"unknown", "brand": "...", "brand_evidence": "帧号或 unknown"}},
  "scene": "室内停车场|露天停车场|道路|其他|unknown",
  "facts": [{{"type": "{type_enum}", "subject": "target", "frames": [3, 4], "quote": "该行为的一句话事实"}}],
  "geometry": {{"slot_lines_visible": true|false, "wheels_visible": true|false,
               "wheel_line": [{{"wheel": "左前|右前|左后|右后", "line": "车位分隔线|车位边线|通道线|禁停区|黄色网格线|盲道|斑马线|停止线|实线|导流线",
                               "side": "线内|线上|线外", "frame": 3}}],
               "boundary_relation": "inside|crossing|unknown",
               "bay_span": {{"bays_occupied": 1|2|"unknown",
                            "divider_crossed": true|false|"unknown",
                            "evidence_frames": [帧号]}}}},
  "confidence": 0.0,
  "unknown_reasons": ["看不清的原因，逐条写"]
}}

规则：
- 只对目标主体输出事实；其他车辆不判定。
- frames 只能取 1 到 {n}。
- **bay_span 只回答"这辆车占了几个车位"，是给后面规则用的，不是违规定性**：
  · bays_occupied = 1：整辆车落在同一个车位范围内。**车轮压在车位边线上仍算 1**，
    只是压线，不是占两个车位。
  · bays_occupied = 2：车身穿过了两个相邻车位之间的**车位分隔线**，同时占了两个车位；
    典型画面是车身明显横跨分隔线、或车身主体一半在这一格一半在相邻那格。
  · 判断依据只能是**看得见的车位分隔线 / 车位边框**。看不见分隔线、或只看见一半车位，
    写 "unknown"，**不要用车身形状、车辆尺寸去推断**。
  · divider_crossed：有车轮或车身压在车位分隔线上写 true，否则 false，看不清 "unknown"。
  · evidence_frames 写支撑这个判断的帧号（1–{n}）。
- 其余规则同前：只写看得见的、禁止否定性结论、quote ≤40 字、type 只用枚举、拿不准写 other。"""


# 这个 AK 是 MaaS 代理的，和 model.py 默认的方舟直连不是同一个入口
BASE_URL = os.environ.get("ARK_BASE_URL") or "https://maas.zhiruicx.com/token/v1"


def bay_messages(frames):
    frame_lines = "\n".join("- 第 %d 帧（frame=%d）" % (i + 1, no) for i, (no, _t, _p) in enumerate(frames))
    text = USER_BAY.format(n=len(frames), frame_lines=frame_lines, type_enum=P.VIOLATION_ENUM)
    content = [{"type": "text", "text": text}]
    for _no, _t, url in frames:
        content.append({"type": "image_url", "image_url": {"url": url}})
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": content}]


def case_frames(run, rid, k=8):
    base = os.path.join(HERE, "results", run, "frames", str(rid))
    files = []
    for r, _, fs in os.walk(base):
        for f in sorted(fs):
            if f.lower().endswith((".jpg", ".png")):
                files.append(os.path.join(r, f))
    files = sorted(files)
    if not files:
        return []
    if len(files) > k:
        step = len(files) / float(k)
        files = [files[min(len(files) - 1, int(i * step))] for i in range(k)]
    return [(i + 1, 0.0, MODEL.data_url(p)) for i, p in enumerate(files)]


def candidates():
    specs = sorted(glob.glob(os.path.expanduser("~/Downloads/*金标*全填*.xlsx")))
    runs = {"car30": "car30_final", "h1": "heldout", "h2": "heldout2",
            "h3": "heldout3", "h4": "heldout4_merged", "b5": "b5run_all"}
    tags = {"car30金标": "car30", "留出集-30": "h1", "留出集2": "h2",
            "留出集3": "h3", "留出集4": "h4", "第五批": "b5"}
    out = []
    for p in specs:
        base = os.path.basename(p)
        tag = ""
        for key, val in tags.items():
            if base.startswith(key):
                tag = val
                break
        if not tag:
            continue
        gold = M.load_gold(p)
        run = runs[tag]
        rows = R.load_run(run)
        for cid, g, r in R.resolve(rows, gold):
            if r is None or g.get("has") != "有":
                continue
            hty = str(g.get("type") or "")
            if "占" in hty and "车位" in hty:
                cat = "占位"
            elif hty == "压线":
                cat = "压线"
            else:
                continue
            out.append({"tag": tag, "run": run, "cid": cid, "rid": r.get("id"),
                        "cat": cat, "htype": hty, "row": r})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--k", type=int, default=8, help="每案送几帧")
    ap.add_argument("--out", default="bay-span-实验-20261221.md")
    args = ap.parse_args(argv)
    key = os.environ.get("ARK_API_KEY", "")
    if not key:
        print("缺 ARK_API_KEY")
        return 2
    cands = candidates()
    if args.limit:
        cands = cands[:args.limit]
    rows = []
    hit2 = tot2 = hit1 = tot1 = 0
    for c in cands:
        frames = case_frames(c["run"], c["rid"], args.k)
        if not frames:
            print("跳过 %s：没帧" % c["rid"])
            continue
        try:
            res = MODEL.call(bay_messages(frames), base_url=BASE_URL, timeout=180)
        except Exception as e:
            print("调用失败 %s：%s" % (c["rid"], e))
            continue
        a = M.parse_answer(res.get("text") or "")
        bs = ((a.get("geometry") or {}).get("bay_span") or {})
        bays = bs.get("bays_occupied")
        crossed = bs.get("divider_crossed")
        old = VIO.types(M.parse_answer(c["row"].get("answer") or ""))
        if c["cat"] == "占位":
            tot2 += 1
            hit2 += 1 if bays == 2 else 0
        else:
            tot1 += 1
            hit1 += 1 if bays == 1 else 0
        rows.append({"tag": c["tag"], "rid": c["rid"], "cat": c["cat"], "htype": c["htype"],
                     "old": old, "bays": bays, "crossed": crossed,
                     "qd": ((a.get("geometry") or {}).get("wheel_line") or [])[:2],
                     "tok": res.get("total_tokens"), "s": res.get("latency_s")})
        print("%s %-8s %-8s old=%s bays=%s crossed=%s" % (c["tag"], c["rid"], c["cat"],
                                                           "/".join(old) or "-", bays, crossed))
    md = ["# bay_span 字段实验（存量帧，n=%d）" % len(rows), "",
          "- 人工「占两个车位」判 bays=2：%d/%d" % (hit2, tot2),
          "- 人工「压线」判 bays=1：%d/%d" % (hit1, tot1),
          "- 合计正确 %d/%d" % (hit2 + hit1, tot2 + tot1),
          "- tokens 合计 %d" % sum(r["tok"] or 0 for r in rows), "",
          "| 批次 | 用例 | 人工 | 旧规则类型 | bays_occupied | divider_crossed | 帧数 |",
          "|---|---|---|---|---|---|---|"]
    for r in rows:
        md.append("| %s | %s | %s | %s | %s | %s | - |" % (
            r["tag"], r["rid"], r["htype"], "/".join(r["old"]) or "-", r["bays"], r["crossed"]))
    out = os.path.join(ROOT, args.out)
    open(out, "w", encoding="utf-8").write("\n".join(md) + "\n")
    json.dump(rows, open(os.path.join(HERE, "..", "tmp_bay_rows.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("\n" + "\n".join(md[:6]))
    print("已写 " + out)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
