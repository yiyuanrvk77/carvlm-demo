# -*- coding: utf-8 -*-
"""闭环 A/B：现行链路（事件窗 8 帧 @768）vs 换帧+闸门（均匀 6 帧 @1080）。

两臂都用当前规则层（含三条「事实→类型」闸门），变量只有取帧策略：
  A 现行：两遍式事件窗、max_frames 8、frame_width 768（线上默认）
  B 换帧：全片均匀 6 帧、原生 1080（eval/exp_fact_gate.py 采集的答案）

评测池：回归集锁定文件的测试池（34 条真实内容，18 条有明确「有/无」标注）。
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import metrics as M  # noqa: E402
import violations as VIO  # noqa: E402

SPLIT = os.path.join(ROOT, "回归集-20261221.json")


def manifest_test_pool():
    data = json.load(open(SPLIT, encoding="utf-8"))
    return [c for c in data["cases"] if c["pool"] == "测试池"]


def load_arm_a(path):
    p = path
    if os.path.isdir(p):
        p = os.path.join(p, "results.jsonl")
    return {str(r.get("id")): r for r in M.ok_rows(M.load_rows(p))}


def load_arm_b(path):
    d = json.load(open(path, encoding="utf-8"))
    out = {}
    for cid, x in d.items():
        out[str(cid)] = {"id": cid, "answer": x.get("raw") or "",
                        "total_tokens": x.get("tokens"), "total_s": x.get("s")}
    return out


def stats_of(rows, cases):
    tp = fp = fn = tn = typed = type_ok = 0
    silent = judged = labeled = 0
    facts_n, tokens, secs = [], [], []
    per = {}
    for c in cases:
        cid = str(c["id"])
        r = rows.get(cid)
        ans = M.parse_answer((r or {}).get("answer") or "")
        types = VIO.types(ans)
        facts = [f for f in (ans.get("facts") or []) if isinstance(f, dict)]
        wl = [w for w in ((ans.get("geometry") or {}).get("wheel_line") or []) if isinstance(w, dict)]
        per[cid] = {"types": types, "n_facts": len(facts), "missing": r is None}
        facts_n.append(len(facts))
        judged += 1 if types else 0
        silent += 1 if (not facts and not wl) else 0
        if r and r.get("total_tokens"):
            tokens.append(r["total_tokens"])
        if r and r.get("total_s"):
            secs.append(r["total_s"])
        has = c["gold_has"]
        if has not in ("有", "无"):
            continue
        labeled += 1
        if has == "有":
            if types:
                tp += 1
                if c["gold_type"]:
                    typed += 1
                    type_ok += 1 if M.type_hit(c["gold_type"], types, True) else 0
            else:
                fn += 1
        else:
            if types:
                fp += 1
            else:
                tn += 1
    pos, pred = tp + fn, tp + fp
    return {"n": len(cases), "labeled": labeled, "judged": judged, "silent": silent,
            "tp": tp, "fp": fp, "fn": fn, "tn": tn, "typed": typed, "type_ok": type_ok,
            "P": round(100.0 * tp / pred, 1) if pred else None,
            "R": round(100.0 * tp / pos, 1) if pos else None,
            "facts_avg": round(sum(facts_n) / max(1, len(facts_n)), 2),
            "tok_p50": statistics.median(tokens) if tokens else None,
            "sec_p50": statistics.median(secs) if secs else None,
            "per": per}


def fmt(name, s):
    return ("| %s | %d | %d | %s | %d | %d | %d | %d | %d | %s | %s | %s | %s | %s |" % (
        name, s["labeled"], s["silent"], s["facts_avg"], s["judged"],
        s["tp"], s["fp"], s["fn"], s["tn"],
        "-" if s["P"] is None else "%.1f%%" % s["P"],
        "-" if s["R"] is None else "%.1f%%" % s["R"],
        "%d/%d" % (s["type_ok"], s["typed"]),
        "-" if s["tok_p50"] is None else int(s["tok_p50"]),
        "-" if s["sec_p50"] is None else round(s["sec_p50"], 1)))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm-a", default=os.path.join(ROOT, "_exp_ab", "arm_plain2"))
    ap.add_argument("--arm-b", default=os.path.join(ROOT, "_exp_fact", "answers.json"))
    ap.add_argument("--out", default="换帧闸门闭环AB-20261221.md")
    args = ap.parse_args(argv)
    cases = manifest_test_pool()
    a = stats_of(load_arm_a(args.arm_a), cases)
    b = stats_of(load_arm_b(args.arm_b), cases)
    L = []
    L.append("# 闭环 A/B：现行取帧 vs 换帧+闸门（2026-12-21）")
    L.append("")
    L.append("> 两臂规则层相同（含三条「事实→类型」闸门），只差取帧策略；评测池 = 回归集测试池 34 条真实内容（18 条有金标）。")
    L.append(">")
    L.append("> 口径提醒：A 臂用 run.py 默认（带标题提示 hint_from_title），B 臂采集时未给提示——这是两臂构造方式带来的差异，不纯是取帧。")
    L.append("> 另外 B 臂用的是全片均匀帧，**不含事件窗**，瞬态违规（逆行/闯红灯）没验证。")
    L.append("")
    L.append("")
    L.append("| 臂 | 有标注 | 沉默 | facts均值 | 判有 | TP | FP | FN | TN | P | R | 类型(严) | tokens p50 | 耗时 p50 |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    L.append(fmt("A 现行（事件窗8帧@768）", a))
    L.append(fmt("B 换帧（均匀6帧@1080）", b))
    L.append("")
    L.append("## 逐条差异（只列判定不同的）")
    L.append("")
    L.append("| 用例 | 金标 | A 现行 | B 换帧 | 说明 |")
    L.append("|---|---|---|---|---|")
    diff = 0
    for c in cases:
        cid = str(c["id"])
        ta = a["per"][cid]["types"]
        tb = b["per"][cid]["types"]
        if sorted(ta) == sorted(tb):
            continue
        diff += 1
        has = c["gold_has"]
        note = ""
        if has == "有":
            note = "B 补回漏判" if (tb and not ta) else ("B 丢了召回" if (ta and not tb) else "都判有、类型不同")
        elif has == "无":
            note = "B 新增误报" if (tb and not ta) else ("B 消掉误报" if (ta and not tb) else "都判、类型不同")
        L.append("| %s | %s %s | %s | %s | %s |" % (cid, has or "未标", c["gold_type"] or "",
                                                   "/".join(ta) or "无", "/".join(tb) or "无", note))
    L.append("")
    L.append("## 结论")
    L.append("")
    L.append("- 沉默：A %d/%d → B %d/%d（%+.1f 个百分点）" % (
        a["silent"], a["n"], b["silent"], b["n"],
        100.0 * (b["silent"] - a["silent"]) / max(1, a["n"])))
    L.append("- facts 均值：A %s → B %s" % (a["facts_avg"], b["facts_avg"]))
    L.append("- 金标（%d 条）：A P %s%% / R %s%% → B P %s%% / R %s%%（FP %d→%d，FN %d→%d）" % (
        a["labeled"], a["P"], a["R"], b["P"], b["R"], a["fp"], b["fp"], a["fn"], b["fn"]))
    L.append("- 判定变化 %d 条（明细见上表）" % diff)
    md = chr(10).join(L)
    print(md)
    out = os.path.join(ROOT, args.out)
    open(out, "w", encoding="utf-8").write(md + chr(10))
    print(chr(10) + "已写 " + out)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
