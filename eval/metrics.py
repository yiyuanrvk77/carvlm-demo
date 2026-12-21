# -*- coding: utf-8 -*-
"""常规指标：证据覆盖率 / 判定分布 / 成本 / 金标精确率与召回率。

证据覆盖率以前是临时脚本现算（tmp_ev.py 一类），不进任何报告，导致
"多模态到底抽出了多少有效信息"没法当指标看。这里做成常规项：run.py 每次
跑批自动写 metrics.json 并追加到 report.md，也能事后对任意 results 目录
重算、多批合并、挂金标算 P/R。

用法（仓库根或 eval 目录都能跑）：
  python eval/metrics.py b5run_all b5xrun b3run importrun import123
  python eval/metrics.py real42 --label 真实短视频 --out-md 指标.md
  python eval/metrics.py b5run_all --gold 第五批-21条-金标.xlsx --label 第五批
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results")

# 车标"认出"的判据：空 / unknown / 看不清 都算没抽到
BRAND_EMPTY = {"", "unknown", "none", "null", "无", "未知", "看不清"}

# 违规类型枚举，与 violations.py 保持一致
CANON_TYPES = ["压线", "占两个车位", "堵通道", "停禁停区",
               "停人行道或黄线区", "逆行", "闯红灯", "变道加塞", "事故/碰撞"]

# 人工类型 -> 可接受的系统类型（宽松口径：同义/包含都算对）
TYPE_ALIAS = {
    "压线/跨位": ["压线", "占两个车位"],
    "压线": ["压线"],
    "占两个车位": ["占两个车位", "压线"],
    "停人行道或黄线区": ["停人行道或黄线区", "停禁停区"],
    "停禁停区": ["停禁停区", "停人行道或黄线区"],
    "堵出入口": ["堵通道"],
    "堵通道": ["堵通道"],
    "逆行": ["逆行"],
    "闯红灯": ["闯红灯"],
    "变道加塞": ["变道加塞", "压线"],
    "事故/碰撞": ["事故/碰撞", "事故", "碰撞"],
}


def parse_answer(text):
    """把模型回答解析成 dict；被截断的长回答按首尾大括号再试一次。"""
    s = text or ""
    if not s.strip():
        return {}
    try:
        v = json.loads(s)
    except Exception:
        v = None
    if isinstance(v, dict):
        return v
    i, j = s.find("{"), s.rfind("}")
    if i >= 0 and j > i:
        try:
            v = json.loads(s[i:j + 1])
        except Exception:
            v = None
        if isinstance(v, dict):
            return v
    return {}


def percentile(values, p):
    """与 run.py 的 pct 同口径，保证和既有报告里的分位数可比。"""
    vals = [v for v in values if v is not None]
    if not vals:
        return None
    s = sorted(vals)
    k = max(0, min(len(s) - 1, int(round(p / 100.0 * len(s) + 0.5)) - 1))
    return s[k]


def ok_rows(rows):
    return [r for r in rows if r.get("status") == "ok"]


def evidence_flags(row):
    """单条样本抽到了哪些证据：车标 / facts / wheel_line。"""
    a = parse_answer(row.get("answer") or "")
    subject = a.get("subject") or {}
    if not isinstance(subject, dict):
        subject = {}
    # 口径固定为"回答里认出的车标"，不含 brand_pass 二次识别的补值，
    # 这样和 20261221 交接文档里的 49.8% 基线逐条可比（差 1 条就该看得出）。
    brand = subject.get("brand") or "unknown"
    brand_txt = str(brand).strip().lower()
    facts = a.get("facts") or []
    geometry = a.get("geometry") or {}
    if not isinstance(geometry, dict):
        geometry = {}
    wheel_line = geometry.get("wheel_line") or []
    return {"brand": str(brand),
            "brand_known": brand_txt not in BRAND_EMPTY,
            "facts": len(facts) if isinstance(facts, list) else 0,
            "wheel_line": len(wheel_line) if isinstance(wheel_line, list) else 0}


def evidence_stats(rows):
    """车标 / facts / wheel_line / 任一 的覆盖率；沉默率 = 1 - 任一。"""
    ok = ok_rows(rows)
    n = len(ok)
    cnt = collections.Counter()
    brands = collections.Counter()
    for r in ok:
        f = evidence_flags(r)
        brands[f["brand"] or "unknown"] += 1
        if f["brand_known"]:
            cnt["brand"] += 1
        if f["facts"]:
            cnt["facts"] += 1
        if f["wheel_line"]:
            cnt["wheel_line"] += 1
        if f["brand_known"] or f["facts"] or f["wheel_line"]:
            cnt["any"] += 1

    def rate(k):
        return round(100.0 * cnt[k] / n, 1) if n else None

    return {"n": n,
            "brand": cnt["brand"], "brand_rate": rate("brand"),
            "facts": cnt["facts"], "facts_rate": rate("facts"),
            "wheel_line": cnt["wheel_line"], "wheel_line_rate": rate("wheel_line"),
            "any": cnt["any"], "any_rate": rate("any"),
            "silent": n - cnt["any"],
            "silent_rate": round(100.0 * (n - cnt["any"]) / n, 1) if n else None,
            "brand_top": brands.most_common(8)}


def verdict_stats(rows):
    """判定分布：判有 / 判无 / 不可判 / 取不到 / 阻断 / 其他。"""
    out = {"n": len(rows), "ok": 0, "has": 0, "none": 0, "undecidable": 0,
           "unavailable": 0, "blocked": 0, "error": 0}
    for r in rows:
        st = str(r.get("status") or "")
        if st == "ok":
            out["ok"] += 1
            if r.get("violation_types"):
                out["has"] += 1
            else:
                out["none"] += 1
        elif st in ("not_applicable", "insufficient", "insufficient_frames"):
            out["undecidable"] += 1
        elif st in ("no_frames", "no_video", "bad_video", "too_long"):
            out["unavailable"] += 1
        elif st.startswith("BLOCKED"):
            out["blocked"] += 1
        else:
            out["error"] += 1
    return out


def cost_stats(rows):
    """耗时 / token / 帧数，口径同 run.py 的 summarize。"""
    ok = ok_rows(rows)
    secs = [r.get("total_s") for r in ok if r.get("total_s") is not None]
    toks = [r.get("total_tokens") for r in ok if r.get("total_tokens")]
    frames = [r.get("frames") for r in ok if r.get("frames")]
    return {"n": len(ok),
            "s_p50": percentile(secs, 50), "s_p90": percentile(secs, 90),
            "s_max": max(secs) if secs else None,
            "tok_p50": percentile(toks, 50), "tok_p90": percentile(toks, 90),
            "tok_max": max(toks) if toks else None,
            "tok_sum": sum(toks),
            "within_30": sum(1 for t in secs if t <= 30),
            "within_90": sum(1 for t in secs if t <= 90),
            "frames_p50": percentile(frames, 50)}


def dup_stats(rows):
    """同一用例 id 出现多次（重跑往同名 results.jsonl 追加）时告警用。"""
    ids = [str(r.get("id")) for r in ok_rows(rows)]
    counter = collections.Counter(ids)
    return {"dup_ids": sum(1 for v in counter.values() if v > 1),
            "dup_rows": len(ids) - len(set(ids))}


def summarize(rows, label=None):
    return {"label": label or "", "n_rows": len(rows), "dup": dup_stats(rows),
            "evidence": evidence_stats(rows),
            "verdict": verdict_stats(rows),
            "cost": cost_stats(rows)}


def _norm(s):
    return "".join(str(s or "").split()).lower()


def id_variants(s):
    """用例 id 的几种写法。金标表里有些批只填了序号（14），系统 id 是 b5-14。"""
    out = [_norm(s)]
    t = out[0].replace("_", "-")
    tail = t.split("-")[-1]
    if tail and tail not in out:
        out.append(tail)
    return [x for x in out if x]


def resolve_results(target):
    """支持 results 子目录名、绝对/相对路径、jsonl 文件三种写法。"""
    p = str(target)
    if os.path.exists(p):
        return p
    alt = os.path.join(RESULTS, p)
    if os.path.exists(alt):
        return alt
    raise FileNotFoundError("找不到 results：%s" % target)


def load_rows(target):
    p = resolve_results(target)
    if os.path.isdir(p):
        p = os.path.join(p, "results.jsonl")
    rows = []
    with open(p, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def dedupe(rows):
    """按用例 id 去重：优先保留 ok 的那条（跨批合并时用）。"""
    best = {}
    order = []
    for r in rows:
        k = _norm(r.get("id"))
        if k not in best:
            best[k] = r
            order.append(k)
        elif best[k].get("status") != "ok" and r.get("status") == "ok":
            best[k] = r
    return [best[k] for k in order]


def split_types(text):
    s = str(text or "")
    for sep in ("/", "、", "，", ",", "；", ";"):
        s = s.replace(sep, "|")
    return [x.strip() for x in s.split("|") if x.strip()]


def type_hit(human, sys_types, strict=False):
    """人工类型有没有被系统类型接住（宽松口径）。"""
    if not human:
        return False
    allow = set()
    for tok in split_types(human):
        allow.update(TYPE_ALIAS.get(tok, [tok]))
    allow.update(TYPE_ALIAS.get(str(human).strip(), []))
    sys_set = {str(x) for x in (sys_types or [])}
    if strict:
        # 严口径：类型必须字面一致（宽松口径会把「占位判成压线」也算对，抬高类型正确率）
        return bool({t.strip() for t in split_types(human)} & sys_set)
    return bool(sys_set & allow)


def cell_text(v):
    if v is None:
        return ""
    if isinstance(v, float):
        if v != v:
            return ""
        if v.is_integer():
            return str(int(v))
    return str(v).strip()


def load_gold(path):
    """读金标 xlsx 首表：用例 / 人工·是否有违规 / 人工·违规类型 / 人工·是否正确。"""
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    try:
        ws = wb.worksheets[0]
        rows = list(ws.iter_rows(values_only=True))
    finally:
        wb.close()
    if not rows:
        return {}
    head = [cell_text(x) for x in rows[0]]
    col = {"id": -1, "has": -1, "type": -1, "ok": -1, "title": -1}
    for i, h in enumerate(head):
        if col["id"] < 0 and ("用例" in h or h in ("id", "ID", "#")):
            col["id"] = i
        if col["has"] < 0 and "是否有违规" in h:
            col["has"] = i
        if col["type"] < 0 and "违规类型" in h and "人工" in h:
            col["type"] = i
        if col["ok"] < 0 and "是否正确" in h and "人工" in h:
            col["ok"] = i
        if col["title"] < 0 and h == "标题":
            col["title"] = i
    if col["id"] < 0 or col["has"] < 0:
        raise ValueError("金标表头里找不到 用例 / 人工·是否有违规 列：%s" % head)

    def at(r, key):
        i = col[key]
        return cell_text(r[i]) if 0 <= i < len(r) else ""

    gold = {}
    for r in rows[1:]:
        cid = at(r, "id")
        if not cid:
            continue
        gold[cid] = {"id": cid, "title": at(r, "title"),
                     "has": at(r, "has"), "type": at(r, "type"), "ok": at(r, "ok")}
    return gold


def _index_rows(rows):
    """按 id 变体与标题建索引；同一变体对上多条就视为歧义，不用它。"""
    by_id = collections.defaultdict(list)
    by_title = {}
    for r in ok_rows(rows):
        for k in id_variants(r.get("id")):
            by_id[k].append(r)
        t = _norm(r.get("title"))
        if t:
            by_title.setdefault(t, r)
    return by_id, by_title


def _match_row(by_id, by_title, cid, title):
    """先按标题对，再按 id 变体对。

    金标表里的"用例"列各批写法不一（第五批只填了序号 14，系统 id 是 b5-14），
    序号和尾部数字撞上会错配，所以标题优先；标题对不上才退回 id。
    """
    t = _norm(title)
    if t and t in by_title:
        return by_title[t]
    for k in id_variants(cid):
        cands = by_id.get(k) or []
        if len(cands) == 1:
            return cands[0]
    return None


def gold_score(rows, gold, strict=False):
    """按金标算 TP/FP/FN/TN、P/R 与类型正确率。只看人工明确有/无的条。

    strict=True 时类型必须字面一致；默认宽松（同义/包含算对），两种口径要分开报。
    """
    by_id, by_title = _index_rows(rows)
    used = set()
    tp = fp = fn = tn = 0
    typed = type_ok = 0
    missing = []
    undecided = 0
    fn_ids, fp_ids = [], []
    for cid, g in gold.items():
        has = g.get("has")
        if has not in ("有", "无"):
            undecided += 1
            continue
        r = _match_row(by_id, by_title, cid, g.get("title"))
        if r is None or id(r) in used:
            missing.append(cid)
            continue
        used.add(id(r))
        sys_types = r.get("violation_types") or []
        if has == "有":
            if sys_types:
                tp += 1
                if g.get("type"):
                    typed += 1
                    if type_hit(g["type"], sys_types, strict):
                        type_ok += 1
            else:
                fn += 1
                fn_ids.append(str(r.get("id")))
        else:
            if sys_types:
                fp += 1
                fp_ids.append(str(r.get("id")))
            else:
                tn += 1
    pos = tp + fn
    pred = tp + fp
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "pos": pos, "pred": pred,
            "precision": round(100.0 * tp / pred, 1) if pred else None,
            "recall": round(100.0 * tp / pos, 1) if pos else None,
            "typed": typed, "type_ok": type_ok,
            "type_acc": round(100.0 * type_ok / typed, 1) if typed else None,
            "missing": missing, "missing_n": len(missing),
            "undecided": undecided,
            "fn_ids": fn_ids, "fp_ids": fp_ids}


def _pct(x):
    return "-" if x is None else "%.1f%%" % x


def _num(x):
    return "-" if x is None else x


def render_md(s, label=None, sc=None, runs=None):
    ev, vd, cs = s["evidence"], s["verdict"], s["cost"]
    name = label or s.get("label") or "本次跑批"
    L = []
    L.append("#### 常规指标（metrics.py，随跑批自动生成）")
    L.append("")
    L.append("- 数据：%s（来源：%s）" % (name, ", ".join(runs or []) or "-"))
    L.append("- 行数：%d，跑通 %d 条" % (s["n_rows"], vd["ok"]))
    dup = s.get("dup") or {}
    if dup.get("dup_ids"):
        L.append("- **重复告警：%d 个用例 id 共多出 %d 行**（重跑追加到同名 results.jsonl），发指标要用 `--dedupe`" % (
            dup["dup_ids"], dup["dup_rows"]))
    L.append("")
    L.append("**证据覆盖率**（模型到底抽出了多少有效信息）")
    L.append("")
    L.append("| 证据 | 命中 | 覆盖率 |")
    L.append("|---|---|---|")
    L.append("| 车标识别（非 unknown） | %d | %s |" % (ev["brand"], _pct(ev["brand_rate"])))
    L.append("| facts（行为描述） | %d | %s |" % (ev["facts"], _pct(ev["facts_rate"])))
    L.append("| wheel_line（车轮-标线） | %d | %s |" % (ev["wheel_line"], _pct(ev["wheel_line_rate"])))
    L.append("| 任一证据 | %d | %s |" % (ev["any"], _pct(ev["any_rate"])))
    L.append("")
    if ev["silent_rate"] is not None:
        L.append("**沉默 %s（%d/%d）：模型什么都没抽出来，规则层无从判定，是召回上不去的直接原因。**"
                 % (_pct(ev["silent_rate"]), ev["silent"], ev["n"]))
        L.append("")
    if ev.get("brand_top"):
        L.append("- 车标分布：%s" % "，".join("%s %d" % (k, v) for k, v in ev["brand_top"]))
        L.append("")
    L.append("**判定分布**")
    L.append("")
    L.append("| 判定 | 条数 |")
    L.append("|---|---|")
    L.append("| 判有 | %d |" % vd["has"])
    L.append("| 判无 | %d |" % vd["none"])
    L.append("| 不可判（帧不足/分流） | %d |" % vd["undecidable"])
    L.append("| 取不到内容（无帧/无视频/超长） | %d |" % vd["unavailable"])
    L.append("| 泄露阻断 | %d |" % vd["blocked"])
    L.append("| 其他错误 | %d |" % vd["error"])
    L.append("")
    L.append("**成本**")
    L.append("")
    L.append("| 指标 | 结果 |")
    L.append("|---|---|")
    L.append("| 耗时 p50 / p90 / max | %s / %s / %s s |" % (_num(cs["s_p50"]), _num(cs["s_p90"]), _num(cs["s_max"])))
    L.append("| ≤30s / ≤90s | %d/%d · %d/%d |" % (cs["within_30"], cs["n"], cs["within_90"], cs["n"]))
    L.append("| tokens p50 / p90 / max | %s / %s / %s |" % (_num(cs["tok_p50"]), _num(cs["tok_p90"]), _num(cs["tok_max"])))
    L.append("| tokens 合计 | %d |" % cs["tok_sum"])
    L.append("| 帧数 p50 | %s |" % _num(cs["frames_p50"]))
    L.append("")
    if sc:
        L.append("**金标精确率 / 召回率**（单批口径，未做跨批去重与仲裁）")
        L.append("")
        L.append("| 项 | 数值 |")
        L.append("|---|---|")
        L.append("| 人工有违规 | %d |" % sc["pos"])
        L.append("| TP / FP / FN / TN | %d / %d / %d / %d |" % (sc["tp"], sc["fp"], sc["fn"], sc["tn"]))
        L.append("| 精确率 | %s |" % _pct(sc["precision"]))
        L.append("| 召回率 | %s |" % _pct(sc["recall"]))
        L.append("| 类型正确 | %d/%d（%s） |" % (sc["type_ok"], sc["typed"], _pct(sc["type_acc"])))
        L.append("")
        if sc["missing_n"]:
            L.append("- 金标里有、本次没跑到的：%d 条（%s）"
                     % (sc["missing_n"], "，".join(sc["missing"][:12])))
        if sc["fn_ids"]:
            L.append("- FN：%s" % "，".join(sc["fn_ids"][:20]))
        if sc["fp_ids"]:
            L.append("- FP：%s" % "，".join(sc["fp_ids"][:20]))
        L.append("")
    return "\n".join(L)


def annotate_run(out_dir, rows, label=None):
    """跑批结束时调用：写 metrics.json，并把指标章节追加到 report.md。"""
    s = summarize(rows, label)
    with open(os.path.join(out_dir, "metrics.json"), "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False, indent=1)
    md = render_md(s, label)
    rp = os.path.join(out_dir, "report.md")
    if os.path.exists(rp):
        with open(rp, "a", encoding="utf-8") as f:
            f.write("\n" + md + "\n")
    return s, md


def main(argv=None):
    ap = argparse.ArgumentParser(description="常规指标：证据覆盖率/判定/成本/金标P-R")
    ap.add_argument("runs", nargs="*", help="eval/results 下的目录名，或 results.jsonl 路径")
    ap.add_argument("--gold", default="", help="金标 xlsx（人工·是否有违规 等列）")
    ap.add_argument("--label", default="", help="报告里的数据名")
    ap.add_argument("--dedupe", action="store_true", help="按用例 id 去重（多批合并用）")
    ap.add_argument("--strict", action="store_true", help="金标类型严口径（字面一致）")
    ap.add_argument("--out-md", default="", help="markdown 输出路径")
    ap.add_argument("--out-json", default="", help="summary json 输出路径")
    args = ap.parse_args(argv)
    if not args.runs:
        ap.print_help()
        return 2
    rows = []
    for t in args.runs:
        rows.extend(load_rows(t))
    if args.dedupe:
        rows = dedupe(rows)
    s = summarize(rows, args.label)
    sc = None
    if args.gold:
        gold = load_gold(args.gold)
        sc = gold_score(rows, gold, strict=args.strict)
        s["gold"] = sc
    md = render_md(s, args.label, sc, args.runs)
    print(md)
    if args.out_md:
        with open(args.out_md, "w", encoding="utf-8") as f:
            f.write(md + "\n")
    if args.out_json:
        with open(args.out_json, "w", encoding="utf-8") as f:
            json.dump(s, f, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
