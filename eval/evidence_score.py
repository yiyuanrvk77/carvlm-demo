# -*- coding: utf-8 -*-
"""证据召回三列的评分：读标注页导出的 cite JSON，算车标/行为/可引用性三个指标。

标注页（build_evidence.py 生成）导出的是  {用例id: {brand_truth, brand_ok, act, act_type, cite, note, evidence}}。
这个脚本把它和存量 results（拿系统自己的 facts/wheel_line）对上，输出：

  1. 车标召回：画面能认定品牌（理想/他牌）时，模型认得对不对；
  2. 行为召回：人工判「有行为」时，模型有没有把行为描述出来（facts 非空），
     以及沉默（什么都没抽到）里有多少是有人工行为的；
  3. 可引用性：模型给的证据能不能支撑结论（对/部分/错）。

用法：
  python eval/evidence_score.py --cite cite-证据召回-205条.json --runs b5run_all,b5xrun,b3run,importrun,import123
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import metrics as M  # noqa: E402


def load_rows(runs):
    rows = {}
    for run in [x for x in runs.split(",") if x]:
        try:
            for r in M.ok_rows(M.load_rows(run)):
                rows.setdefault(str(r.get("id")), r)
        except Exception as e:
            print("跳过 %s：%s" % (run, e))
    return rows


def has_facts(row):
    a = M.parse_answer(row.get("answer") or "")
    return bool(a.get("facts"))


def score(cite, rows):
    brand_n = brand_ok = 0
    abstain_n = abstain_ok = 0
    act_pos = act_described = 0
    silent = silent_with_act = 0
    cite_n = collections.Counter()
    unmatched = 0
    for cid, d in cite.items():
        r = rows.get(str(cid))
        if r is None:
            unmatched += 1
            continue
        truth = d.get("brand_truth") or ""
        if truth in ("理想", "他牌"):
            brand_n += 1
            brand_ok += 1 if d.get("brand_ok") == "对" else 0
        elif truth in ("看不清", "遮挡或糊"):
            abstain_n += 1
            abstain_ok += 1 if d.get("brand_ok") == "对" else 0
        act = d.get("act") or ""
        described = has_facts(r)
        if not described:
            silent += 1
            if act == "有":
                silent_with_act += 1
        if act == "有":
            act_pos += 1
            act_described += 1 if described else 0
        if d.get("cite"):
            cite_n[d["cite"]] += 1
    total = len([1 for cid in cite if str(cid) in rows])
    return {"n": total, "unmatched": unmatched,
            "brand_n": brand_n, "brand_ok": brand_ok,
            "brand_rate": round(100.0 * brand_ok / brand_n, 1) if brand_n else None,
            "abstain_n": abstain_n, "abstain_ok": abstain_ok,
            "abstain_rate": round(100.0 * abstain_ok / abstain_n, 1) if abstain_n else None,
            "act_pos": act_pos, "act_described": act_described,
            "act_rate": round(100.0 * act_described / act_pos, 1) if act_pos else None,
            "silent": silent,
            "silent_rate": round(100.0 * silent / total, 1) if total else None,
            "silent_with_act": silent_with_act,
            "cite": dict(cite_n),
            "cite_rate": round(100.0 * cite_n.get("对", 0) / sum(cite_n.values()), 1) if cite_n else None}


def render(s):
    L = ["# 证据召回三列评分", "",
         "- 已标用例：%d 条（其中 %d 条在 results 里找不到，已跳过）" % (s["n"], s["unmatched"]),
         "", "| 指标 | 数值 | 说明 |", "|---|---|---|",
         "| 车标召回 | %s（%d/%d） | 画面能认定品牌（理想/他牌）时模型认对的比例 |" % (
             M._pct(s["brand_rate"]), s["brand_ok"], s["brand_n"]),
         "| 车标合理弃权 | %s（%d/%d） | 画面看不清/遮挡时模型写 unknown 的比例 |" % (
             M._pct(s["abstain_rate"]), s["abstain_ok"], s["abstain_n"]),
         "| 行为召回 | %s（%d/%d） | 人工判「有行为」时模型写出了 facts 的比例 |" % (
             M._pct(s["act_rate"]), s["act_described"], s["act_pos"]),
         "| 沉默率 | %s（%d/%d） | 模型 facts 为空的比例（分母=已标且能对上） |" % (
             M._pct(s["silent_rate"]), s["silent"], s["n"]),
         "| 沉默但人工有行为 | %d 条 | 这是召回真正的漏点 |" % s["silent_with_act"],
         "| 可引用性（对） | %s | 模型给出证据且能支撑结论的比例 |" % M._pct(s["cite_rate"]),
         "", "可引用性分布：%s" % "，".join("%s %d" % (k, v) for k, v in sorted(s["cite"].items()))]
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--cite", action="append", required=True,
                    help="标注页导出的 cite-*.json，可多次（分批标注时合并）")
    ap.add_argument("--save-merged", default="", help="把合并后的非空标注另存为这个路径")
    ap.add_argument("--runs", default="b5run_all,b5xrun,b3run,importrun,import123")
    ap.add_argument("--out", default="", help="markdown 输出路径")
    args = ap.parse_args(argv)
    cite = {}
    for path in args.cite:
        d = json.load(open(path, encoding="utf-8"))
        for cid, v in d.items():
            merged = cite.setdefault(str(cid), {})
            for k, val in v.items():
                if str(val or "").strip():
                    merged[k] = val
    # 只保留真正标过的（任何一列非空）
    cite = {k: v for k, v in cite.items()
            if any(str(v.get(f) or "").strip() for f in
                   ("brand_truth", "brand_ok", "act", "cite", "note", "act_type"))}
    if args.save_merged:
        json.dump(cite, open(args.save_merged, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("合并后非空标注 %d 条，已存 %s" % (len(cite), args.save_merged))
    rows = load_rows(args.runs)
    s = score(cite, rows)
    md = render(s)
    print(md)
    if args.out:
        open(args.out, "w", encoding="utf-8").write(md + "\n")
        print("\n已写 " + args.out)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
