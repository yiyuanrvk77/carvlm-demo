# -*- coding: utf-8 -*-
"""摘要等价性 pilot：v11 × MaaS 并集题面（union）生成与两臂覆盖率诊断。

背景（为什么要并集）
-------------------
15 条 v11 vs MaaS 摘要 smoke 里，覆盖率指标用 v11 自己 event pack 的 required_terms 出题，
再拿同一套词给 MaaS 打分，属于"自证"：题面由 A 臂的证据包生成，B 臂天然吃亏。
本脚本把题面改成"两臂取并集再人工裁"，同时保留机械并集（未人工裁）的诊断数字。

产出（只写这两个 + CSV 里的 keep_human 由人工填）
--------------------------------------------
1. eval/summary_equivalence_pilot/union_adjudication.csv  （UTF-8-SIG）
   列：case_id,term,source,evidence_grounded,v11_has,maas_has,keep_human,note
   - source: v11 = 只在 v11 required_terms；MaaS = 只在 MaaS 侧候选；both = 两边都有
   - keep_human 留空，人工填 1/0
2. eval/summary_equivalence_pilot/union_summary.json
   每组集合下两臂均值覆盖率：
   (a) v11 题面（现状口径）(b) 机械并集（全部候选，未裁）(c) 仅两臂都覆盖的词（交集诊断）
   (d) 仅证据有落点的并集（敏感性对照），以及并集词数 / MaaS 独有词数等。

口径
----
* 证据文本 = event_pack.timeline[*].text + platform_evidence.brand_mentions(raw/clean/brands) + 标题
  （即 lead 要求的"timeline 事实 text、brand_mentions、标题"三处落点）
* 覆盖判定与 eval/finalize_v11_results.py 完全同口径：video_evidence.TERM_ALIASES 别名 + 子串包含
* MaaS 摘要 = v11-ab15.json 的 cases[].maas（平台摘要原文）
* MaaS 侧候选只取两类：品牌词、路名；不扩展到"数字时间/对象名词"（避免过度发挥）
* 品牌词表 = 给定 25 家整车品牌 ∪ 所有案例 platform_evidence.brand_mentions 的 clean/brands
* 路名 = 正则 [\u4e00-\u9fa5]{2,5}路，并做通用词/边界清洗（见 maas_road_candidates 注释）

用法
----
    $env:PYTHONIOENCODING='utf-8'
    python eval/summary_equivalence_pilot/union_coverage.py
    python eval/summary_equivalence_pilot/union_coverage.py --outdir <dir>   # 可选
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from datetime import datetime, timezone
from statistics import mean

HERE = os.path.dirname(os.path.abspath(__file__))
EVAL_DIR = os.path.dirname(HERE)
ROOT = os.path.dirname(EVAL_DIR)
sys.path.insert(0, EVAL_DIR)

import video_evidence as V  # noqa: E402  （只为了 TERM_ALIASES，保证与现有口径一字不差）


RESULTS_JSONL = os.path.join(EVAL_DIR, "results_sum45_v11_frame_refs", "results.jsonl")
AB_JSON = os.path.join(ROOT, "v11-ab15.json")

# 给定的 25 家整车品牌词表（MaaS 侧品牌候选的底线集合）
CAR_BRANDS = [
    "华为", "智界", "小鹏", "蔚来", "极氪", "特斯拉", "理想", "比亚迪", "长安", "路虎",
    "日产", "奔驰", "宝马", "奥迪", "大众", "丰田", "本田", "吉利", "问界", "小米",
    "五菱", "别克", "奇瑞", "埃安", "深蓝", "岚图", "领克",
]

ROAD_RE = re.compile(r"([\u4e00-\u9fa5]{1,4})路")
# 路名前的列举引导字：如"可见地名包括彩星路"里，只取"彩星路"
ROAD_INTRODUCERS = set("括称名如为的等即含及")
# 名称部分出现这些字 → 通用路况/道路设施词，不是具体路名（道路/公路/沿街路/盘山公路…）
ROAD_GENERIC_CHARS = set("道公马街岔铁线巷")
# 名称首字是虚词 → 残尾，丢弃
ROAD_FUNC_LEAD = set("的了是在于与及等中上下内外有无对从向至到被将把并而且或所该此其个每各")
HASHTAG_RE = re.compile(r"#[^\s#]{1,30}")

CSV_COLUMNS = ["case_id", "term", "source", "evidence_grounded", "v11_has", "maas_has", "keep_human", "note"]


def load_jsonl(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def cover(term, body):
    """沿用现有口径：TERM_ALIASES 别名命中即算覆盖。"""
    if not body:
        return False
    return any(a in body for a in V.TERM_ALIASES.get(term, [term]))


def is_han(ch):
    return bool(ch) and "\u4e00" <= ch <= "\u9fa5"


def build_evidence(row):
    """证据文本：timeline 事实 text + brand_mentions(raw/clean/brands) + 标题。"""
    parts = []
    pack = row.get("event_pack") or {}
    for item in pack.get("timeline") or []:
        parts.append(str(item.get("text") or ""))
    pe = row.get("platform_evidence") or {}
    for bm in pe.get("brand_mentions") or []:
        parts.append(str(bm.get("raw") or ""))
        parts.append(str(bm.get("clean") or ""))
        parts.extend(str(x) for x in (bm.get("brands") or []))
    parts.append(str(row.get("title") or ""))
    return "\n".join(p for p in parts if p)


def build_brand_vocab(rows):
    vocab = set(CAR_BRANDS)
    for row in rows:
        pe = row.get("platform_evidence") or {}
        for bm in pe.get("brand_mentions") or []:
            clean = str(bm.get("clean") or "").strip()
            if clean:
                vocab.add(clean)
            for b in bm.get("brands") or []:
                b = str(b or "").strip()
                if b:
                    vocab.add(b)
    return sorted(vocab, key=lambda s: (-len(s), s))


def _strip_road_introducer(run):
    """把列举引导字之前的部分切掉：可见地名包括彩星 → 彩星。"""
    cut = -1
    for i, ch in enumerate(run):
        if ch in ROAD_INTRODUCERS:
            cut = i
    if cut >= 0:
        return run[cut + 1:]
    return run


def maas_road_candidates(maas, evidence):
    """从 MaaS 摘要提路名候选（[\u4e00-\u9fa5]{2,5}路）并在证据文本里找落点。

    清洗规则（每条都对应数据里实际出现的噪声）：
    1) 路名右侧必须是边界：排除 路灯/路口/路边/路肩/路面/路牌/路桩/路障/路虎 等；
    2) 名称部分出现 道/公/马/街/岔/铁/线/巷 → 通用词，排除 道路/公路/沿街路/盘山公路；
    3) 名称首字是虚词 → 残尾，排除 "在道路""将积雪路" 之类；
    4) 去掉列举引导字后再判（"包括彩星路" → "彩星路"）；
    5) 必须在证据文本里有字面落点（这是 lead 规定的 MaaS 侧入选条件）。
    """
    accepted = {}
    for m in ROAD_RE.finditer(maas):
        end = m.end()
        if end < len(maas) and is_han(maas[end]):
            continue  # 规则 1：右侧不是边界
        run = m.group(1)
        name = _strip_road_introducer(run)
        if not name:
            continue
        term = name + "路"
        if not (2 <= len(term) <= 5):
            continue
        if any(ch in ROAD_GENERIC_CHARS for ch in name):
            continue  # 规则 2
        if name[0] in ROAD_FUNC_LEAD:
            continue  # 规则 3
        if term not in evidence:
            continue  # 规则 5
        accepted[term] = r"MaaS 路名候选（正则 [\u4e00-\u9fa5]{2,5}路）"
    return [{"term": t, "note": accepted[t]} for t in sorted(accepted, key=lambda s: (-len(s), s))]


def maas_brand_candidates(maas, evidence, vocab):
    """从 MaaS 摘要提品牌候选：命中品牌词表 + 证据文本有落点。"""
    if not maas:
        return []
    no_tag = HASHTAG_RE.sub(" ", maas)
    out = []
    for brand in vocab:
        if brand not in maas:
            continue
        if brand not in evidence:
            continue  # 证据无落点 → 不入并集（记入 excluded）
        if brand in CAR_BRANDS:
            note = "MaaS 品牌候选（25 家整车词表）"
        else:
            note = "MaaS 品牌候选（来自案例 brand_mentions.clean，非 25 家整车词表，需人工判断是否入题面）"
        if brand not in no_tag:
            note += "；仅出现在话题标签内（疑似 BGM/话题词）"
        out.append({"term": brand, "note": note})
    return out


def excluded_maas_terms(maas, evidence, vocab):
    """被并集排除的 MaaS 侧命中（只为诊断透明度）。"""
    if not maas:
        return []
    out = []
    for brand in vocab:
        if brand in maas and brand not in evidence:
            out.append({"term": brand, "kind": "brand", "reason": "证据文本无字面落点（MaaS 侧推断/新增，未入并集）"})
    for m in ROAD_RE.finditer(maas):
        end = m.end()
        if end < len(maas) and is_han(maas[end]):
            continue
        name = _strip_road_introducer(m.group(1))
        if not name:
            continue
        term = name + "路"
        if not (2 <= len(term) <= 5):
            continue
        if any(ch in ROAD_GENERIC_CHARS for ch in name) or name[0] in ROAD_FUNC_LEAD:
            continue
        if term not in evidence:
            out.append({"term": term, "kind": "road", "reason": "证据文本无字面落点（MaaS 侧推断/新增，未入并集）"})
    seen, uniq = set(), []
    for item in out:
        if item["term"] in seen:
            continue
        seen.add(item["term"])
        uniq.append(item)
    return uniq


def build_case(row, ab_case, vocab):
    cid = row["id"]
    pack = row.get("event_pack") or {}
    req = []
    for t in pack.get("required_terms") or []:
        t = str(t or "").strip()
        if t and t not in req:
            req.append(t)
    maas = str(ab_case.get("maas") or "")
    v11 = str(ab_case.get("v11") or "")
    evidence = build_evidence(row)

    brand_c = maas_brand_candidates(maas, evidence, vocab)
    road_c = maas_road_candidates(maas, evidence)
    maas_side = brand_c + road_c
    maas_terms = {c["term"] for c in maas_side}

    terms, seen = [], set()
    for t in req:
        terms.append(t)
        seen.add(t)
    for c in maas_side:
        if c["term"] not in seen:
            terms.append(c["term"])
            seen.add(c["term"])

    maas_note = {c["term"]: c["note"] for c in maas_side}
    base_words = sorted(req + [c["term"] for c in maas_side], key=lambda s: (-len(s), s))
    rows = []
    for t in terms:
        in_v11, in_maas = t in req, t in maas_terms
        source = "both" if (in_v11 and in_maas) else ("v11" if in_v11 else "MaaS")
        grounded = cover(t, evidence)
        v11_has = cover(t, v11)
        maas_has = cover(t, maas)
        notes = []
        if in_v11 and not grounded:
            notes.append("v11 题面词在证据文本(=timeline/brand_mentions/标题)无字面落点（推断词，或出自未存盘的平台正文/ASR）")
        if in_maas:
            notes.append(maas_note.get(t, "MaaS 侧候选"))
            other = next((w for w in base_words if w != t and w in t), None)
            if other:
                notes.append("含较短候选词 %s（同族/变体，建议人工合并）" % other)
            else:
                longer = next((w for w in base_words if w != t and t in w), None)
                if longer:
                    notes.append("为候选词 %s 的同族短变体（建议人工合并）" % longer)
        if in_v11 and in_maas:
            notes.append("两侧题面均出现")
        rows.append({
            "case_id": cid, "term": t, "source": source,
            "evidence_grounded": 1 if grounded else 0,
            "v11_has": 1 if v11_has else 0,
            "maas_has": 1 if maas_has else 0,
            "keep_human": "",
            "note": "；".join(notes),
        })

    has_v11 = {t: bool(cover(t, v11)) for t in terms}
    has_maas = {t: bool(cover(t, maas)) for t in terms}
    case = {
        "id": cid,
        "title": row.get("title") or "",
        "maas_empty": (len(maas) == 0),
        "n_v11_terms": len(req),
        "sets": {
            "v11_question_set": list(req),
            "mechanical_union": list(terms),
            "both_arm_covered": [t for t in terms if has_v11[t] and has_maas[t]],
            "union_evidence_grounded": [t for t in terms if cover(t, evidence)],
        },
        "has_v11": has_v11,
        "has_maas": has_maas,
        "rows": rows,
        "excluded_maas": excluded_maas_terms(maas, evidence, vocab),
    }
    return case


def set_metrics(cases, key, label):
    per_case, all_terms, all_v11, all_maas = [], 0, 0, 0
    for case in cases:
        terms = case["sets"][key]
        n = len(terms)
        if not n:
            continue
        v11_c = sum(1 for t in terms if case["has_v11"][t])
        maas_c = sum(1 for t in terms if case["has_maas"][t])
        all_terms += n
        all_v11 += v11_c
        all_maas += maas_c
        per_case.append({
            "case_id": case["id"], "n_terms": n,
            "v11_pct": round(100.0 * v11_c / n, 1),
            "maas_pct": round(100.0 * maas_c / n, 1),
            "maas_empty": case["maas_empty"],
        })
    nonempty = [r for r in per_case if not r["maas_empty"]]
    def _m(items, field):
        return round(mean([x[field] for x in items]), 1) if items else None
    return {
        "label": label,
        "n_cases": len(per_case),
        "n_terms_total": all_terms,
        "n_terms_mean": round(all_terms / len(per_case), 1) if per_case else None,
        "v11_mean": _m(per_case, "v11_pct"),
        "maas_mean": _m(per_case, "maas_pct"),
        "v11_minus_maas": (round(_m(per_case, "v11_pct") - _m(per_case, "maas_pct"), 1)
                           if per_case else None),
        "v11_micro": round(100.0 * all_v11 / all_terms, 1) if all_terms else None,
        "maas_micro": round(100.0 * all_maas / all_terms, 1) if all_terms else None,
        "excl_empty_maas": {
            "n_cases": len(nonempty),
            "v11_mean": _m(nonempty, "v11_pct"),
            "maas_mean": _m(nonempty, "maas_pct"),
        },
        "per_case": per_case,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jsonl", default=RESULTS_JSONL)
    ap.add_argument("--ab", default=AB_JSON)
    ap.add_argument("--outdir", default=HERE)
    args = ap.parse_args()

    rows = load_jsonl(args.jsonl)
    with open(args.ab, encoding="utf-8") as f:
        ab = json.load(f)
    ab_cases = {c["id"]: c for c in (ab.get("cases") or [])}
    vocab = build_brand_vocab(rows)

    cases = []
    for row in rows:
        ab_case = ab_cases.get(row["id"])
        if ab_case is None:
            raise SystemExit("v11-ab15.json 缺少案例: %s" % row["id"])
        cases.append(build_case(row, ab_case, vocab))

    # ---------- CSV ----------
    # 人工填过的 keep_human 必须保留：重跑只刷新机械列，不清标注
    os.makedirs(args.outdir, exist_ok=True)
    csv_path = os.path.join(args.outdir, "union_adjudication.csv")
    kept_prev = {}
    if os.path.exists(csv_path):
        try:
            with open(csv_path, encoding="utf-8-sig", newline="") as f:
                for old in csv.DictReader(f):
                    v = str(old.get("keep_human") or "").strip()
                    if v in ("0", "1"):
                        kept_prev[(old.get("case_id"), old.get("term"))] = v
        except Exception:
            kept_prev = {}
    n_kept = 0
    for case in cases:
        for r in case["rows"]:
            prev = kept_prev.get((case["id"], r["term"]))
            if prev:
                r["keep_human"] = prev
                n_kept += 1
        case["sets"]["human_kept_union"] = [r["term"] for r in case["rows"] if r["keep_human"] == "1"]
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        w.writeheader()
        for case in cases:
            for r in case["rows"]:
                w.writerow(r)
    print("保留历史 keep_human 标注:", n_kept, "条")

    # ---------- 诊断数字 ----------
    cov = {
        "a_v11_question_set": set_metrics(cases, "v11_question_set",
                                          "v11 题面（现状口径：v11 event pack required_terms）"),
        "b_mechanical_union": set_metrics(cases, "mechanical_union",
                                          "机械并集（全部候选，未人工裁）"),
        "c_both_arm_covered_intersection": set_metrics(cases, "both_arm_covered",
                                                       "仅两臂都覆盖的词（交集诊断）"),
        "d_union_evidence_grounded": set_metrics(cases, "union_evidence_grounded",
                                                 "仅证据文本有落点的并集（敏感性对照）"),
    }
    # (e) 只在人工填过 keep_human=1 时才出现，用于裁完复算
    if n_kept and any(c["sets"]["human_kept_union"] for c in cases):
        cov["e_human_kept_union"] = set_metrics(cases, "human_kept_union",
                                                "人工保留（keep_human=1）的并集题面")
    else:
        cov["e_human_kept_union"] = {
            "available": False,
            "note": ("尚未人工裁剪（keep_human 全空）；在 union_adjudication.csv 里填 1/0 后重跑本脚本，"
                     "即得到 (e) 人工题面下的两臂覆盖率，且原标注会被保留。"),
        }

    total_union = sum(len(c["sets"]["mechanical_union"]) for c in cases)
    total_v11 = sum(len(c["sets"]["v11_question_set"]) for c in cases)
    maas_only_terms, both_terms = [], []
    for case in cases:
        for r in case["rows"]:
            if r["source"] == "MaaS":
                maas_only_terms.append({"case_id": r["case_id"], "term": r["term"],
                                        "evidence_grounded": r["evidence_grounded"],
                                        "v11_has": r["v11_has"], "maas_has": r["maas_has"]})
            elif r["source"] == "both":
                both_terms.append({"case_id": r["case_id"], "term": r["term"]})

    intersection_total = sum(len(c["sets"]["both_arm_covered"]) for c in cases)
    union_grounded_total = sum(len(c["sets"]["union_evidence_grounded"]) for c in cases)
    ungrounded_v11 = [{"case_id": r["case_id"], "term": r["term"]}
                      for c in cases for r in c["rows"]
                      if r["source"] in ("v11", "both") and r["evidence_grounded"] == 0]
    brand_only = [x for x in maas_only_terms if x["term"] in vocab]
    road_only = [x for x in maas_only_terms if x["term"].endswith("路") and x["term"] not in vocab]
    maas_missed_v11 = [{"case_id": r["case_id"], "term": r["term"]}
                       for c in cases for r in c["rows"]
                       if r["source"] in ("v11", "both") and r["maas_has"] == 0]
    maas_missed_by_v11 = [{"case_id": r["case_id"], "term": r["term"]}
                         for c in cases for r in c["rows"]
                         if r["source"] == "MaaS" and r["v11_has"] == 0]

    # 机械并集两端各有构造性偏置：把两臂在 v11 题面词 / MaaS 独有词上的命中拆开看
    v11_term_rows = [r for c in cases for r in c["rows"] if r["source"] in ("v11", "both")]
    maas_only_rows = [r for c in cases for r in c["rows"] if r["source"] == "MaaS"]

    def _pct(num, den):
        return round(100.0 * num / den, 1) if den else None

    union_bias = {
        "note": ("机械并集未人工裁时两端都有构造性偏置：v11 题面词按构造必然被 v11 覆盖，"
                 "MaaS 独有词按构造必然被 MaaS 覆盖；所以 (b) 只能当诊断、不能当结论，"
                 "可比的数字要等 keep_human=1 裁完再重算。"),
        "n_v11_terms_rows": len(v11_term_rows),
        "n_maas_only_rows": len(maas_only_rows),
        "v11_arm_on_v11_terms_pct": _pct(sum(r["v11_has"] for r in v11_term_rows), len(v11_term_rows)),
        "v11_arm_on_maas_only_pct": _pct(sum(r["v11_has"] for r in maas_only_rows), len(maas_only_rows)),
        "maas_arm_on_v11_terms_pct": _pct(sum(r["maas_has"] for r in v11_term_rows), len(v11_term_rows)),
        "maas_arm_on_maas_only_pct": _pct(sum(r["maas_has"] for r in maas_only_rows), len(maas_only_rows)),
    }

    empty_maas_ids = [c["id"] for c in cases if c["maas_empty"]]
    recomputed_v11 = cov["a_v11_question_set"]["v11_mean"]
    recomputed_maas = cov["a_v11_question_set"]["maas_mean"]
    ab_v11 = ab.get("v11_req_coverage_mean")
    ab_maas = ab.get("maas_req_coverage_mean")

    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "inputs": {"results_jsonl": os.path.relpath(args.jsonl, ROOT),
                   "v11_ab15_json": os.path.relpath(args.ab, ROOT),
                   "n_cases": len(cases)},
        "definitions": {
            "v11_question_set": "v11 event pack 的 required_terms（现状口径，A 臂自出自考，存在自证）",
            "mechanical_union": ("v11 required_terms ∪ MaaS 摘要里出现且能在本条证据文本找到落点的候选词；"
                                 "未做人工裁剪"),
            "maas_side_rule": ("只取品牌词与路名两类：品牌词 = 25 家整车词表 ∪ 所有案例 brand_mentions.clean/brands；"
                               r"路名 = 正则 [\u4e00-\u9fa5]{2,5}路（通用词/边界清洗后）；"
                               "未扩展到数字时间/对象名词"),
            "evidence_text": "event_pack.timeline[*].text + platform_evidence.brand_mentions(raw/clean/brands) + 标题",
            "coverage_rule": "与 eval/finalize_v11_results.py 同口径：video_evidence.TERM_ALIASES 别名 + 子串包含",
            "source_meaning": "v11=仅 v11 题面有；MaaS=仅 MaaS 侧候选；both=两侧都有",
        },
        "case_counts": {"n_cases": len(cases),
                        "n_cases_with_maas": len(cases) - len(empty_maas_ids),
                        "empty_maas_case_ids": empty_maas_ids},
        "denominator_handling": (
            "maas 为空的案例（%s）不剔除：MaaS 未产出摘要，maas 臂覆盖率按 0%% 计入主均值（n=%d）；"
            "同时给出剔除空 MaaS 的 n=%d 敏感性对照。空 MaaS 案例的并集题面 = v11 required_terms"
            "（MaaS 侧无候选），故其并集口径下 maas 臂同样为 0%%。"
            % (",".join(empty_maas_ids) or "无", len(cases), len(cases) - len(empty_maas_ids))
        ) + ("交集诊断集合为空的案例（%s）不计入该组均值（分母为 0）；" % (",".join(empty_maas_ids) or "无")
             + "a/b/d 三组 n_cases 均为 15；e 组只在人工填过 keep_human 后出现。"),
        "grounding_notes": ("evidence_grounded=0 共 %d 个词，全部是 v11 题面词，且都落在推断型词上"
                            "（如 乘用车/道路/车标/刹车灯/车位线）或来自未存盘的平台正文/ASR（如 大众/丰田/奔驰/宝马/长安）；"
                            "已存 results.jsonl 的 event_pack.metadata 为空、platform_evidence 只保留 brand_mentions，"
                            "因此这里的\"无落点\"只表示按已存证据无法字面核验，不等于 MaaS 或 v11 幻觉。MaaS 侧候选因入选时已要求有落点，"
                            "故该列全为 1（无落点的 MaaS 命中记在 excluded_maas_candidates）。" % len(ungrounded_v11)),
        "coverage": cov,
        "mechanical_union_bias": union_bias,
        "term_counts": {
            "v11_terms_total": total_v11,
            "union_terms_total": total_union,
            "maas_only_terms_total": len(maas_only_terms),
            "maas_only_by_kind": {"brand": len(brand_only), "road": len(road_only)},
            "both_terms_total": len(both_terms),
            "both_arm_covered_total": intersection_total,
            "both_arm_covered_share_of_union": (round(intersection_total / total_union, 3)
                                                if total_union else None),
            "union_evidence_grounded_total": union_grounded_total,
            "v11_terms_ungrounded_total": len(ungrounded_v11),
            "v11_terms_maas_not_covered_total": len(maas_missed_v11),
            "maas_only_terms_v11_missed_total": len(maas_missed_by_v11),
            "excluded_maas_candidates_total": sum(len(c["excluded_maas"]) for c in cases),
        },
        "per_case": [
            {
                "case_id": c["id"], "title": c["title"], "maas_empty": c["maas_empty"],
                "n_v11_terms": c["n_v11_terms"],
                "n_union_terms": len(c["sets"]["mechanical_union"]),
                "n_maas_only": sum(1 for r in c["rows"] if r["source"] == "MaaS"),
                "n_both_source": sum(1 for r in c["rows"] if r["source"] == "both"),
                "n_both_arm_covered": len(c["sets"]["both_arm_covered"]),
                "n_ungrounded_v11": sum(1 for r in c["rows"]
                                        if r["source"] in ("v11", "both") and r["evidence_grounded"] == 0),
                "v11_pct_on_v11_set": next((x["v11_pct"] for x in cov["a_v11_question_set"]["per_case"]
                                            if x["case_id"] == c["id"]), None),
                "maas_pct_on_v11_set": next((x["maas_pct"] for x in cov["a_v11_question_set"]["per_case"]
                                             if x["case_id"] == c["id"]), None),
                "v11_pct_on_union": next((x["v11_pct"] for x in cov["b_mechanical_union"]["per_case"]
                                          if x["case_id"] == c["id"]), None),
                "maas_pct_on_union": next((x["maas_pct"] for x in cov["b_mechanical_union"]["per_case"]
                                           if x["case_id"] == c["id"]), None),
            }
            for c in cases
        ],
        "excluded_maas_candidates": [
            {"case_id": c["id"], **item} for c in cases for item in c["excluded_maas"]
        ],
        "samples": {
            "maas_only_terms": maas_only_terms,
            "both_arm_covered_terms": both_terms,
            "v11_terms_maas_not_covered": maas_missed_v11,
            "maas_only_terms_v11_missed": maas_missed_by_v11,
            "v11_terms_without_evidence": ungrounded_v11,
        },
        "consistency_check": {
            "v11_ab15_v11_req_coverage_mean": ab_v11,
            "recomputed_v11_mean": recomputed_v11,
            "v11_ab15_maas_req_coverage_mean": ab_maas,
            "recomputed_maas_mean": recomputed_maas,
            "match": (ab_v11 is not None and recomputed_v11 is not None
                      and abs(ab_v11 - recomputed_v11) <= 0.15
                      and abs(ab_maas - recomputed_maas) <= 0.15),
        },
    }

    json_path = os.path.join(args.outdir, "union_summary.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    print("写到:", csv_path)
    print("写到:", json_path)
    print("CSV 行数:", sum(len(c["rows"]) for c in cases))
    for key, m in cov.items():
        if not m.get("available", True):
            print("[%s] %s" % (key, m.get("note")))
            continue
        print("[%s] n_cases=%s terms_mean=%s v11_mean=%s%% maas_mean=%s%% (excl_empty n=%s: %s%% / %s%%)"
              % (key, m["n_cases"], m["n_terms_mean"], m["v11_mean"], m["maas_mean"],
                 m["excl_empty_maas"]["n_cases"], m["excl_empty_maas"]["v11_mean"],
                 m["excl_empty_maas"]["maas_mean"]))
    print("并集词数(总):", total_union, "| MaaS 独有:", len(maas_only_terms),
          "| 两侧都有(source=both):", len(both_terms), "| 两臂都覆盖:", intersection_total)
    print("一致性核对:", summary["consistency_check"])


if __name__ == "__main__":
    main()
