# -*- coding: utf-8 -*-
"""锁死跨批次回归集：把金标切成「开发池 / 测试池」，写入 json 并记下基线。

为什么必须锁：现在所有提升都是 in-sample 重放（170 条边看边改），改完说不清是真变好还是数据漂。
切法：前四批金标 = 开发池（可以看着调）；第五批真实内容（抖音 21 + 新增 13）= 测试池（只看不改）。
测试池里有 18 条有明确「有/无」标注，其余未标/看不清不参与 P/R，但仍进沉默率统计。

用法：
  python eval/make_regression_split.py            # 首次生成（会覆盖基线！）
  python eval/make_regression_split.py --force    # 确认要重锁基线
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import metrics as M  # noqa: E402
import replay_rules as R  # noqa: E402
import violations as VIO  # noqa: E402

OUT_JSON = os.path.join(ROOT, "回归集-20261221.json")
OUT_MD = os.path.join(ROOT, "回归集-20261221.md")

# 批次 → (金标文件, results 目录)；开发池在前，测试池在后
BATCHES = [
    ("car30", "开发池", os.path.expanduser("~/Downloads/car30金标-实时配置12帧-20261220-全填.xlsx"), "car30_final"),
    ("留出集1", "开发池", os.path.expanduser("~/Downloads/留出集-30条-金标-20261220-全填.xlsx"), "heldout"),
    ("留出集2", "开发池", os.path.expanduser("~/Downloads/留出集2-40条-金标-20261220-全填.xlsx"), "heldout2"),
    ("留出集3", "开发池", os.path.expanduser("~/Downloads/留出集3-40条-金标-20261221-全填.xlsx"), "heldout3"),
    ("留出集4", "开发池", os.path.expanduser("~/Downloads/留出集4-32条-金标-20261221-全填.xlsx"), "heldout4_merged"),
    ("第五批抖音21", "测试池", os.path.expanduser("~/Downloads/第五批-21条-金标-20261221-全填.xlsx"), "b5run_all"),
    ("第五批新增13", "测试池", os.path.join(ROOT, "第五批-新增13条-金标-20261221.xlsx"), "b5xrun"),
]


def collect():
    rows = []
    for batch, pool, gold_path, run in BATCHES:
        if not os.path.exists(gold_path):
            print("跳过 %s：金标不在 %s" % (batch, gold_path))
            continue
        try:
            gold = M.load_gold(gold_path)
        except Exception as e:
            print("跳过 %s：%s" % (batch, e))
            continue
        run_rows = R.load_run(run)
        # 注意：不能直接用 R.resolve——它会跳过「未标注」的金标条目，
        # 而测试池里第五批新增13 那 13 条本来就是空标注，要保留进池（只算沉默率）。
        by_id, by_title = M._index_rows(run_rows)
        used = set()
        for cid, g in gold.items():
            r = M._match_row(by_id, by_title, cid, g.get("title"))
            if r is None or id(r) in used:
                continue
            used.add(id(r))
            rows.append({"batch": batch, "pool": pool, "run": run, "id": str(r.get("id")),
                         "title": str(r.get("title") or ""),
                         "gold_has": str(g.get("has") or "").strip(),
                         "gold_type": str(g.get("type") or "").strip()})
        print("%s（%s）：配对 %d" % (batch, pool, sum(1 for x in rows if x["batch"] == batch)))
    return rows


def metrics_of(rows, pool):
    sub = [x for x in rows if x["pool"] == pool]
    tp = fp = fn = tn = 0
    typed = type_ok = 0
    judged = silent = labeled = 0
    for x in sub:
        ans = x["_answer"]
        types = VIO.types(ans)
        judged += 1 if types else 0
        facts = ans.get("facts") or []
        wl = (ans.get("geometry") or {}).get("wheel_line") or []
        silent += 1 if (not facts and not wl) else 0
        has = x["gold_has"]
        if has not in ("有", "无"):
            continue
        labeled += 1
        if has == "有":
            if types:
                tp += 1
                if x["gold_type"]:
                    typed += 1
                    type_ok += 1 if M.type_hit(x["gold_type"], types, True) else 0
            else:
                fn += 1
        else:
            if types:
                fp += 1
            else:
                tn += 1
    pos, pred = tp + fn, tp + fp
    return {"n": len(sub), "labeled": labeled, "judged": judged, "silent": silent,
            "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "P": round(100.0 * tp / pred, 1) if pred else None,
            "R": round(100.0 * tp / pos, 1) if pos else None,
            "type_ok": type_ok, "typed": typed,
            "type_acc": round(100.0 * type_ok / typed, 1) if typed else None}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args(argv)
    if os.path.exists(OUT_JSON) and not args.force:
        print("回归集已存在（%s），要重锁基线加 --force" % OUT_JSON)
        return 2
    rows = collect()
    # 把答案挂上（后续比较用同一个答案，只比规则/链路）
    by_run = {}
    for x in rows:
        if x["run"] not in by_run:
            by_run[x["run"]] = {str(r.get("id")): r for r in R.load_run(x["run"])}
        r = by_run[x["run"]].get(x["id"])
        x["_answer"] = M.parse_answer((r or {}).get("answer") or "")
    data = {"created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "note": "锁死口径：开发池可看可调；测试池只看不调，改策略必须两池都报。",
            "pools": {p: metrics_of(rows, p) for p in ("开发池", "测试池")},
            "cases": [{k: v for k, v in x.items() if not k.startswith("_")} for x in rows]}
    blob = json.dumps(data, ensure_ascii=False, sort_keys=True).encode("utf-8")
    data["sha256"] = hashlib.sha256(blob).hexdigest()[:16]
    json.dump(data, open(OUT_JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    L = ["# 跨批次回归集（2026-12-21 锁定）", "",
         "> 开发池：前四批金标（可以看着调参）；测试池：第五批真实内容（**只看不调**）。",
         "> 每次改策略必须两池都报；测试池变差就是回退。",
         "> 指纹 `%s`（改动本文件即失效）。" % data["sha256"], "",
         "| 池 | 条数 | 有标注 | 判有 | 沉默 | TP | FP | FN | TN | P | R | 类型(严) |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for pool in ("开发池", "测试池"):
        s = data["pools"][pool]
        L.append("| %s | %d | %d | %d | %d | %d | %d | %d | %d | %s | %s | %d/%d |" % (
            pool, s["n"], s["labeled"], s["judged"], s["silent"], s["tp"], s["fp"], s["fn"], s["tn"],
            "-" if s["P"] is None else "%.1f%%" % s["P"],
            "-" if s["R"] is None else "%.1f%%" % s["R"],
            s["type_ok"], s["typed"]))
    L += ["", "## 用例清单", "", "| 池 | 批次 | 用例 | 金标 | 类型 |", "|---|---|---|---|---|"]
    for x in rows:
        L.append("| %s | %s | %s | %s | %s |" % (x["pool"], x["batch"], x["id"],
                                                x["gold_has"] or "未标", x["gold_type"] or "-"))
    open(OUT_MD, "w", encoding="utf-8").write("\n".join(L) + "\n")
    for pool in ("开发池", "测试池"):
        s = data["pools"][pool]
        print("%s：%d 条（有标注 %d）｜TP %d FP %d FN %d｜P %s R %s" % (
            pool, s["n"], s["labeled"], s["tp"], s["fp"], s["fn"], s["P"], s["R"]))
    print("已写 %s / %s" % (os.path.basename(OUT_JSON), os.path.basename(OUT_MD)))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
