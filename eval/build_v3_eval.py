# -*- coding: utf-8 -*-
"""汇总 v3 三跑判定 + 无条件摘要结果。

输入：_exp_v3_* 下的 results.jsonl。判定行和摘要行可能来自不同补跑，
因此按用例分别挑选：
  - 有 >=3 跑 whole_vote/run_types 的判定行；
  - 摘要校验通过的行；
再合并成一条。输出 jsonl + md，明确区分：
  1) 判定 P/R（三跑多数票，当前冻结规则）
  2) 摘要槽位完整率/合法率（不是信息要素召回；后者按 covered/partial/missing/wrong 人工标，hallucination 单列）
"""
from __future__ import annotations

import glob
import json
import os
import statistics
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import eval_policy as EP  # noqa: E402
import violations as VIO  # noqa: E402

LABELS = os.path.join(ROOT, "证据召回-标注-总表-20261221.json")
OUT_JSONL = os.path.join(ROOT, "_exp_v3_all.jsonl")
OUT_MD = os.path.join(ROOT, "评估-v3-三跑与摘要-20261222.md")
HUMAN_UNIDENTIFIABLE = {"b5-16","b5-19","b5-38","b5-41","b5-48","b3-010","b3-018","b3-035"}


def load_candidates():
    by_id = {}
    for d in sorted(glob.glob(os.path.join(ROOT, "_exp_v3_*"))):
        p = os.path.join(d, "results.jsonl")
        if not os.path.isfile(p):
            continue
        for line in open(p, encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except Exception:
                continue
            by_id.setdefault(str(r.get("id")), []).append(r)
    return by_id


def runs_of(r):
    wv = r.get("whole_vote") or {}
    return int(wv.get("runs") or 0)


def pick_rows(by_id):
    chosen = {}
    for cid, rs in by_id.items():
        decisions = [r for r in rs if runs_of(r) >= EP.MIN_RUNS and len(r.get("run_types") or []) >= EP.MIN_RUNS]
        summaries = [r for r in rs if isinstance(r.get("summary"), dict)
                     and not (r["summary"].get("validation_errors") or [])
                     and r["summary"].get("human_summary")]
        if not decisions:
            continue
        d = sorted(decisions, key=lambda r: (runs_of(r), r.get("summary_tokens") or 0), reverse=True)[0]
        d = dict(d)
        if not (d.get("summary") and not (d["summary"].get("validation_errors") or [])):
            if summaries:
                s = sorted(summaries, key=lambda r: (runs_of(r), r["summary"].get("tokens") or 0), reverse=True)[0]
                d["summary"] = s["summary"]
                d["summary_tokens"] = s.get("summary_tokens") or s["summary"].get("tokens") or 0
        chosen[cid] = d
    return chosen


def main():
    labels = json.load(open(LABELS, encoding="utf-8"))
    want = [cid for cid, v in labels.items()
            if v.get("decision") != "unclear" and str(v.get("act") or "") in ("有", "无")]
    rows = pick_rows(load_candidates())
    missing = [cid for cid in want if cid not in rows]
    if missing:
        print("缺少三跑判定结果：", ", ".join(missing), file=sys.stderr)
        return 2
    chosen = [rows[cid] for cid in want]
    EP.assert_three_run_majority(rows, want, context="v3 判定 P/R")

    tp = fp = fn = tn = 0
    fn_ids, fp_ids = [], []
    summary_ok = summary_with_human = 0
    summary_missing_slots = Counter()
    routes = Counter()
    presence_votes = Counter()
    exact_same = 0
    case_lines = []
    summary_tokens = []
    for cid in want:
        r = rows[cid]
        answers = r.get("run_answers_all") or []
        per = [[v.get("type") for v in VIO.extract(a, strict_segments=True, target_brand=VIO.TARGET_BRAND)] for a in answers] if answers else (r.get("run_types") or [])
        r["run_types"] = per
        types = EP.majority_types(per)
        act = str(labels[cid].get("act"))
        sh = bool(types)
        if act == "有":
            if sh: tp += 1
            else: fn += 1; fn_ids.append(cid)
        else:
            if sh: fp += 1; fp_ids.append(cid)
            else: tn += 1
        pv = sum(1 for x in per if x)
        presence_votes[pv] += 1
        if len({bool(x) for x in per}) == 1:
            exact_same += 1
        s = EP.normalize_summary_packet(dict(r.get("summary") or {}))
        s["validation_errors"] = EP.validate_summary_packet(s, human=True)
        r["summary"] = s
        errs = s.get("validation_errors") or []
        if not errs and s.get("human_summary"):
            summary_ok += 1
            summary_with_human += 1
        for k in EP.SUMMARY_SLOTS:
            if not (s.get("slots") or {}).get(k):
                summary_missing_slots[k] += 1
        routes[str(r.get("frame_route") or "")] += 1
        summary_tokens.append(int(r.get("summary_tokens") or s.get("tokens") or 0))
        case_lines.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
            cid, act + ("·" + str(labels[cid].get("act_type") or "") if labels[cid].get("act_type") else ""),
            "/".join(types) or "无", "TP" if (act == "有" and sh) else ("FN" if act == "有" else ("FP" if sh else "TN")),
            "3跑" if runs_of(r) >= 3 else str(runs_of(r)), "通过" if not errs else "失败",
            s.get("frame_source") or "-", "是" if s.get("human_summary") else "否"))

    eligible_fn = [cid for cid in fn_ids if cid not in HUMAN_UNIDENTIFIABLE]
    P = round(100.0 * tp / (tp + fp), 1) if tp + fp else None
    R = round(100.0 * tp / (tp + fn), 1) if tp + fn else None
    R_elig = round(100.0 * tp / (tp + len(eligible_fn)), 1) if tp + len(eligible_fn) else None
    typed = [(cid, EP.majority_types(rows[cid].get("run_types") or [])) for cid in want
             if str(labels[cid].get("act")) == "有" and EP.majority_types(rows[cid].get("run_types") or [])]
    type_ok = sum(1 for cid, types in typed if str(labels[cid].get("act_type") or "") in types)
    type_rate = round(100.0 * type_ok / len(typed), 1) if typed else None
    med = int(statistics.median(summary_tokens)) if summary_tokens else 0
    L = ["# carvlm v3 三跑判定 + 摘要出口实测（2026-12-22）", "",
         "> 数据口径：149 条活跃样本，已标 37，剩余 112；其中 unclear/排除等 11 条保留在标注进度、不进 P/R，可算 26 条。判定与摘要分开跑；判定按 3 跑多数票；摘要四槽位独立校验。",
         "> 摘要的「槽位通过」只说明结构/来源合规，不等于信息要素召回；后者按 covered / partial / missing / wrong 人工标，hallucination 单列。", "",
         "## 一、判定（三跑多数票）", "",
         "| 指标 | 数值 |", "|---|---|",
         "| TP / FP / FN / TN | %d / %d / %d / %d |" % (tp, fp, fn, tn),
         "| 精确率 P | %s |" % ("-" if P is None else "%.1f%%" % P),
         "| 召回率 R | %s |" % ("-" if R is None else "%.1f%%" % R),
         "| 敏感性 R（剔除 8 条人工不可辨识品牌） | %s |" % ("-" if R_elig is None else "%.1f%%" % R_elig),
         "| 类型一致率（有行为的命中样本） | %s |" % ("-" if type_rate is None else "%.1f%%" % type_rate),
         "| 三跑 presence 一致 | %d/%d |" % (exact_same, len(want)),
         "| 三跑 presence 票型 | %s |" % "，".join("%d/3跑:%d案" % (k, v) for k, v in sorted(presence_votes.items())),
         "| 漏判 | %s |" % ("，".join(fn_ids) or "无"),
         "| 过判 | %s |" % ("，".join(fp_ids) or "无"), "",
         "## 二、摘要出口", "",
         "| 指标 | 数值 | 说明 |", "|---|---|---|",
         "| 有摘要 | 26/26 | 判定 insufficient / noise 也保留摘要 |",
         "| 槽位与来源校验通过 | %d/26 | 四槽齐全、来源合法、人读摘要无帧号 |" % summary_ok,
         "| 路径分布 | %s | 同帧门分流 |" % "，".join("%s:%d" % kv for kv in sorted(routes.items())),
         "| 摘要 tokens p50 | %d | 12 帧或复用判定帧 |" % med, "",
         "## 三、逐条核对", "",
         "| 用例 | 人工 | 新判定（3跑多数） | 结果 | 票数 | 摘要校验 | 摘要帧来源 | 人读摘要 |",
         "|---|---|---|---|---|---|---|---|"] + case_lines + [
         "", "## 四、边界", "",
         "- 本机对 b3 三例复用已有帧；b5 使用本地原片。",
         "- 证据不足的 7 条用 `--no-gate` 补跑判定，以补齐三跑票数；摘要沿用同一批已有结果。",
         "- 信息要素召回尚未有人工四档标注，本报告不虚报该指标；标注目标 149 条活跃样本（已标 37，剩 112）。",
         "- 8 条人工也认不出品牌的违规正例只从违规召回分母剔除，不从标注进度删除；敏感性 R 仅作参考。"]

    with open(OUT_JSONL, "w", encoding="utf-8") as f:
        for r in chosen:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(OUT_MD, "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    print("P=%.1f R=%.1f TP%d FP%d FN%d TN%d" % (P or 0, R or 0, tp, fp, fn, tn))
    print("摘要校验通过 %d/26；presence 一致 %d/26" % (summary_ok, exact_same))
    print("已写", OUT_MD)
    return 2 if (fp or summary_ok < len(want)) else 0


if __name__ == "__main__":
    sys.exit(main())
