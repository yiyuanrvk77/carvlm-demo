# -*- coding: utf-8 -*-
"""A1：现成车牌/车位号命中 → 主体可绑定率（零新数据、只读快照）。

口径（写死，可复核）：
- claim = event pack timeline 的每条事实（与 claim_ledger.build_claims 同源）；
- 主体级 claim = claim 内出现具体车辆指称：车型名词（SUV/MPV/轿车/...）、具体车型（理想L6/理想MEGA/...）、
  品牌+车（深灰色丰田的车牌）、或明确回指（该车/该车辆/本车/前车/拍摄车）；泛称“车辆/机动车”只有带限定才计入；
- 有效车牌 = 合法省份字 + 发牌机关字母 + 5或6位字母数字且含数字；4位按残缺单列，不计入分子；
- 有效车位号 = 同句明确写了“NN号车位 / 车位编号NN / 编号NN的车位”等；carocr 纯数字只有在同帧有明确车位号同值时，
  才记为“同帧佐证”，不单独新增可绑定 claim；
- 可归属（直接）= 车牌/车位号所在分句出现具体车辆指称，或所在整句只指向唯一主体（含“该车”回指）；
- 若整句出现多个不同主体、信号分句本身没有主体，只记“弱归属（最近主体）”，不计入严格分子；
- 可绑定率 = 可归属（直接）的 claim 数 ÷ 主体级 claim 数；同时报“弱归属上界”和“共现上界”。

输入：eval/maas_snapshot_45_20261230.json（45 条只读快照，由 fetch_maas_45_snapshot.py 生成）。
输出：eval/subject_binding_45_20261230.json、主体绑定-现成信号可绑定率-20261230.md。
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import claim_ledger as CL  # noqa: E402

PROVINCES = "京津沪渝冀豫云辽黑湘皖鲁新苏浙赣鄂桂甘晋蒙陕吉闽贵粤青藏川宁琼"
PLATE_RE = re.compile(r"(?<![A-Za-z0-9])([" + PROVINCES + r"])([A-Za-z])\s*[·•.\-]?\s*([A-Za-z0-9]{4,7})(?![A-Za-z0-9])")
LOOSE_PLATE_RE = re.compile(r"[\u4e00-\u9fa5][A-Z][·•.\s]?[A-Z0-9]{4,6}")
SLOT_BEFORE_RE = re.compile(r"(?<!\d)((?:\d{1,3}\s*[、,，和及]\s*)*\d{1,3})\s*(?:号)?\s*(?:车位|泊位)")
SLOT_AFTER_RE = re.compile(r"(?:车位编号|车位号|车位|泊位)\s*(?:为|是|[:：])?\s*第?\s*((?:\d{1,3}\s*[、,，和及]\s*)*\d{1,3})(?!\d|[个台辆名分秒米公万元%°])")
SLOT_BIANHAO_RE = re.compile(r"编号\s*(?:为|是|[:：])?\s*((?:\d{1,3}\s*[、,，和及]\s*)*\d{1,3})(?!\d)")
WEAK_NUM_RE = re.compile(r"(?<![\dA-Za-z])(\d{1,3})(?![\dA-Za-z°%:：])")

COLORS = ["哑光灰色", "绿白拼色", "白绿拼色", "浅绿色", "深灰色", "银灰色", "银色", "灰色", "白色", "黑色", "深色", "浅色", "蓝色", "红色", "黄色", "绿色", "棕色", "橙色", "香槟色", "哑光"]
POSITIONS = ["画面右侧", "画面左侧", "画面中央", "画面中间", "右前景", "左前景", "远处", "前方", "后方", "左侧", "右侧", "旁侧", "相邻", "路边", "中间", "中央"]
EXTRA_BRANDS = ["斯柯达", "极越", "智己", "宝骏", "荣威", "名爵", "雪佛兰", "福特", "现代", "起亚", "马自达", "三菱", "沃尔沃", "保时捷", "红旗", "传祺", "哈弗", "魏牌", "坦克", "欧拉", "哪吒", "零跑", "高合", "飞凡", "阿维塔", "MG", "五菱"]
BRANDS = sorted(set(list(CL.BRANDS) + EXTRA_BRANDS), key=len, reverse=True)
DETS = ["涉事", "目标", "拍摄", "该", "这", "那", "此", "本"]

BRAND_ALT = "|".join(re.escape(b) for b in BRANDS)
COLOR_ALT = "|".join(re.escape(c) for c in COLORS)
MODEL_RE = re.compile(r"(?:理想\s*(?:MEGA|ONE|L[6-9](?![0-9])|L系列|i[6-8])|问界\s*M[5-9]|AITO\s*问界\s*M[5-9]|特斯拉\s*Model\s?[3YSX]|(?<![A-Za-z])MEGA(?![A-Za-z])|(?<![A-Za-z])Model\s?[3YSX](?![A-Za-z]))", re.I)
BRAND_VEH_RE = re.compile(r"(?:(?P<color>" + COLOR_ALT + r")\s*)?(?P<brand>" + BRAND_ALT + r")\s*(?:的)?车(?=牌|辆|尾|头|身|$|[，,。；;])")
VEH_NOUN_RE = re.compile(r"(?:SUV|MPV|轿车|越野车|面包车|乘用车|三厢车|两厢车|小型汽车|大型汽车|小型纯电车|纯电车|新能源车|小车|机动车|车辆)(?!牌)")
ANAPHOR_RE = re.compile(r"该车辆|该车(?!主|牌)|此车|这辆车|这台车|那辆车|涉事车辆|目标车辆|前车|后车|本车|拍摄车辆|拍摄车(?!主)")
SENT_DELIMS = "。；;\n"
CLAUSE_DELIMS = "，,：:" + SENT_DELIMS

PARKING_WORDS = ("跨位", "跨压", "压在", "压线", "压过", "越线", "越出", "超出车位", "占用", "占两个", "斜停", "横跨", "停车", "车位", "泊位", "违停", "通道", "标线")


def wilson(k, n, z=1.959964):
    if not n:
        return [None, None]
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return [round(max(0.0, centre - half) * 100, 1), round(min(1.0, centre + half) * 100, 1)]


def pct(k, n):
    return round(100.0 * k / n, 1) if n else None


PUBLIC_PLATE_RE = re.compile(r"[" + PROVINCES + r"][A-Za-z]\s*[·•.\-\s]?\s*[A-Za-z0-9]{4,6}")


def redact_plates_text(text):
    return PUBLIC_PLATE_RE.sub(lambda m: mask_plate(m.group(0)), str(text or ""))


def mask_plate(s):
    """公开报告脱敏：保留省份/发牌机关字母和末位，中间打码。完整值只在本地 JSON。"""
    s = str(s or "")
    if "·" in s:
        head, rest = s.split("·", 1)
    elif len(s) > 2:
        head, rest = s[:2], s[2:]
    else:
        return s
    if len(rest) <= 2:
        return head + "·" + "*" * len(rest)
    return head + "·" + rest[0] + "*" * (len(rest) - 2) + rest[-1]


def split_numbers(raw):
    out = []
    for x in re.findall(r"\d{1,3}", raw or ""):
        v = str(int(x))
        if v != "0" and v not in out:
            out.append(v)
    return out


def clean_prefix(text, start, maxlen=20):
    pre = text[max(0, start - maxlen):start]
    cut = -1
    for ch in "，,。；;\n！？!?：:":
        i = pre.rfind(ch)
        if i > cut:
            cut = i
    if cut >= 0:
        pre = pre[cut + 1:]
    return pre


def last_hit(prefix, words):
    best_w = ""
    best_key = (-1, -1, -1)
    for w in words:
        i = prefix.rfind(w)
        if i < 0:
            continue
        key = (i + len(w), len(w), i)
        if key > best_key:
            best_key = key
            best_w = w
    return best_w


def find_plates(text, loose=False):
    rx = LOOSE_PLATE_RE if loose else PLATE_RE
    out = []
    for m in rx.finditer(text):
        if loose:
            out.append({"raw": m.group(0), "start": m.start(), "end": m.end()})
            continue
        prov, letter, rest = m.group(1), m.group(2).upper(), m.group(3).upper()
        has_digit = any(ch.isdigit() for ch in rest)
        if len(rest) in (5, 6) and has_digit:
            strength = "valid"
        elif len(rest) == 4:
            strength = "partial"
        else:
            strength = "invalid"
        out.append({"raw": m.group(0), "prov": prov, "letter": letter, "rest": rest,
                    "norm": prov + letter + rest, "display": prov + letter + "·" + rest,
                    "start": m.start(), "end": m.end(), "strength": strength})
    return out


def find_slots(text):
    hits = []
    for m in SLOT_BEFORE_RE.finditer(text):
        for v in split_numbers(m.group(1)):
            hits.append({"value": v, "raw": m.group(1), "start": m.start(), "end": m.end(), "pattern": "before"})
    for m in SLOT_AFTER_RE.finditer(text):
        for v in split_numbers(m.group(1)):
            hits.append({"value": v, "raw": m.group(1), "start": m.start(), "end": m.end(), "pattern": "after"})
    for m in SLOT_BIANHAO_RE.finditer(text):
        tail = text[m.end():m.end() + 14]
        if "车位" not in tail and "泊位" not in tail:
            continue
        for v in split_numbers(m.group(1)):
            hits.append({"value": v, "raw": m.group(1), "start": m.start(), "end": m.end(), "pattern": "bianhao"})
    hits.sort(key=lambda x: (x["start"], x["end"], x["value"]))
    out = []
    for h in hits:
        if any(o["value"] == h["value"] and h["start"] < o["end"] and o["start"] < h["end"] for o in out):
            continue
        out.append(h)
    return out


def vehicle_mentions(text):
    """返回句中具体车辆指称 [{label,start,end,kind}]；不含无限定的泛称“车辆/机动车”。"""
    raw = []
    for m in MODEL_RE.finditer(text):
        pre = clean_prefix(text, m.start(), 16)
        color = last_hit(pre, COLORS)
        label = (color or "") + re.sub(r"\s+", "", m.group(0))
        raw.append({"label": label, "start": m.start(), "end": m.end(), "kind": "model"})
    for m in BRAND_VEH_RE.finditer(text):
        if any(m.start() < x["end"] and x["start"] < m.end() for x in raw):
            continue
        color = m.group("color") or ""
        label = color + m.group("brand")
        if text[m.end():m.end() + 1] == "辆":
            label += "车辆"
        raw.append({"label": label, "start": m.start(), "end": m.end(), "kind": "brand_vehicle"})
    for m in VEH_NOUN_RE.finditer(text):
        s, e = m.span()
        if any(s < x["end"] and x["start"] < e for x in raw):
            continue
        if any(x["kind"] == "model" and 0 <= s - x["end"] <= 3 for x in raw):
            continue
        noun = m.group(0)
        generic = noun in ("机动车", "车辆")
        pre = clean_prefix(text, s, 20)
        color = last_hit(pre, COLORS)
        brand = last_hit(pre, BRANDS)
        pos = last_hit(pre, POSITIONS)
        det = last_hit(pre, DETS)
        if generic and not (color or brand or pos or det):
            continue
        label = (pos or "") + (color or "")
        if brand and brand not in label:
            label += brand
        if not label:
            label = det or ""
        label += noun
        tail = text[e:e + 16]
        pm = re.match(r"[（(]([^）)]{1,14})[）)]", tail)
        if pm and not brand:
            b2 = last_hit(pm.group(1), BRANDS)
            if b2 and b2 not in label:
                label += "（" + b2 + "）"
        raw.append({"label": label, "start": s, "end": e, "kind": "noun"})
    for m in ANAPHOR_RE.finditer(text):
        if any(m.start() < x["end"] and x["start"] < m.end() for x in raw):
            continue
        raw.append({"label": m.group(0), "start": m.start(), "end": m.end(), "kind": "anaphor"})
    raw.sort(key=lambda x: (x["start"], -(x["end"] - x["start"])))
    return raw


def sentence_bounds(text, pos):
    a = pos
    while a > 0 and text[a - 1] not in SENT_DELIMS:
        a -= 1
    b = pos
    while b < len(text) and text[b] not in SENT_DELIMS:
        b += 1
    return a, b


def clause_bounds(text, pos):
    a = pos
    while a > 0 and text[a - 1] not in CLAUSE_DELIMS:
        a -= 1
    b = pos
    while b < len(text) and text[b] not in CLAUSE_DELIMS:
        b += 1
    return a, b


def nearest_mention(mentions, pos):
    if not mentions:
        return None
    def dist(m):
        if m["start"] <= pos < m["end"]:
            return 0
        if m["end"] <= pos:
            return pos - m["end"]
        return m["start"] - pos
    return min(mentions, key=lambda m: (dist(m), 0 if m["end"] <= pos else 1, m["start"]))


def attribution_for(text, mentions, pos):
    sa, sb = sentence_bounds(text, pos)
    ca, cb = clause_bounds(text, pos)
    sent_m = [m for m in mentions if m["end"] > sa and m["start"] < sb]
    clause_m = [m for m in mentions if m["end"] > ca and m["start"] < cb]
    if clause_m:
        return nearest_mention(clause_m, pos)["label"], "clause"
    if sent_m:
        labels = {m["label"] for m in sent_m}
        if len(labels) == 1:
            return nearest_mention(sent_m, pos)["label"], "sentence_unique"
        return nearest_mention(sent_m, pos)["label"], "sentence_nearest"
    return None, "none"


def is_parking_related(text):
    t = str(text or "")
    return any(w in t for w in PARKING_WORDS) or any(v in t for v in CL.VIOLATION_VERBS)


def analyze_case(case):
    timeline = case.get("timeline") or []
    explicit_slots_by_val = defaultdict(set)
    explicit_slot_values = set()
    for fact in timeline:
        for h in find_slots(str(fact.get("text") or "")):
            explicit_slot_values.add(h["value"])
            if fact.get("frame") is not None:
                explicit_slots_by_val[h["value"]].add(int(fact["frame"]))
    claims = []
    candidate_occ = []
    partials = []
    noise = Counter()
    noise_examples = []
    for fi, fact in enumerate(timeline):
        text = str(fact.get("text") or "")
        source = str(fact.get("source") or "")
        frame = fact.get("frame")
        time_s = fact.get("time_s")
        mentions = vehicle_mentions(text)
        broad_vehicle = bool(re.search(r"车辆|机动车", text))
        plates = find_plates(text)
        slots = find_slots(text)
        valid_plate_hits = [p for p in plates if p["strength"] == "valid"]
        partial_hits = [p for p in plates if p["strength"] == "partial"]
        for p in partial_hits:
            partials.append({"case_id": case["id"], "value": p["display"], "source": source, "frame": frame, "text": text[:300]})
        valid_plates_in_fact = []
        for p in valid_plate_hits:
            subj, level = attribution_for(text, mentions, p["start"])
            occ = {"case_id": case["id"], "signal_type": "plate", "value": p["norm"], "display": p["display"],
                   "raw": p["raw"], "source": source, "frame": frame, "time_s": time_s,
                   "level": level, "subject": subj, "fact_index": fi}
            valid_plates_in_fact.append(occ)
            candidate_occ.append(occ)
        valid_slots_in_fact = []
        for h in slots:
            subj, level = attribution_for(text, mentions, h["start"])
            occ = {"case_id": case["id"], "signal_type": "slot", "value": h["value"], "display": h["value"] + "号",
                   "raw": h["raw"], "source": source, "frame": frame, "time_s": time_s,
                   "level": level, "subject": subj, "fact_index": fi, "pattern": h["pattern"]}
            valid_slots_in_fact.append(occ)
            candidate_occ.append(occ)
        # loose 正则噪声审计：没被严格 PLATE_RE 任一命中覆盖的，记噪声
        strict_spans = [(p["start"], p["end"]) for p in plates]
        for lm in find_plates(text, loose=True):
            if any(lm["start"] < e and s < lm["end"] for s, e in strict_spans):
                continue
            noise[case["id"]] += 1
            if len(noise_examples) < 8:
                noise_examples.append({"case_id": case["id"], "source": source, "frame": frame, "hit": lm["raw"]})
        direct_sigs = [o for o in valid_plates_in_fact + valid_slots_in_fact if o["level"] in ("clause", "sentence_unique")]
        weak_sigs = [o for o in valid_plates_in_fact + valid_slots_in_fact if o["level"] == "sentence_nearest"]
        any_sigs = valid_plates_in_fact + valid_slots_in_fact
        src_type = CL.source_type(source)
        claims.append({"case_id": case["id"], "fact_index": fi, "source": source, "source_type": src_type, "frame": frame,
                       "text": text, "subject_level": bool(mentions), "broad_subject_level": bool(mentions) or broad_vehicle,
                       "mentions": [m["label"] for m in mentions], "leftover_plate": bool(valid_plates_in_fact),
                       "explicit_slot": bool(valid_slots_in_fact), "direct_bound": bool(direct_sigs),
                       "any_bound": bool(direct_sigs or weak_sigs), "cooccur_bound": bool(mentions) and bool(any_sigs),
                       "parking_related": is_parking_related(text)})
    return {"claims": claims, "occurrences": candidate_occ, "partials": partials, "noise_hits": dict(noise),
            "noise_examples": noise_examples, "explicit_slot_values": sorted(explicit_slot_values, key=lambda x: int(x))}


def aggregate(cases_claims, case_ids):
    rows = [c for cid in case_ids for c in cases_claims.get(cid, [])]
    subj = [c for c in rows if c["subject_level"]]
    direct = [c for c in subj if c["direct_bound"]]
    anyb = [c for c in subj if c["any_bound"]]
    cooc = [c for c in subj if c["cooccur_bound"]]
    broad = [c for c in rows if c["broad_subject_level"]]
    broad_direct = [c for c in broad if c["direct_bound"]]
    def split(pred):
        a = [c for c in subj if pred(c)]
        return {"subject_claims": len(a), "direct_bound": sum(1 for c in a if c["direct_bound"]),
                "rate": pct(sum(1 for c in a if c["direct_bound"]), len(a))}
    return {"subject_claims": len(subj), "direct_bound": len(direct), "direct_rate": pct(len(direct), len(subj)),
            "direct_wilson95": wilson(len(direct), len(subj)),
            "any_bound": len(anyb), "any_rate": pct(len(anyb), len(subj)), "any_wilson95": wilson(len(anyb), len(subj)),
            "cooccur_bound": len(cooc), "cooccur_rate": pct(len(cooc), len(subj)), "cooccur_wilson95": wilson(len(cooc), len(subj)),
            "broad_subject_claims": len(broad), "broad_direct_bound": len(broad_direct),
            "broad_rate": pct(len(broad_direct), len(broad)), "broad_wilson95": wilson(len(broad_direct), len(broad)),
            "observed": split(lambda c: c["source_type"] in ("visual", "ocr", "asr")),
            "platform_clue": split(lambda c: c["source_type"] == "platform_clue"),
            "parking_related": split(lambda c: c["parking_related"]),
            "cases_with_direct_bound": len({c["case_id"] for c in direct}), "cases": len(case_ids)}


def build_report(snapshot, smoke_ids):
    cases = snapshot["cases"]
    analyses = {cid: analyze_case(case) for cid, case in cases.items()}
    cases_claims = {cid: a["claims"] for cid, a in analyses.items()}
    all_ids = list(cases.keys())
    per_case = {}
    for cid in all_ids:
        a = analyses[cid]
        cl = a["claims"]
        subj = [c for c in cl if c["subject_level"]]
        direct = [c for c in subj if c["direct_bound"]]
        anyb = [c for c in subj if c["any_bound"]]
        cooc = [c for c in subj if c["cooccur_bound"]]
        broad = [c for c in cl if c["broad_subject_level"]]
        per_case[cid] = {"id": cid, "title": cases[cid].get("title") or "", "source": cases[cid].get("source") or "",
                         "timeline_n": len(cl), "carocr_items": (cases[cid].get("counts") or {}).get("carocr", 0),
                         "subject_claims": len(subj), "direct_bound": len(direct), "direct_rate": pct(len(direct), len(subj)),
                         "direct_wilson95": wilson(len(direct), len(subj)),
                         "any_bound": len(anyb), "any_rate": pct(len(anyb), len(subj)),
                         "cooccur_bound": len(cooc), "cooccur_rate": pct(len(cooc), len(subj)),
                         "broad_subject_claims": len(broad), "broad_direct_bound": sum(1 for c in broad if c["direct_bound"]),
                         "broad_rate": pct(sum(1 for c in broad if c["direct_bound"]), len(broad)),
                         "parking_subject_claims": sum(1 for c in subj if c["parking_related"]),
                         "parking_direct_bound": sum(1 for c in subj if c["parking_related"] and c["direct_bound"]),
                         "explicit_slot_values": a["explicit_slot_values"], "partial_plates": [p["value"] for p in a["partials"]],
                         "noise_hits": sum(a["noise_hits"].values())}
    # 候选分组
    groups = {}
    for cid, a in analyses.items():
        for o in a["occurrences"]:
            key = (cid, o["signal_type"], o["value"])
            g = groups.setdefault(key, {"case_id": cid, "signal_type": o["signal_type"], "value": o["value"],
                                        "display": o["display"], "n": 0, "sources": Counter(), "frames": set(),
                                        "levels": Counter(), "subjects": Counter(), "patterns": Counter()})
            g["n"] += 1
            g["sources"][o["source"]] += 1
            if o["frame"] is not None:
                g["frames"].add(int(o["frame"]))
            g["levels"][o["level"]] += 1
            if o["subject"]:
                g["subjects"][o["subject"]] += 1
            if o.get("pattern"):
                g["patterns"][o["pattern"]] += 1
        # carocr 同帧数字佐证（仅对明确车位号同值同帧）
        if a["explicit_slot_values"]:
            for fact in cases[cid].get("timeline") or []:
                if fact.get("source") != "carocr" or fact.get("frame") is None:
                    continue
                for m in WEAK_NUM_RE.finditer(str(fact.get("text") or "")):
                    v = str(int(m.group(1)))
                    if v in a["explicit_slot_values"] and int(fact["frame"]) in set(explicit_frames(cases[cid], v)):
                        key = (cid, "slot", v)
                        if key in groups:
                            groups[key].setdefault("carocr_frames", set()).add(int(fact["frame"]))
                            groups[key]["sources"]["carocr"] += 1
    cand_rows = []
    for g in groups.values():
        direct_n = g["levels"].get("clause", 0) + g["levels"].get("sentence_unique", 0)
        weak_n = g["levels"].get("sentence_nearest", 0)
        verdict = "可归属（直接）" if direct_n else ("弱归属（仅最近主体）" if weak_n else "未归属")
        if g["signal_type"] == "slot" and g.get("carocr_frames"):
            verdict += " +carocr同帧佐证"
        cand_rows.append({"case_id": g["case_id"], "signal_type": g["signal_type"], "value": g["value"],
                          "display": g["display"], "n_occurrences": g["n"],
                          "sources": dict(g["sources"]), "frames": sorted(g["frames"]),
                          "carocr_frames": sorted(g.get("carocr_frames") or []),
                          "direct_occurrences": direct_n, "weak_occurrences": weak_n,
                          "subject_candidates": [{"label": k, "n": v} for k, v in g["subjects"].most_common()],
                          "verdict": verdict})
    cand_rows.sort(key=lambda x: (x["case_id"], x["signal_type"], x["value"]))
    partial_rows = []
    for cid, a in analyses.items():
        for p in a["partials"]:
            partial_rows.append(p)
    # 来源统计
    source_plate = Counter()
    source_slot = Counter()
    carocr_plate_vals = defaultdict(set)
    carocr_num_vals = defaultdict(set)
    for cid, a in analyses.items():
        for o in a["occurrences"]:
            if o["signal_type"] == "plate":
                source_plate[o["source"]] += 1
                if o["source"] == "carocr":
                    carocr_plate_vals[cid].add(o["display"])
            elif o["signal_type"] == "slot":
                source_slot[o["source"]] += 1
        for fact in cases[cid].get("timeline") or []:
            if fact.get("source") == "carocr" and find_slots(str(fact.get("text") or "")):
                for h in find_slots(str(fact.get("text") or "")):
                    carocr_num_vals[cid].add(h["value"])
    carocr_rows = []
    for cid in all_ids:
        cnt = (cases[cid].get("counts") or {}).get("carocr", 0)
        if cnt or cid in carocr_plate_vals:
            carocr_rows.append({"id": cid, "carocr_items": cnt,
                                "strict_carocr_plate_values": sorted(carocr_plate_vals.get(cid, [])),
                                "strict_carocr_explicit_slot_values": sorted(carocr_num_vals.get(cid, []))})
    all_agg = aggregate(cases_claims, all_ids)
    smoke_agg = aggregate(cases_claims, [cid for cid in all_ids if cid in set(smoke_ids)])
    noise_total = sum(sum(a["noise_hits"].values()) for a in analyses.values())
    noise_cases = sum(1 for a in analyses.values() if a["noise_hits"])
    valid_plate_groups = [x for x in cand_rows if x["signal_type"] == "plate"]
    valid_slot_groups = [x for x in cand_rows if x["signal_type"] == "slot"]
    smoke_set = set(smoke_ids)
    smoke_plates = [x for x in valid_plate_groups if x["case_id"] in smoke_set]
    data = {"generated_at": snapshot.get("fetched_at"), "snapshot": "eval/maas_snapshot_45_20261230.json",
            "definitions": {"claim": "event_pack.timeline 每条事实", "subject_claim": "claim 中出现具体车辆指称",
                            "direct_bind": "有效车牌/明确车位号所在分句有具体车辆指称，或整句只指向唯一主体",
                            "weak_bind": "整句多主体且信号分句无主体时，取最近主体（不计入严格分子）",
                            "rate": "direct_bound ÷ subject_claims"},
            "aggregate_fixed45": all_agg, "aggregate_smoke15": smoke_agg,
            "signal_overview": {"plate_groups": len(valid_plate_groups),
                                "plate_cases": len({x["case_id"] for x in valid_plate_groups}),
                                "smoke_valid_plate_cases": sorted({x["case_id"] for x in smoke_plates}),
                                "smoke_valid_plate_values": sorted({x["display"] for x in smoke_plates}),
                                "slot_groups": len(valid_slot_groups),
                                "slot_cases": len({x["case_id"] for x in valid_slot_groups}),
                                "cases_with_direct_bound": all_agg["cases_with_direct_bound"],
                                "plate_occurrences_by_source": dict(source_plate),
                                "slot_occurrences_by_source": dict(source_slot),
                                "partial_plate_cases": sorted({p["case_id"] for p in partial_rows}),
                                "loose_noise_hits": noise_total, "loose_noise_cases": noise_cases,
                                "carocr_cases_with_items": len(carocr_rows),
                                "carocr_items_total": sum(r["carocr_items"] for r in carocr_rows),
                                "strict_carocr_plate_cases": sorted(carocr_plate_vals.keys()),
                                "strict_carocr_slot_cases": sorted(carocr_num_vals.keys())},
            "per_case": per_case, "candidates": cand_rows, "partial_plates": partial_rows,
            "noise_examples": [ex for a in analyses.values() for ex in a["noise_examples"]][:30],
            "carocr_audit": carocr_rows}
    return data


def explicit_frames(case, value):
    out = []
    for fact in case.get("timeline") or []:
        if fact.get("frame") is None:
            continue
        for h in find_slots(str(fact.get("text") or "")):
            if h["value"] == value:
                out.append(int(fact["frame"]))
    return out


def fmt_ci(ci):
    if not ci or ci[0] is None:
        return "-"
    return "%.1f–%.1f%%" % (ci[0], ci[1])


def render_md(data, snapshot):
    agg = data["aggregate_fixed45"]
    sm = data["aggregate_smoke15"]
    so = data["signal_overview"]
    L = []
    L.append("# 主体绑定 A1：现成车牌/车位号命中 → 可绑定率（2026-12-30）")
    L.append("")
    L.append("> 零新数据、零模型调用：只读拉取固定集 45 的 MaaS 任务详情与 stages，复用 `claim_ledger` 口径。快照时间：" + str(data.get("generated_at") or ""))
    L.append(">")
    L.append("> 公开版对号牌中间位脱敏（如 `粤C·D***0`）；完整候选值只保留在本地 `eval/subject_binding_45_20261230.json`，不进公开仓库。")
    L.append("")
    L.append("## 0. 一句话")
    L.append("")
    L.append("现成号牌信号能覆盖 **%d/%d 条视频**，但按 claim 计严格可归属只有 **%d/%d（%.1f%%，Wilson 95%% CI %s）**；明确车位号只在 **%d 条**出现。结论：**车牌可作为争议窗口的主体绑定信号，但覆盖率不足以单独撑三档；车位号在一般样本里几乎缺席，必须先做 20–30 帧可读率小测。**" % (so["cases_with_direct_bound"], agg["cases"], agg["direct_bound"], agg["subject_claims"], agg["direct_rate"] or 0, fmt_ci(agg["direct_wilson95"]), so["slot_cases"]))
    L.append("")
    L.append("## 1. 关键发现（先看这几条）")
    L.append("")
    L.append("1. **有效车牌出现在 %d/%d 条**（共 %d 个不同号牌值）；但绝大多数来自 VLM/平台文字描述（`visual`/`frame_ocr_carvlm`/`platform_*`），**纯 `carocr` 独立轨道只在 %d 条里有号牌命中**：%s。" % (so["plate_cases"], agg["cases"], so["plate_groups"], len(so["strict_carocr_plate_cases"]), "、".join(so["strict_carocr_plate_cases"]) or "无"))
    L.append("2. **明确车位号只在 %d 条出现**：%s；纯 carocr 里没有带“车位/泊位”关键词的行，只有与 VLM 同值同帧的数字（见候选表“carocr同帧佐证”）。" % (so["slot_cases"], "、".join(sorted({x["case_id"] for x in data["candidates"] if x["signal_type"] == "slot"})) or "无"))
    L.append("3. **宽正则会造噪声**：`_probe2.py` 的宽正则（`中文+大写字母+4~6位`）在 45 条里另有 **%d 处、%d 条**非号牌命中（如 见WORLD、光MINIEV、左SHIFT）；15 smoke 的 4 条宽命中里，b5-16 是噪声，b5-49 是 4 位残缺（疑似行车记录仪水印），过严格校验的只有 **%d 条（%s）**。" % (so["loose_noise_hits"], so["loose_noise_cases"], len(so["smoke_valid_plate_cases"]), "、".join(so["smoke_valid_plate_cases"]) or "无"))
    L.append("4. **carocr 独立轨道当前只拿到 %d/%d 条任务**（%d 项）；其余任务的 MaaS stages 现在只保留 `parse`（12/28 的 45 条平台证据曾记到 551 项 OCR，但原文当时未落盘）。这不是小问题：A1 之后要把原始 stages/carocr 落盘，否则不可复现。" % (so["carocr_cases_with_items"], agg["cases"], so["carocr_items_total"]))
    L.append("5. **重复描写会抬高 claim 级绑定率**：同一号牌在 platform_scene / platform_event / visual / frame_ocr_carvlm 各写一遍，就占多条 claim。因此另报 observed-only（去掉平台线索）与弱归属上界，见 §3。" )
    L.append("")
    L.append("## 2. 口径（与评审版一致，操作化写死）")
    L.append("")
    L.append("- **claim**：`event_pack.timeline` 每条事实，与 `claim_ledger.build_claims` 同源。")
    L.append("- **主体级 claim**：claim 内出现具体车辆指称——“白色理想SUV”“银灰色理想MEGA”“深灰色丰田的车牌”“该车辆/本车/前车”等；无限定的泛称“车辆/机动车”不计入主口径（敏感性见 §3 宽口径）。")
    L.append("- **有效车牌**：合法省份简称 + 发牌机关字母 + 5/6 位字母数字且含数字；4 位按残缺单列，不进入分子；`见WORLD`/`光MINIEV` 等直接判噪声。")
    L.append("- **有效车位号**：同句明确写“NN号车位 / 车位编号NN / 编号NN的车位 / NN号泊位”。carocr 纯数字只有在同帧存在同值明确车位号时才记“同帧佐证”，不单独新增可绑定 claim。")
    L.append("- **可归属（直接）**：号牌/车位号所在分句出现具体车辆指称；或所在整句只指向唯一主体（含“该车”回指）。")
    L.append("- **弱归属（上界）**：整句有多个不同主体、信号所在分句无主体时，取最近主体；只报上界，不计入严格分子。")
    L.append("- **可绑定率** = 可直接归属的 claim ÷ 主体级 claim；同时报 Wilson 95% CI（按 claim 计，未做聚类校正）。")
    L.append("")
    L.append("## 3. 汇总结果")
    L.append("")
    L.append("| 口径 | 固定集 45 | 15 smoke 子集 |")
    L.append("|---|---:|---:|")
    def row(label, key_k, key_n, key_rate):
        def cell(a):
            k = a.get(key_k) or 0; n = a.get(key_n) or 0; r = a.get(key_rate)
            return "%d/%d（%s）" % (k, n, ("%.1f%%" % r) if r is not None else "-")
        L.append("| %s | %s | %s |" % (label, cell(agg), cell(sm)))
    L.append("| 主体级 claim 数（分母） | %d | %d |" % (agg["subject_claims"], sm["subject_claims"]))
    row("可直接归属（主口径分子/分母）", "direct_bound", "subject_claims", "direct_rate")
    row("弱归属上界（直接+最近主体）", "any_bound", "subject_claims", "any_rate")
    row("共现上界（claim 内有主体且有信号）", "cooccur_bound", "subject_claims", "cooccur_rate")
    row("宽口径主体 claim（含泛称车辆）", "broad_direct_bound", "broad_subject_claims", "broad_rate")
    L.append("")
    L.append("- 固定集主口径：**%d/%d = %.1f%%**，Wilson 95%% CI **%s**；达到 ≥1 条可归属 claim 的视频 **%d/%d**。" % (agg["direct_bound"], agg["subject_claims"], agg["direct_rate"] or 0, fmt_ci(agg["direct_wilson95"]), agg["cases_with_direct_bound"], agg["cases"]))
    L.append("- 15 smoke 子集：**%d/%d = %s**，Wilson 95%% CI **%s**；可直接归属视频 **%d/%d**。" % (sm["direct_bound"], sm["subject_claims"], ("%.1f%%" % sm["direct_rate"]) if sm["direct_rate"] is not None else "-", fmt_ci(sm["direct_wilson95"]), sm["cases_with_direct_bound"], sm["cases"]))
    for name, key in [("observed-only（visual/carocr/frame_ocr_carvlm/asr）", "observed"), ("platform_clue-only", "platform_clue"), ("停车/压线/占位相关 claim", "parking_related")]:
        a = agg[key]
        L.append("- %s：%d/%d = %s。" % (name, a["direct_bound"], a["subject_claims"], ("%.1f%%" % a["rate"]) if a["rate"] is not None else "-"))
    L.append("")
    L.append("## 4. 逐案表（固定集 45）")
    L.append("")
    L.append("| id | 主体级 claim | 可直接归属 | 严格率 | Wilson 95% | 弱归属上界 | 停车相关可归属/主体 | 有效车牌值 | 明确车位号 | carocr 项 |")
    L.append("|---|---:|---:|---:|---|---:|---:|---|---|---:|")
    for cid, r in data["per_case"].items():
        plates = sorted({mask_plate(x["display"]) for x in data["candidates"] if x["case_id"] == cid and x["signal_type"] == "plate"})
        slots = sorted({x["display"] for x in data["candidates"] if x["case_id"] == cid and x["signal_type"] == "slot"})
        L.append("| %s | %d | %d | %s | %s | %d | %d/%d | %s | %s | %d |" % (cid, r["subject_claims"], r["direct_bound"], ("%.1f%%" % r["direct_rate"]) if r["direct_rate"] is not None else "-", fmt_ci(r["direct_wilson95"]), r["any_bound"], r["parking_direct_bound"], r["parking_subject_claims"], "、".join(plates) or "-", "、".join(slots) or "-", r["carocr_items"]))
    L.append("")
    L.append("> 注：主体级 claim 很少的条目（如 1–5 条）比率波动极大，不能单独解读；主指标以合并 claim 计并带 Wilson 区间为准，但仍受同视频内 claim 相关影响。")
    L.append("")
    L.append("## 5. 车牌 → 帧 → 主体候选表")
    L.append("")
    L.append("| case | 号牌（归一） | 出现次数 | 来源 | 帧 | 主体候选（次数） | 判定 |")
    L.append("|---|---|---:|---|---|---|---|")
    for x in data["candidates"]:
        if x["signal_type"] != "plate":
            continue
        frames = ",".join(str(f) for f in x["frames"]) or "-"
        src = " / ".join("%s:%d" % (k, v) for k, v in sorted(x["sources"].items()))
        subs = "、".join("%s(%d)" % (s["label"], s["n"]) for s in x["subject_candidates"][:4]) or "-"
        L.append("| %s | %s | %d | %s | %s | %s | %s |" % (x["case_id"], mask_plate(x["display"]), x["n_occurrences"], src, frames, subs, x["verdict"]))
    L.append("")
    L.append("## 6. 车位号 → 帧 → 主体候选表")
    L.append("")
    L.append("| case | 车位号 | 出现次数 | 来源 | 帧 | carocr 同帧佐证 | 主体候选（次数） | 判定 |")
    L.append("|---|---|---:|---|---|---|---|---|")
    for x in data["candidates"]:
        if x["signal_type"] != "slot":
            continue
        frames = ",".join(str(f) for f in x["frames"]) or "-"
        src = " / ".join("%s:%d" % (k, v) for k, v in sorted(x["sources"].items()))
        cf = ",".join(str(f) for f in x["carocr_frames"]) or "-"
        subs = "、".join("%s(%d)" % (s["label"], s["n"]) for s in x["subject_candidates"][:4]) or "-"
        L.append("| %s | %s | %d | %s | %s | %s | %s | %s |" % (x["case_id"], x["display"], x["n_occurrences"], src, frames, cf, subs, x["verdict"]))
    L.append("")
    L.append("## 7. carocr 独立轨道核查")
    L.append("")
    L.append("- 当前有 carocr items 的任务：**%d/45 条，共 %d 项**。" % (so["carocr_cases_with_items"], so["carocr_items_total"]))
    L.append("- 有效号牌命中按来源（按出现次数）：%s。可见主要不是 carocr，而是 VLM 逐帧描述/平台事件/平台场景/帧 OCR 副产品在反复写同一号牌。" % "、".join("%s %d" % (k, v) for k, v in sorted(so["plate_occurrences_by_source"].items(), key=lambda kv: -kv[1])))
    L.append("- 纯 carocr 行里出现有效号牌的：**%s**；其中同一号牌有 OCR 抖动（如 鲁F·D***N / D***N / D***M / D***A），只能算候选不是确认。" % ("、".join(so["strict_carocr_plate_cases"]) or "无"))
    L.append("- 纯 carocr 行里带“车位/泊位/编号”关键词的：**%s**；i-14a12885 的 03/05 与 b5-55 的 191/192 是裸数字，但与同帧 VLM 明确车位号同值，列入候选表“同帧佐证”。" % ("无" if not so["strict_carocr_slot_cases"] else "、".join(so["strict_carocr_slot_cases"])))
    L.append("- 12/28 的 `results_sum45_multisource` 记录过 45/45 OCR 通道、合计 551 项，但只存了计数没存原文；本轮只读重拉时 27/45 的 stages 只剩 `parse`。**原始 carocr 必须落盘，否则 45 条不可复算。**")
    L.append("")
    L.append("## 8. 残缺与噪声（不进分子）")
    L.append("")
    if data["partial_plates"]:
        L.append("- 残缺号牌：")
        for p in data["partial_plates"]:
            L.append("  - %s `%s`（%s 帧%s）：%s" % (p["case_id"], p["value"], p["source"], p["frame"], p["text"][:110].replace("\n", " ")))
    else:
        L.append("- 残缺号牌：无")
    L.append("- 宽正则额外噪声：**%d 处 / %d 条**；示例（最多 12 个）：" % (so["loose_noise_hits"], so["loose_noise_cases"]))
    ex = data["noise_examples"][:12]
    if ex:
        L.append("  - " + "；".join("%s「%s」" % (e["case_id"], e["hit"]) for e in ex))
    L.append("")
    L.append("## 9. 结论与下一步（按优先级）")
    L.append("")
    L.append("1. **车牌信号可用但稀疏**：45 条里只有 %d 条出现有效车牌，严格 claim 可绑定率 %.1f%%。它适合作为“争议窗口三源仲裁”的一票，不适合单独驱动三档；先把原始 carocr 落盘并补 45 条全量快照。" % (so["plate_cases"], agg["direct_rate"] or 0))
    L.append("2. **车位号当前不可作为通用信号**：45 条现成证据里只有 %d 条有明确车位号；支持评审结论“先做 20–30 帧车位号可读率小测，不可读不进管线”。" % so["slot_cases"])
    L.append("3. **A2 离线 A/B 的输入已就绪**：争议/多车案优先取 %s；这些案子的号牌/车位号候选与来源已在上表，可直接做“仅全景 vs 全景+争议 crop”的主体绑定正确率与冲突弃权率对比。" % "、".join(sorted({x["case_id"] for x in data["candidates"] if len(x["subject_candidates"]) > 1 or x["verdict"].startswith("弱")})[:12]))
    L.append("4. **噪声必须先过格式+归属校验**：宽正则会多出 %d 处伪命中；A1 之后的自动绑定不能直接拿正则命中当绑定。" % so["loose_noise_hits"])
    L.append("")
    return redact_plates_text("\n".join(L) + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", default=os.path.join(HERE, "maas_snapshot_45_20261230.json"))
    ap.add_argument("--out-json", default=os.path.join(HERE, "subject_binding_45_20261230.json"))
    ap.add_argument("--out-md", default=os.path.join(ROOT, "主体绑定-现成信号可绑定率-20261230.md"))
    args = ap.parse_args(argv)
    snapshot = json.load(open(args.snapshot, encoding="utf-8"))
    smoke_path = os.path.join(HERE, "results_sum45_v11_frame_refs", "results.jsonl")
    smoke_ids = []
    if os.path.exists(smoke_path):
        smoke_ids = [json.loads(l)["id"] for l in open(smoke_path, encoding="utf-8") if l.strip()]
    data = build_report(snapshot, smoke_ids)
    json.dump(data, open(args.out_json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    md = render_md(data, snapshot)
    open(args.out_md, "w", encoding="utf-8").write(md)
    agg = data["aggregate_fixed45"]
    print("cases=%d subject_claims=%d direct_bound=%d rate=%s%% wilson=%s cases_bound=%d" % (agg["cases"], agg["subject_claims"], agg["direct_bound"], agg["direct_rate"], fmt_ci(agg["direct_wilson95"]), agg["cases_with_direct_bound"]))
    print("smoke15:", json.dumps(data["aggregate_smoke15"], ensure_ascii=False)[:400])
    print("signals:", json.dumps(data["signal_overview"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
