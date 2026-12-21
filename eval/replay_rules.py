# -*- coding: utf-8 -*-
"""规则层离线重放：拿存量 answer 重跑 violations.extract，比"改规则前/后"。

改 violations.py 只是改映射，不用花 token 重跑模型；但必须证明"改了之后
金标上没变差"。流程：

  1. 改规则前存基线：python eval/replay_rules.py --save-baseline 规则层-基线.json
  2. 改 violations.py
  3. 比：            python eval/replay_rules.py --baseline 规则层-基线.json

金标与 results 目录自动配对：金标表"用例"列各批写法不一（有的填 id、有的只填
序号），所以按 metrics.py 同一套匹配（标题优先 → id 变体）解析后再算配对率，
取解析成功最多的那个 results 目录。
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RESULTS = os.path.join(HERE, "results")
sys.path.insert(0, HERE)

import metrics as M  # noqa: E402
import violations as VIO  # noqa: E402


def run_names():
    out = []
    for d in sorted(os.listdir(RESULTS)):
        p = os.path.join(RESULTS, d)
        if not os.path.isdir(p):
            continue
        if os.path.exists(os.path.join(p, "results.jsonl")):
            out.append(d)
            continue
        for f in os.listdir(p):
            if not f.endswith(".json"):
                continue
            try:
                x = json.load(open(os.path.join(p, f), encoding="utf-8"))
            except Exception:
                continue
            if isinstance(x, list) and any(isinstance(y, dict) and "answer" in y for y in x[:5]):
                out.append(d)
                break
    return out


def load_run(name):
    base = os.path.join(RESULTS, name)
    p = os.path.join(base, "results.jsonl")
    if os.path.exists(p):
        rows = [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
    else:
        rows = []
        for f in sorted(os.listdir(base)):
            if not f.endswith(".json"):
                continue
            try:
                x = json.load(open(os.path.join(base, f), encoding="utf-8"))
            except Exception:
                continue
            if isinstance(x, list) and any(isinstance(y, dict) and "answer" in y for y in x[:5]):
                rows = x
                break
    return M.ok_rows(rows)


def resolve(rows, gold):
    """金标条目 → results 行；标题优先、id 变体兜底，一条行只配一次。"""
    by_id, by_title = M._index_rows(rows)
    used, pairs = set(), []
    for cid, g in gold.items():
        if g.get("has") not in ("有", "无"):
            continue
        r = M._match_row(by_id, by_title, cid, g.get("title"))
        if r is None or id(r) in used:
            pairs.append((cid, g, None))
            continue
        used.add(id(r))
        pairs.append((cid, g, r))
    return pairs


def best_run(gold, names):
    best, best_n, best_rows, best_pairs = None, 0, [], []
    for name in names:
        rows = load_run(name)
        pairs = resolve(rows, gold)
        n = sum(1 for _, _, r in pairs if r is not None)
        if n > best_n:
            best, best_n, best_rows, best_pairs = name, n, rows, pairs
    return best, best_n, best_rows, best_pairs


def score(pairs, types_of, baseline=None, strict=False):
    tp = fp = fn = tn = 0
    typed = type_ok = 0
    miss, changed, unmatched = [], [], 0
    for cid, g, r in pairs:
        if r is None:
            unmatched += 1
            continue
        types = types_of(r)
        if baseline is not None:
            old = baseline.get(str(r.get("id")) or cid)
            if old is not None and sorted(old) != sorted(types):
                changed.append((cid, "/".join(old) or "-", "/".join(types) or "-"))
        has = g.get("has")
        if has == "有":
            if types:
                tp += 1
                if g.get("type"):
                    typed += 1
                    if M.type_hit(g["type"], types, strict):
                        type_ok += 1
                    else:
                        miss.append((cid, g["type"], "/".join(types)))
            else:
                fn += 1
        else:
            if types:
                fp += 1
            else:
                tn += 1
    pos, pred = tp + fn, tp + fp
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": round(100.0 * tp / pred, 1) if pred else None,
            "recall": round(100.0 * tp / pos, 1) if pos else None,
            "typed": typed, "type_ok": type_ok,
            "type_acc": round(100.0 * type_ok / typed, 1) if typed else None,
            "miss": miss, "changed": changed, "unmatched": unmatched}


def fmt(s):
    return "TP%d FP%d FN%d | P %s R %s | 类型 %d/%d %s" % (
        s["tp"], s["fp"], s["fn"], M._pct(s["precision"]), M._pct(s["recall"]),
        s["type_ok"], s["typed"], M._pct(s["type_acc"]))


def split_spec(spec):
    """支持 "x.xlsx" 与 "x.xlsx:results目录名"；Windows 路径本身带冒号，先判存在。"""
    if os.path.exists(spec):
        return spec, ""
    head, _, tail = spec.rpartition(":")
    if head and os.path.exists(head):
        return head, tail
    return spec, ""


def cur_types(r):
    return VIO.types(M.parse_answer(r.get("answer") or ""))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--gold", action="append", default=[],
                    help="xlsx 或 xlsx:results目录名；默认自动找 Downloads 下金标")
    ap.add_argument("--gold-dir", default=os.path.expanduser("~/Downloads"))
    ap.add_argument("--save-baseline", default="", help="把当前抽取结果存成基线 json")
    ap.add_argument("--baseline", default="", help="和基线 json 比")
    ap.add_argument("--out", default="", help="markdown 输出路径")
    ap.add_argument("--strict", action="store_true", help="类型严口径（字面一致）")
    args = ap.parse_args(argv)

    specs = sorted(glob.glob(os.path.join(args.gold_dir, "*金标*全填*.xlsx")))
    if args.gold:  # 显式配对优先，同名批次自动项让位
        forced_names = {os.path.basename(split_spec(os.path.expanduser(s))[0]) for s in args.gold}
        specs = args.gold + [s for s in specs if os.path.basename(s) not in forced_names]
    if not specs:
        print("没找到金标 xlsx，用 --gold 指定")
        return 2
    names = run_names()
    baseline = json.load(open(args.baseline, encoding="utf-8")) if args.baseline else None
    save = {}

    L = ["# 规则层离线重放", ""]
    if baseline is not None:
        L += ["> old = 基线快照（改规则前），new = 现在重新抽。", ""]
    L += ["| 金标批次 | results | 配对 | old | new |", "|---|---|---|---|---|"]
    agg_old = {"tp": 0, "fp": 0, "fn": 0, "type_ok": 0, "typed": 0}
    agg_new = dict(agg_old)
    change_rows = []
    for spec in specs:
        path, forced = split_spec(os.path.expanduser(spec))
        try:
            gold = M.load_gold(path)
        except Exception as e:
            print("读不了 %s：%s" % (os.path.basename(path), e))
            continue
        if forced:
            run = forced
            rows = load_run(run)
            pairs = resolve(rows, gold)
            n = sum(1 for _, _, r in pairs if r is not None)
        else:
            run, n, rows, pairs = best_run(gold, names)
        if not run or not n:
            print("跳过 %s：配不到 results 目录" % os.path.basename(path))
            continue
        new = score(pairs, cur_types, strict=args.strict)
        if baseline is not None:
            old = score(pairs, lambda r: baseline.get(str(r.get("id")) or "", []), baseline, strict=args.strict)
            for k in agg_old:
                agg_old[k] += old[k]
            for cid, g, r in pairs:
                if r is None:
                    continue
                b = baseline.get(str(r.get("id")))
                cur = cur_types(r)
                if b is not None and sorted(b) != sorted(cur):
                    new["changed"].append((cid, "/".join(b) or "-", "/".join(cur) or "-"))
        for k in agg_new:
            agg_new[k] += new[k]
        for cid, g, r in pairs:
            if r is not None:
                save[str(r.get("id"))] = cur_types(r)
        if baseline is not None:
            L.append("| %s | %s | %d/%d | %s | %s |" % (
                os.path.basename(path)[:26], run, n, len(gold), fmt(old), fmt(new)))
        else:
            L.append("| %s | %s | %d/%d | %s | %s |" % (
                os.path.basename(path)[:26], run, n, len(gold), "-", fmt(new)))
        if new["miss"]:
            L.append("| ↳ new 类型错 | | | | %s |" %
                     "；".join("%s 人工%s→系统%s" % m for m in new["miss"]))
        if baseline is not None and new["changed"]:
            change_rows += [(os.path.basename(path)[:14],) + c for c in new["changed"]]

    def agg(a):
        tp, fp, fn = a["tp"], a["fp"], a["fn"]
        pos, pred = tp + fn, tp + fp
        return "TP%d FP%d FN%d | P %s R %s | 类型 %d/%d %s" % (
            tp, fp, fn,
            M._pct(round(100.0 * tp / pred, 1) if pred else None),
            M._pct(round(100.0 * tp / pos, 1) if pos else None),
            a["type_ok"], a["typed"],
            M._pct(round(100.0 * a["type_ok"] / a["typed"], 1) if a["typed"] else None))

    L += ["", "## 合计", "", "| 口径 | 结果 |", "|---|---|"]
    if baseline is not None:
        L.append("| old（改规则前） | %s |" % agg(agg_old))
    L.append("| new（当前规则） | %s |" % agg(agg_new))
    if change_rows:
        L += ["", "## 判定发生变化的用例（%d 条）" % len(change_rows), "",
              "| 批次 | 用例 | old | new |", "|---|---|---|---|"]
        seen = set()
        for row in change_rows:
            if row[1] in seen:
                continue
            seen.add(row[1])
            L.append("| %s | %s | %s | %s |" % row)
    md = "\n".join(L)
    print(md)
    if args.out:
        open(args.out, "w", encoding="utf-8").write(md + "\n")
        print("\n已写 " + args.out)
    if args.save_baseline:
        json.dump(save, open(args.save_baseline, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("基线已存 %s（%d 条）" % (args.save_baseline, len(save)))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
