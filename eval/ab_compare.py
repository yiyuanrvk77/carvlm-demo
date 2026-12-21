# -*- coding: utf-8 -*-
"""闭环 A/B（多臂）：同一个锁定测试池上比取帧策略。

默认三臂：
  A 现行：两遍式事件窗 8 帧 @768（线上默认，带标题提示）
  B 均匀：全片均匀 6 帧 @1080（无提示）—— 第一版实验臂
  C 混帧：事件窗 3 + 均匀 3 @1080（带标题提示）—— 公平臂，补掉前两臂的两个 confound

用法：
  python eval/ab_compare.py
  python eval/ab_compare.py --arm "A 现行=_exp_ab/arm_plain2" --arm "C 混帧=_exp_ab/arm_mixed_answers.json"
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


def load_rows(path):
    """支持 results 目录 / results.jsonl / exp 采集的 answers.json。"""
    p = path
    if os.path.isdir(p):
        p = os.path.join(p, "results.jsonl")
    if p.endswith("answers.json"):
        d = json.load(open(p, encoding="utf-8"))
        out = {}
        for cid, x in d.items():
            out[str(cid)] = {"id": cid, "answer": x.get("raw") or "",
                             "total_tokens": x.get("tokens"), "total_s": x.get("s")}
        return out
    return {str(r.get("id")): r for r in M.ok_rows(M.load_rows(p))}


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
        per[cid] = {"types": types, "missing": r is None}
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
            "tok_p50": int(statistics.median(tokens)) if tokens else None,
            "sec_p50": round(statistics.median(secs), 1) if secs else None,
            "missing": [k for k, v in per.items() if v["missing"]],
            "per": per}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", action="append", default=[], help="标签=结果目录/answers.json，可多次")
    ap.add_argument("--out", default="公平AB-混帧-20261221.md")
    args = ap.parse_args(argv)
    arms = []
    if args.arm:
        for spec in args.arm:
            label, _, path = spec.partition("=")
            arms.append((label, path))
    else:
        arms = [("A 现行（事件窗8帧@768，带提示）", os.path.join(ROOT, "_exp_ab", "arm_plain2")),
                ("B 均匀（6帧@1080，无提示）", os.path.join(ROOT, "_exp_fact", "answers.json")),
                ("C 混帧（事件3+均匀3@1080，带提示）", os.path.join(ROOT, "_exp_ab", "arm_mixed_answers.json"))]
    cases = manifest_test_pool()
    result = []
    for label, path in arms:
        if not os.path.exists(path if path.endswith(".json") else os.path.join(path, "results.jsonl")):
            print("跳过 %s：%s 不存在" % (label, path))
            continue
        result.append((label, stats_of(load_rows(path), cases)))
    if not result:
        print("没有可比的臂")
        return 2
    L = ["# 闭环 A/B（多臂）：取帧策略对比（2026-12-21）", ""
    "> 各臂规则层相同（含三条「事实→类型」闸门），评测池 = 回归集测试池 34 条真实内容（18 条有金标）。",
    "> A=线上默认（事件窗 8 帧 @768 + 提示）；B=均匀 6 帧 @1080（无提示）；C/D=混帧（事件窗+均匀，带提示）。", ""
    "| 臂 | 有标注 | 沉默 | facts均值 | 判有 | TP | FP | FN | TN | P | R | 类型(严) | tokens p50 | 耗时 p50 |",
    "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for label, s in result:
        L.append("| %s | %d | %d | %s | %d | %d | %d | %d | %d | %s | %s | %d/%d | %s | %s |" % (
            label, s["labeled"], s["silent"], s["facts_avg"], s["judged"],
            s["tp"], s["fp"], s["fn"], s["tn"],
            "-" if s["P"] is None else "%.1f%%" % s["P"],
            "-" if s["R"] is None else "%.1f%%" % s["R"],
            s["type_ok"], s["typed"],
            "-" if s["tok_p50"] is None else s["tok_p50"],
            "-" if s["sec_p50"] is None else s["sec_p50"]))
    L += ["", "## 逐条判定（只列各臂不一致的）", ""]
    head = "| 用例 | 金标 | " + " | ".join(label for label, _ in result) + " |"
    L.append(head)
    L.append("|---|---|" + "---|" * len(result))
    diff = 0
    for c in cases:
        cid = str(c["id"])
        sets = [tuple(sorted(s["per"][cid]["types"])) for _, s in result]
        if len(set(sets)) <= 1:
            continue
        diff += 1
        cells = " | ".join("/".join(s["per"][cid]["types"]) or "无" for _, s in result)
        L.append("| %s | %s %s | %s |" % (cid, c["gold_has"] or "未标", c["gold_type"] or "", cells))
    L += ["", "## 逐臂对比（相对 A）", ""]
    base_label, base = result[0]
    for label, s in result[1:]:
        L.append("- **%s**：沉默 %d→%d（%+.1f pp）｜facts %s→%s｜P %s→%s｜R %s→%s｜FP %d→%d｜FN %d→%d｜tokens %s→%s｜耗时 %s→%s" % (
            label, base["silent"], s["silent"], 100.0 * (s["silent"] - base["silent"]) / max(1, base["n"]),
            base["facts_avg"], s["facts_avg"], base["P"], s["P"], base["R"], s["R"],
            base["fp"], s["fp"], base["fn"], s["fn"],
            base["tok_p50"], s["tok_p50"], base["sec_p50"], s["sec_p50"]))
    L += ["", "## 口径提醒", ""
    "- 只验证了静态违规（停车/压线/占位）；逆行、闯红灯这类瞬态违规没样本，不能外推。",
    "- 34 条里只有 18 条有明确金标，P/R 的置信区间很宽。",
    "- 判定变化 %d 条（明细见上表）。" % diff]
    md = chr(10).join(L)
    print(md)
    out = os.path.join(ROOT, args.out)
    open(out, "w", encoding="utf-8").write(md + chr(10))
    print(chr(10) + "已写 " + out)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
