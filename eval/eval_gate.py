# -*- coding: utf-8 -*-
"""在两组数据上比「现行规则 vs 收紧闸门」：硬数据集（34 条真实内容）+ 170 条金标重放。

硬数据集 = eval/exp_fact_gate.py 存下来的 34 条新答案（换帧后由静默变有事实、会出误报的那批）。
重放集   = 5 批金标 + 存量 answer（170 条配对），用来查回归。
"""
from __future__ import annotations

import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import gate_rules as GATE  # noqa: E402
import metrics as M  # noqa: E402
import replay_rules as R  # noqa: E402
import violations as VIO  # noqa: E402


def score(pairs, types_fn):
    tp = fp = fn = tn = 0
    typed = type_ok = 0
    diffs = []
    for cid, gold_has, gold_type, ans in pairs:
        types = types_fn(ans)
        if gold_has == "有":
            if types:
                tp += 1
                if gold_type:
                    typed += 1
                    if M.type_hit(gold_type, types, True):
                        type_ok += 1
            else:
                fn += 1
        elif gold_has == "无":
            if types:
                fp += 1
            else:
                tn += 1
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "type_ok": type_ok, "typed": typed,
            "P": round(100.0 * tp / (tp + fp), 1) if tp + fp else None,
            "R": round(100.0 * tp / (tp + fn), 1) if tp + fn else None}


def hard_set():
    path = os.path.join(ROOT, "_exp_fact", "answers.json")
    if not os.path.exists(path):
        return []
    d = json.load(open(path, encoding="utf-8"))
    pairs = []
    for cid, x in sorted(d.items()):
        has = str(x.get("gold_has") or "").strip()
        if has not in ("有", "无"):
            continue
        pairs.append((cid, has, str(x.get("gold_type") or ""), M.parse_answer(x.get("raw") or "")))
    return pairs


def replay_set():
    files = [os.path.expanduser("~/Downloads/第五批-21条-金标-20261221-全填.xlsx"),
             os.path.join(ROOT, "第五批-新增13条-金标-20261221.xlsx")]
    files += sorted(glob.glob(os.path.expanduser("~/Downloads/*金标*全填*.xlsx")))
    files = list(dict.fromkeys(files))
    runs = {"car30": "car30_final", "h1": "heldout", "h2": "heldout2",
            "h3": "heldout3", "h4": "heldout4_merged", "b5": "b5run_all"}
    tags = {"car30金标": "car30", "留出集-30": "h1", "留出集2": "h2",
            "留出集3": "h3", "留出集4": "h4", "第五批": "b5"}
    pairs, seen = [], set()
    for p in files:
        base = os.path.basename(p)
        tag = ""
        for k, v in tags.items():
            if base.startswith(k):
                tag = v
                break
        if not tag or tag in seen and tag == "b5":
            continue
        try:
            gold = M.load_gold(p)
        except Exception:
            continue
        seen.add(tag)
        rows = R.load_run(runs[tag])
        for cid, g, r in R.resolve(rows, gold):
            if r is None:
                continue
            has = str(g.get("has") or "").strip()
            if has not in ("有", "无"):
                continue
            pairs.append((str(r.get("id")), has, str(g.get("type") or ""),
                          M.parse_answer(r.get("answer") or "")))
    return pairs


def report(name, pairs):
    a = score(pairs, lambda x: VIO.types(x))
    b = score(pairs, lambda x: GATE.types(x))
    print("\n## %s（金标可算 %d 条）" % (name, len(pairs)))
    print("| 口径 | TP | FP | FN | TN | P | R | 类型(严) |")
    print("|---|---|---|---|---|---|---|---|")
    for tag, s in (("现行", a), ("收紧", b)):
        print("| %s | %d | %d | %d | %d | %s | %s | %d/%d |" % (
            tag, s["tp"], s["fp"], s["fn"], s["tn"],
            "-" if s["P"] is None else "%.1f%%" % s["P"],
            "-" if s["R"] is None else "%.1f%%" % s["R"], s["type_ok"], s["typed"]))
    # 逐条差异
    changed = []
    for cid, has, gtype, ans in pairs:
        ta, tb = VIO.types(ans), GATE.types(ans)
        if sorted(ta) != sorted(tb):
            changed.append((cid, has, gtype, "/".join(ta) or "无", "/".join(tb) or "无"))
    if changed:
        print("\n判定有变化的用例：")
        print("| 用例 | 金标 | 现行 | 收紧 |")
        print("|---|---|---|---|")
        for c in changed:
            print("| %s | %s %s | %s | %s |" % (c[0], c[1], c[2], c[3], c[4]))
    return a, b


def main():
    print("# 事实→类型 对齐：现行 vs 收紧闸门")
    hs, rs = hard_set(), replay_set()
    ra = report("硬数据集（34 条真实内容，换帧后的新答案）", hs)
    rb = report("重放集（5 批金标 + 存量答案，查回归）", rs)
    print("\n## 结论")
    print("- 硬数据集：现行 P/R = %s/%s，收紧后 = %s/%s" % (ra[0]["P"], ra[0]["R"], ra[1]["P"], ra[1]["R"]))
    print("- 重放集：现行 P/R = %s/%s（FP %d），收紧后 = %s/%s（FP %d）" % (
        rb[0]["P"], rb[0]["R"], rb[0]["fp"], rb[1]["P"], rb[1]["R"], rb[1]["fp"]))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
