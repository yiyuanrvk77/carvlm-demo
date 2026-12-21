# -*- coding: utf-8 -*-
"""跑锁死的回归集：开发池 + 测试池，和锁定基线比，测试池变差就报回退。

以后每次改策略（规则/取帧/提示词）都跑这一条：
  python eval/eval_split.py                          # 用锁定答案复算规则层
  python eval/eval_split.py --override b5run_all=eval/results/xxx --override b5xrun=...
                                                     # 用新跑批的结果替换某一批的答案

退出码：0 正常；2 测试池相对基线有回退（P 掉 / FP 涨 / FN 涨）。
"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import metrics as M  # noqa: E402
import replay_rules as R  # noqa: E402
import violations as VIO  # noqa: E402

# v2 = 叠加标注裁决修正后的口径（v1 存档不动，--split 可显式指回）
SPLIT = os.path.join(ROOT, "回归集-20261221-v2.json")


def rows_of(run):
    """支持三种写法：eval/results 下的批名、results.jsonl 路径、目录（取 jsonl）。

    car30_final 这种老目录只有 car30.json，走 R.load_run 的 json 兼容分支。
    """
    if not run:
        return {}
    if os.path.isdir(run) or run.endswith(".jsonl"):
        p = run
        if os.path.isdir(p):
            p = os.path.join(p, "results.jsonl")
        rows = M.ok_rows(M.load_rows(p))
    else:
        rows = R.load_run(run)
    return {str(r.get("id")): r for r in rows}


def evaluate(cases, overrides):
    cache = {}
    got = []
    for c in cases:
        run = overrides.get(c["run"], c["run"])
        if run not in cache:
            cache[run] = rows_of(run)
        r = cache[run].get(str(c["id"]))
        ans = M.parse_answer((r or {}).get("answer") or "")
        types = VIO.types(ans)
        facts = ans.get("facts") or []
        wl = (ans.get("geometry") or {}).get("wheel_line") or []
        got.append({"case": c, "types": types, "silent": not facts and not wl,
                    "missing": r is None, "tokens": (r or {}).get("total_tokens") if r else None})
    return got


def metrics(got, pool):
    sub = [g for g in got if g["case"]["pool"] == pool]
    tp = fp = fn = tn = typed = type_ok = silent = judged = labeled = 0
    for g in sub:
        t = g["types"]
        judged += 1 if t else 0
        silent += 1 if g["silent"] else 0
        has = g["case"]["gold_has"]
        if has not in ("有", "无"):
            continue
        labeled += 1
        if has == "有":
            if t:
                tp += 1
                if g["case"]["gold_type"]:
                    typed += 1
                    type_ok += 1 if M.type_hit(g["case"]["gold_type"], t, True) else 0
            else:
                fn += 1
        else:
            if t:
                fp += 1
            else:
                tn += 1
    pos, pred = tp + fn, tp + fp
    return {"n": len(sub), "labeled": labeled, "judged": judged, "silent": silent,
            "tp": tp, "fp": fp, "fn": fn, "tn": tn, "typed": typed, "type_ok": type_ok,
            "P": round(100.0 * tp / pred, 1) if pred else None,
            "R": round(100.0 * tp / pos, 1) if pos else None,
            "type_acc": round(100.0 * type_ok / typed, 1) if typed else None}


def cmp(base, cur):
    out = []
    for k, label in (("P", "P"), ("R", "R"), ("fp", "FP"), ("fn", "FN"), ("tp", "TP"), ("silent", "沉默")):
        b, c = base.get(k), cur.get(k)
        if b is None or c is None:
            continue
        d = round(c - b, 1)
        mark = ""
        if k in ("P", "R", "tp") and d < 0:
            mark = " ⚠️"
        if k in ("fp", "fn", "silent") and d > 0:
            mark = " ⚠️"
        out.append("%s %s→%s%s" % (label, b, c, mark))
    return "；".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default=SPLIT)
    ap.add_argument("--override", action="append", default=[],
                    help="批名=结果目录或 results.jsonl，可多个")
    args = ap.parse_args(argv)
    if not os.path.exists(args.split):
        print("没有回归集：先跑 python eval/make_regression_split.py")
        return 2
    data = json.load(open(args.split, encoding="utf-8"))
    overrides = {}
    for spec in args.override:
        k, _, v = spec.partition("=")
        if k and v:
            overrides[k] = v
    cases = data["cases"]
    # 叠加「标注裁决」形成的金标修正（有就叠加，没有就用锁定金标）
    gold_fix = os.path.join(ROOT, "金标修正-20261221.json")
    n_fix = 0
    if os.path.exists(gold_fix):
        try:
            fixes = (json.load(open(gold_fix, encoding="utf-8")) or {}).get("cases") or {}
        except Exception:
            fixes = {}
        for c in cases:
            f = fixes.get(str(c["id"]))
            if f:
                c["gold_has"] = f.get("has") or ""
                c["gold_type"] = f.get("type") or ""
                n_fix += 1
    got = evaluate(cases, overrides)
    print("# 回归集评测（指纹 %s）" % data.get("sha256"))
    if n_fix:
        print("> 已叠加标注裁决的金标修正 %d 条（金标修正-20261221.json）" % n_fix)
    if overrides:
        print("> 覆盖：%s" % ", ".join("%s→%s" % kv for kv in overrides.items()))
    print("")
    print("| 池 | 条数 | 有标注 | 沉默 | TP | FP | FN | TN | P | R | 类型(严) | 相对基线 |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    bad = False
    for pool in ("开发池", "测试池"):
        cur = metrics(got, pool)
        base = (data.get("pools") or {}).get(pool) or {}
        line = "| %s | %d | %d | %d | %d | %d | %d | %d | %s | %s | %d/%d | %s |" % (
            pool, cur["n"], cur["labeled"], cur["silent"], cur["tp"], cur["fp"], cur["fn"], cur["tn"],
            "-" if cur["P"] is None else "%.1f%%" % cur["P"],
            "-" if cur["R"] is None else "%.1f%%" % cur["R"],
            cur["type_ok"], cur["typed"], cmp(base, cur) or "-")
        print(line)
        if pool == "测试池" and "⚠️" in (cmp(base, cur) or ""):
            bad = True
    missing = [g["case"]["id"] for g in got if g["missing"]]
    if missing:
        print("\n⚠️ 这些用例在结果里找不到（共 %d）：%s" % (len(missing), "，".join(missing[:10])))
    if bad:
        print("\n**结论：测试池相对基线回退，不要合入。**")
        return 2
    print("\n结论：测试池无回退。")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
