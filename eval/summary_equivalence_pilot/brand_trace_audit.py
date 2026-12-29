# -*- coding: utf-8 -*-
"""品牌点名可追溯性审计（v11 摘要 x 事件包帧级事实）。

用法：
    python eval/summary_equivalence_pilot/brand_trace_audit.py

产出（与本脚本同目录）：
    brand_trace_audit.json / brand_trace_audit.csv（UTF-8-SIG）

审计口径（任务书给定规则）：
    证据卡必须能追到具体帧和依据，否则摘要只能写外观、不点品牌。

对每条 case、每个品牌：
  1) 摘要（v11）是否点名（分词命中即算，理想进行曲 计 理想，华为智界 计 华为+智界）；
  2) 该品牌在本条事件包里是否有 带 frame（非 null）的视觉/OCR 事实 支撑：
     视觉/OCR 来源 = {visual, carocr, frame_ocr_carvlm, ocr}；
     仅标题(title_metadata)/平台线索(platform_event/platform_scene)/口播(asr，
     或视觉事实正文本身只是在转述 受访者回答/文案/字幕) 不算帧级依据；
  3) 平台 brand_mentions / event_pack.brand_candidates 的 status 与 evidence
     （evidence 为空串时页面渲染成 未提供可见依据）；
  4) traceable：有帧级视觉/OCR 事实=是；只有标题/平台线索/用户口播=否。
"""
import csv
import json
import re
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RESULTS = ROOT / 'eval' / 'results_sum45_v11_frame_refs' / 'results.jsonl'
AB15 = ROOT / 'v11-ab15.json'
OUT_JSON = HERE / 'brand_trace_audit.json'
OUT_CSV = HERE / 'brand_trace_audit.csv'

# ---- 品牌词表：任务书 27 个核心词 + 数据中实际出现的 2 个扩展词 ----
BRANDS_CORE = [
    '华为', '智界', '小鹏', '蔚来', '极氪', '特斯拉', '理想', '比亚迪', '长安', '路虎',
    '日产', '奔驰', '宝马', '奥迪', '大众', '丰田', '本田', '吉利', '问界', '小米',
    '五菱', '别克', '奇瑞', '埃安', '深蓝', '岚图', '领克',
]
BRANDS_EXTRA = ['腾势', '凯迪拉克']
BRANDS = BRANDS_CORE + BRANDS_EXTRA

VIS_SOURCES = {'visual', 'carocr', 'frame_ocr_carvlm', 'ocr'}

# 强标识依据：车标/尾标/字标/铭牌/LOGO —— 可支撑 确认 级别
STRONG_ID = ['车标', '品牌标', '尾标', '字标', '铭牌', '标识', 'logo', 'LOGO', 'Logo', '字样']
# 外观依据：造型/车身/灯组/内饰/中控 —— 只支撑 疑似（依据：外观）
APPEARANCE = ['造型', '外观', '轮廓', '灯带', '尾灯', '日行灯', '贯穿式', '车身', '涂装',
              '配色', '拼色', '车头', '车尾', '前脸', '格栅', '灯组', '轮毂', '方向盘',
              '内饰', '中控', '大屏', '屏幕', '界面', '溜背', 'MPV', 'SUV', '轿跑',
              'L6', 'L7', 'L8', 'L9', 'M5', 'M7', 'MEGA', 'X9', 'ET7', 'L系列', '型号']
# 口播/文案转述标记
SPEECH_MARKS = ['受访者回答', '回答自己', '回答所驾', '口播', '说道', '画外音', '旁白',
                '受访者称', '表示', '配文', '文案指向', '字幕', '提问']
# 否定/纯标签标记（供人工查阅的语义清单，判定在 classify_mention 内按正则完成）
NEG_MARKS = ['未出现', '未发现', '未见', '没有出现', '无任何', '不存在', '仅来自',
             '纯标签', '标签嫁接', '无直接视觉证据', '未经视觉确认']


def load_cases():
    rows = []
    with RESULTS.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    ab = json.loads(AB15.read_text(encoding="utf-8"))
    ab_map = {c.get("id"): c for c in (ab.get("cases") or [])}
    return rows, ab, ab_map


def has_brand(text, brand):
    """品牌命中判断；排除 长安区/长安街 这类地名误判。"""
    if brand not in text:
        return False
    if brand != "长安":
        return True
    for m in re.finditer("长安", text):
        nxt = text[m.end():m.end() + 1]
        if nxt in "区街路镇县道":
            continue
        return True
    return False

def split_clauses(text):
    """按 句号/分号/换行 切句，返回 [(start, end, clause)]。"""
    spans = []
    start = 0
    for m in re.finditer(r"[。；\n]", text):
        if m.start() > start:
            spans.append((start, m.start(), text[start:m.start()]))
        start = m.end()
    if start < len(text):
        spans.append((start, len(text), text[start:]))
    return spans


USER_TAG = ["用户", "账号", "博主", "发布者", "昵称", "作者"]
LABEL_TAG = ["口播", "配文", "标题", "话题标签", "标签", "称", "暗示", "提及",
             "回答", "自称", "受访者"]


def classify_mention(clause, brand, pos):
    """判一条提及的语义：username / hashtag / negated / speech_label / positive。

    注意："疑似X，但车标不可辨识、品牌判断未经确认" 仍算 positive（是断言+免责），
    只有"未出现/没有该品牌车辆"这类不出现否定才判 negated。
    """
    before = clause[max(0, pos - 2):pos]
    head = clause[max(0, pos - 30):pos]
    tail = clause[pos + len(brand): pos + len(brand) + 30]
    # 昵称/账号名里的品牌字（如 用户"这也太理想了"）
    if any(k in head for k in USER_TAG) and any(q in head[-14:] for q in ['"', '\u201c', '\u300c']):
        return "username"
    if before.endswith("#"):
        return "hashtag"
    seg = clause[:pos]
    # 真正的不出现否定：未出现/没有出现 X；X 未出现在画面
    if re.search(r"(未|没有|无|未见|不存在)(出现|发现|见|呈现|拍到)[^。；，]{0,14}$", seg):
        return "negated"
    if re.search(r"(无|没有|未见|未发现)(任何)?[^。；，]{0,6}$", seg):
        return "negated"
    if re.search(r"^[^。；，]{0,18}(未|没有|无)(出现|呈现|拍到)", tail):
        return "negated"
    if re.search(r"^[^。；，]{0,26}(均未|并未|未在画面|未在视频|仅来自口播|仅来自标题)", tail):
        return "negated"
    # 整句由"据发布者标题描述/配文/口播"统领，则句内品牌都算标签/口播指向
    if any(k in clause[:14] for k in ["标题", "配文", "口播", "博主", "发布者", "账号", "线索称"]):
        return "speech_label"
    if any(k in head[-16:] for k in LABEL_TAG):
        return "speech_label"
    return "positive"


def is_speech_fact(text):
    has_speech = any(k in text for k in SPEECH_MARKS)
    has_appear = any(k in text for k in APPEARANCE + STRONG_ID)
    return has_speech and not has_appear


def appearance_of(text):
    strong = [k for k in STRONG_ID if k in text]
    weak = [k for k in APPEARANCE if k in text]
    if strong:
        return "A_strong", strong + weak
    if weak:
        return "A_weak", weak
    return "B_mention", []


def extract_basis_claims(summary, brand):
    """从摘要里抓该品牌自称的外观依据短语，拆成可逐字比对的词块。"""
    claims = []
    for s, e, clause in split_clauses(summary):
        if brand not in clause:
            continue
        for m in re.finditer(r"依据[:：]([^）)，。；]{2,40})", clause):
            claims.append(m.group(1).strip())
        for m in re.finditer(r"(?:具备|具有|带有|采用)([^，。；）]{2,40}?)(?:的)?(?:外观特征|特征|造型)", clause):
            claims.append(m.group(1).strip())
    toks = []
    for c in claims:
        for part in re.split(r"[、,，/]", c):
            part = part.strip()
            if len(part) >= 2:
                toks.append(part)
    uniq = []
    for t in toks:
        if t not in uniq:
            uniq.append(t)
    return claims, uniq


def basis_match(tokens, fact_text):
    if not tokens or not fact_text:
        return None, []
    hit = [t for t in tokens if t in fact_text]
    return bool(hit), hit

def collect_facts(case, brand):
    """收集本条事件包里提到该品牌的事实，区分帧级视觉/口播/标题/平台。"""
    out = []
    for t in (case.get("event_pack") or {}).get("timeline") or []:
        text = str(t.get("text") or "")
        if not has_brand(text, brand):
            continue
        src = str(t.get("source") or "")
        out.append(OrderedDict([
            ("layer", "event_pack.timeline"),
            ("source", src),
            ("frame", t.get("frame")),
            ("time_s", t.get("time_s")),
            ("text", text),
            ("frame_level", t.get("frame") is not None and src in VIS_SOURCES),
            ("speech", is_speech_fact(text)),
        ]))
    for f in ((case.get("summary") or {}).get("machine_facts") or []):
        text = str(f.get("text") or "")
        if not has_brand(text, brand):
            continue
        src = str(f.get("source") or "")
        out.append(OrderedDict([
            ("layer", "summary.machine_facts"),
            ("slot", f.get("slot")),
            ("source", src),
            ("frame", f.get("frame")),
            ("time_s", f.get("time_s")),
            ("text", text),
            ("frame_level", f.get("frame") is not None and src in VIS_SOURCES),
            ("speech", is_speech_fact(text)),
        ]))
    return out


def platform_view(case, brand):
    cand = None
    for c in (case.get("event_pack") or {}).get("brand_candidates") or []:
        names = [str(x) for x in (c.get("brands") or [])]
        if brand in names or brand in str(c.get("raw") or ""):
            cand = c
            break
    mentions = []
    for m in (case.get("platform_evidence") or {}).get("brand_mentions") or []:
        names = [str(x) for x in (m.get("brands") or [])]
        if brand in names or brand in str(m.get("raw") or ""):
            mentions.append(m)
    raw_ev = [str(m.get("evidence") or "") for m in mentions]
    status = str(cand.get("status")) if cand else "absent"
    ev = str(cand.get("evidence")) if cand else "未提供可见依据"
    raw_empty = bool(mentions) and all(e == '' for e in raw_ev)
    return OrderedDict([
        ("status", status),
        ("evidence", ev),
        ("raw", str(cand.get("raw")) if cand else ""),
        ("platform_mention_n", len(mentions)),
        ("platform_raw_evidence", raw_ev),
        ("platform_raw_evidence_empty", raw_empty),
    ])


def short(text, n=80):
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    return t[:n]


def audit_case(case, ab_case):
    summary = str((((ab_case or {}).get("v11")) or ((case.get("summary") or {}).get("human_summary")) or ""))
    spans = split_clauses(summary)
    named = [b for b in BRANDS if has_brand(summary, b)]
    seen = set()
    for t in (case.get("event_pack") or {}).get("timeline") or []:
        text = str(t.get("text") or "")
        for b in BRANDS:
            if has_brand(text, b):
                seen.add(b)
    for f in ((case.get("summary") or {}).get("machine_facts") or []):
        text = str(f.get("text") or "")
        for b in BRANDS:
            if has_brand(text, b):
                seen.add(b)
    for c in (case.get("event_pack") or {}).get("brand_candidates") or []:
        for b in [str(x) for x in (c.get("brands") or [])]:
            if b in BRANDS:
                seen.add(b)
    rows = []
    for brand in BRANDS:
        cited = has_brand(summary, brand)
        if not cited and brand not in seen:
            continue
        mentions = []
        for s, e, clause in spans:
            for m in re.finditer(re.escape(brand), clause):
                kind = classify_mention(clause, brand, m.start())
                mentions.append(OrderedDict([
                    ("kind", kind),
                    ("clause", short(clause, 120)),
                    ("offset", s + m.start()),
                ]))
        pos = [m for m in mentions if m['kind'] == 'positive']
        neg = [m for m in mentions if m['kind'] == 'negated']
        tag = [m for m in mentions if m['kind'] == 'hashtag']
        label = [m for m in mentions if m['kind'] in ('speech_label', 'username')]
        polarity = "none"
        if pos and neg:
            polarity = "positive_caveated"
        elif pos:
            polarity = "positive"
        elif neg:
            polarity = "negated"
        elif label:
            polarity = "label_or_speech"
        elif tag:
            polarity = "hashtag_only"
        facts = collect_facts(case, brand)
        visual_ok = [f for f in facts if f['frame_level'] and not f['speech']]
        visual_sp = [f for f in facts if f['frame_level'] and f['speech']]
        nonvis = [f for f in facts if not f['frame_level']]
        grade = "D_none"
        best = None
        frames = []
        times = []
        if visual_ok:
            scored = []
            for f in visual_ok:
                g, keys = appearance_of(f['text'])
                rank = 0 if g == 'A_strong' else (1 if g == 'A_weak' else 2)
                scored.append((rank, -len(f['text']), g, f))
            scored.sort(key=lambda x: (x[0], x[1]))
            grade = scored[0][2]
            best = scored[0][3]
            for f in visual_ok:
                if f['frame'] not in frames:
                    frames.append(f['frame'])
                    times.append(f['time_s'])
        elif visual_sp:
            grade = "C_speech"
            best = visual_sp[0]
        elif nonvis:
            grade = "C_nonvisual"
            best = nonvis[0]
        traceable = grade in ('A_strong', 'A_weak', 'B_mention')
        plat = platform_view(case, brand)
        frames_s = ';'.join(str(x) for x in frames)
        times_s = ';'.join(str(x) for x in times)
        if traceable:
            fact_text = short(best['text'], 80)
        elif best is not None:
            fact_text = '[%s] %s' % (best.get('source'), short(best['text'], 80))
        else:
            fact_text = ""
        claims, basis_tokens = extract_basis_claims(summary, brand)
        basis_hit, basis_hit_tokens, basis_hit_fact = False, [], None
        for f in visual_ok:
            h, hit = basis_match(basis_tokens, f['text'])
            if h:
                basis_hit, basis_hit_tokens, basis_hit_fact = True, hit, f
                break
        # 引用帧自证：best_fact 引用的帧，同帧 timeline 视觉正文是否也提到该品牌
        self_ok = None
        if best is not None and traceable:
            same = [t for t in (case.get('event_pack') or {}).get('timeline') or []
                    if t.get('frame') == best.get('frame') and brand in str(t.get('text') or '')]
            self_ok = bool(same)
        if not cited:
            rule = "n/a:摘要未点名"
        elif grade in ('A_strong', 'A_weak'):
            rule = "keep_suspected_with_frame:保留「疑似X(依据:帧+外观/车标)」"
        elif grade == 'B_mention':
            rule = "keep_suspected_frame_only:只保留「疑似X」,不得写外观依据"
        elif grade == 'C_speech':
            rule = "keep_speech_only:只能写「口播/文案自称X」,不得写外观依据"
        elif polarity == 'positive_caveated':
            rule = "keep_caveat_only:保留但须紧跟「仅来自口播/标题,未经视觉确认」"
        elif polarity == 'negated':
            rule = "keep_negation:可保留否定表述(画面未出现该品牌车辆)"
        elif polarity == 'hashtag_only':
            rule = "keep_hashtag_only:仅可写「标题话题标签#X」,不得写外观依据"
        elif polarity == 'label_or_speech':
            rule = "keep_label_only:仅可写「标题/口播指向」,不得写外观依据"
        else:
            rule = "drop_brand_appearance_only:只能写外观,不得点名"
        if grade in ('A_strong', 'A_weak') and basis_tokens and not basis_hit:
            rule = rule + ';WARN:摘要自称依据未在帧内事实逐字出现,须改写为帧内原文'
        rows.append(OrderedDict([
            ("case_id", case.get("id")),
            ("brand", brand),
            ("cited_in_v11", cited),
            ("summary_polarity", polarity),
            ("mention_kinds", OrderedDict([("positive", len(pos)), ("negated", len(neg)), ("hashtag", len(tag))])),
            ("mentions", mentions[:6]),
            ("platform_status", plat["status"]),
            ("platform_evidence", plat["evidence"]),
            ("platform_raw_evidence_empty", plat["platform_raw_evidence_empty"]),
            ("platform_raw", plat["raw"]),
            ("evidence_grade", grade),
            ("traceable", traceable),
            ("frames", frames),
            ("time_s", times),
            ("fact_count", OrderedDict([
                ("frame_visual", len(visual_ok)),
                ("frame_visual_speech", len(visual_sp)),
                ("non_visual", len(nonvis)),
            ])),
            ("best_fact", (OrderedDict([
                ("layer", best.get("layer")),
                ("source", best.get("source")),
                ("slot", best.get("slot")),
                ("frame", best.get("frame")),
                ("time_s", best.get("time_s")),
                ("text", best.get("text")),
            ]) if best is not None else None)),
            ("frames_s", frames_s),
            ("times_s", times_s),
            ("fact_text", fact_text),
            ("summary_basis_claims", claims),
            ("basis_tokens", basis_tokens),
            ("basis_tokens_hit", basis_hit_tokens),
            ("basis_verbatim_in_frame_fact", basis_hit),
            ("basis_hit_fact_frame", (basis_hit_fact or {}).get("frame")),
            ("best_fact_frame_self_consistent", self_ok),
            ("rule_hit", rule),
        ]))
    return OrderedDict([
        ("case_id", case.get("id")),
        ("title", str(case.get("title") or "")[:60]),
        ("summary_chars", len(summary)),
        ("named_in_summary", named),
        ("brand_candidates", (case.get("event_pack") or {}).get("brand_candidates") or []),
        ("platform_brand_mentions", (case.get("platform_evidence") or {}).get("brand_mentions") or []),
        ("machine_facts_brands_models", [f for f in ((case.get("summary") or {}).get("machine_facts") or [])
                                          if f.get("slot") == "brands_models"]),
        ("rows", rows),
    ])


def b5_16_deep_dive(cases):
    """b5-16 专项：四个候选品牌的机器事实/帧位/证据卡数据链。"""
    case = None
    for c in cases:
        if c["case_id"] == "b5-16":
            case = c
            break
    if case is None:
        return None
    out = OrderedDict()
    out["machine_facts_brands_models"] = case["machine_facts_brands_models"]
    out["brand_candidates"] = case["brand_candidates"]
    out["platform_brand_mentions"] = case["platform_brand_mentions"]
    per = OrderedDict()
    for r in case["rows"]:
        per[r["brand"]] = OrderedDict([
            ("cited_in_v11", r["cited_in_v11"]),
            ("summary_polarity", r["summary_polarity"]),
            ("frame_visual_fact_n", r["fact_count"]["frame_visual"]),
            ("frames", r["frames"]),
            ("time_s", r["time_s"]),
            ("best_fact_frame", (r["best_fact"] or {}).get("frame")),
            ("best_fact_text", short((r["best_fact"] or {}).get("text"), 80)),
            ("evidence_grade", r["evidence_grade"]),
            ("traceable", r["traceable"]),
            ("platform_status", r["platform_status"]),
            ("platform_evidence", r["platform_evidence"]),
            ("platform_raw_evidence_empty", r["platform_raw_evidence_empty"]),
            ("machine_facts_has_brand", any(r["brand"] in str(f.get("text") or "")
                                            and f.get("frame") is not None
                                            for f in case["machine_facts_brands_models"])),
            ("rule_hit", r["rule_hit"]),
        ])
    out["per_brand"] = per
    out["verdict"] = OrderedDict([
        ("machine_facts_can_carry_appearance_and_frame", True),
        ("only_brand_with_machine_fact", [b for b, v in per.items() if v["machine_facts_has_brand"]]),
        ("brands_traceable_in_event_pack_but_missing_in_machine_facts",
         [b for b, v in per.items() if v["traceable"] and not v["machine_facts_has_brand"]]),
    ])
    return out


def summarize(cases, ab):
    rows = [r for c in cases for r in c["rows"]]
    cited = [r for r in rows if r['cited_in_v11']]
    pos = [r for r in cited if r['summary_polarity'] == 'positive']
    cav = [r for r in cited if r['summary_polarity'] == 'positive_caveated']
    lab = [r for r in cited if r['summary_polarity'] == 'label_or_speech']
    neg = [r for r in cited if r['summary_polarity'] in ('negated', 'hashtag_only')]
    claimed = pos + cav + lab
    lacking = [r for r in claimed if not r['traceable']]
    lacking_assertion = [r for r in pos if not r['traceable']]
    lacking_caveat = [r for r in cav if not r['traceable']]
    lacking_label = [r for r in lab if not r['traceable']]
    frame_no_appear = [r for r in claimed if r['evidence_grade'] == 'B_mention']
    traceable = [r for r in claimed if r['traceable']]
    no_mf = [r for r in traceable
             if not any(r['brand'] in str(f.get('text') or '') and f.get('frame') is not None
                        for c in cases if c['case_id'] == r['case_id']
                        for f in c['machine_facts_brands_models'])]
    grades = OrderedDict()
    for r in cited:
        grades[r['evidence_grade']] = grades.get(r['evidence_grade'], 0) + 1
    ev_empty = [r for r in rows if r['platform_raw_evidence_empty']]
    not_named_but_strong = [r for r in rows if (not r['cited_in_v11']) and r['evidence_grade'] == 'A_strong']
    # 可疑错配：摘要点名的品牌无帧级依据，而同一条里"未点名"的品牌有 A_strong 帧级证据
    misattr = []
    by_case = {c['case_id']: c for c in cases}
    for r in lacking:
        case = by_case.get(r['case_id']) or {}
        others = [x for x in (case.get('rows') or [])
                  if (not x['cited_in_v11']) and x['evidence_grade'] == 'A_strong']
        if others:
            misattr.append(OrderedDict([
                ('case_id', r['case_id']),
                ('named_without_evidence', r['brand']),
                ('evidence_brands_not_named', [o['brand'] for o in others]),
                ('evidence_frames', others[0]['frames']),
                ('evidence_fact', short((others[0].get('best_fact') or {}).get('text'), 80)),
            ]))
    lacking_cases = OrderedDict()
    for r in lacking:
        lacking_cases.setdefault(r['case_id'], []).append(r['brand'])
    no_mf_cases = OrderedDict()
    for r in no_mf:
        no_mf_cases.setdefault(r['case_id'], []).append(r['brand'])
    return OrderedDict([
        ("case_n", len(cases)),
        ("brand_row_n", len(rows)),
        ("cited_row_n", len(cited)),
        ("cited_positive_assert_n", len(pos)),
        ("cited_positive_caveated_n", len(cav)),
        ("cited_label_or_speech_n", len(lab)),
        ("cited_negated_or_hashtag_n", len(neg)),
        ("traceable_yes_n", len(traceable)),
        ("traceable_no_n", len(lacking)),
        ("grade_distribution_cited", grades),
        ("frame_level_but_only_suspected_n", len(frame_no_appear)),
        ("brand_without_frame_evidence_n", len(lacking)),
        ("brand_without_frame_evidence_cases", lacking_cases),
        ("brand_without_frame_evidence_case_n", len(lacking_cases)),
        ("assertion_without_frame_evidence_n", len(lacking_assertion)),
        ("assertion_without_frame_evidence", [(r["case_id"], r["brand"]) for r in lacking_assertion]),
        ("caveated_without_frame_evidence_n", len(lacking_caveat)),
        ("caveated_without_frame_evidence", [(r["case_id"], r["brand"]) for r in lacking_caveat]),
        ("label_only_without_frame_evidence_n", len(lacking_label)),
        ("label_only_without_frame_evidence", [(r["case_id"], r["brand"]) for r in lacking_label]),
        ("traceable_but_absent_in_machine_facts_n", len(no_mf)),
        ("traceable_but_absent_in_machine_facts_cases", no_mf_cases),
        ("platform_evidence_empty_n", len(ev_empty)),
        ("platform_evidence_empty_cases", sorted({r["case_id"] for r in ev_empty})),
        ("not_named_but_strong_evidence", [(r["case_id"], r["brand"]) for r in not_named_but_strong]),
        ("possible_misattribution", misattr),
    ])


RULE_TEXT = "".join((
    "品牌点名三档规则（写摘要前逐品牌自查）："
    "（1）帧级车标/尾标/字标/铭牌/LOGO 事实 → 可写「确认/可辨识为X」，必须给出具体帧号+时间；"
    "（2）只有帧级外观特征（造型、灯带、尾灯、涂装、拼色、内饰、中控界面）→ 只能写"
    "「疑似X（依据：外观特征），车标不可辨识，品牌未经确认」，也必须带帧号；"
    "（3）只有标题/话题标签/平台线索/用户口播，或事件包里没有任何含该品牌的帧级视觉/OCR 事实 →"
    "摘要不得出现该品牌名，只写外观（颜色+车身型式+数量+动作+帧号）；确需交代来源时写成"
    "「发布者标题标注#X，画面未见该品牌车辆」，不得写成外观推断。"
    "反查要求：摘要中每个品牌名都必须能在同一 case 的 machine_facts 中命中一条 frame 非 null 的",
    "视觉/OCR 事实；命中不了的品牌一律降级为外观描述。",
    "证据卡要求：平台 brand_mentions 的 evidence 为空串时，应显示「平台未提供逐条依据（仅标题/平台摘要提及）」，",
    "不能显示为「未提供可见依据」，否则与摘要的帧级依据自相矛盾。",
))

RECOMMENDATIONS = [
    "摘要侧：先跑本审计的 drop_brand_appearance_only 行，把无帧级依据的品牌名改成外观描述（颜色+车身型式+动作+帧号）。",
    "抽取侧：traceable_but_absent_in_machine_facts 行说明摘要用了帧级依据但 machine_facts 没收录，",
    "应把 timeline 里的该帧事实同步进 machine_facts（补，而不是删摘要）；b5-16 的小鹏/蔚来/极氪/特斯拉即此类。",
    "证据卡侧：v11_page_metrics.brand_trace() 目前只用 machine_facts 对齐品牌，建议同时回看 event_pack.timeline",
    "（visual/carocr/frame_ocr_carvlm 且 frame 非 null），并把命中的帧号与依据原文一起渲染。",
    "平台侧：video_evidence.py 中 brand_candidates 的 evidence 由 bundle.brand_mentions[].evidence 直出，",
    "该字段在平台返回里普遍为空串，导致全部候选落到「未提供可见依据」，需在构建时区分 空串(平台未提供)/有待核依据 两种状态。",
]


def main():
    cases_raw, ab, ab_map = load_cases()
    cases = [audit_case(c, ab_map.get(c.get('id'))) for c in cases_raw]
    stats = summarize(cases, ab)
    b516 = b5_16_deep_dive(cases)
    doc = OrderedDict()
    doc['audit'] = 'brand_trace_audit'
    doc['generated_at'] = datetime.now(timezone.utc).astimezone().isoformat(timespec='seconds')
    doc['inputs'] = OrderedDict([
        ('results', str(RESULTS.relative_to(ROOT)).replace('\\', '/')),
        ('ab15', str(AB15.relative_to(ROOT)).replace('\\', '/')),
    ])
    doc['brand_lexicon'] = OrderedDict([
        ('core', BRANDS_CORE),
        ('extended', BRANDS_EXTRA),
        ('match', '子串命中即算，不做消歧：华为智界 同时算 华为 与 智界；理想进行曲 算 理想'),
    ])
    doc['evidence_rule'] = OrderedDict([
        ('frame_level_sources', sorted(VIS_SOURCES)),
        ('non_frame_sources', ['title_metadata', 'platform_event', 'platform_scene', 'asr', 'audio']),
        ('appearance_keywords', APPEARANCE),
        ('strong_id_keywords', STRONG_ID),
        ('speech_markers', SPEECH_MARKS),
        ('grades', OrderedDict([
            ('A_strong', '帧级视觉/OCR事实 + 车标/尾标/字标/铭牌/LOGO 依据'),
            ('A_weak', '帧级视觉/OCR事实 + 仅外观特征依据'),
            ('B_mention', '帧级视觉/OCR事实，但正文只是疑似提及，无独立外观依据'),
            ('C_speech', '只有帧级事实里转述的口播/文案，无外观依据'),
            ('C_nonvisual', '只有标题/平台线索/无 frame 的事实'),
            ('D_none', '事件包里没有该品牌的任何事实'),
        ])),
        ('traceable', 'A_strong/A_weak/B_mention = 是；C_*/D_none = 否'),
    ])
    doc['totals'] = stats
    doc['rule_text'] = RULE_TEXT
    doc['recommendations'] = RECOMMENDATIONS
    doc['cases'] = cases
    doc['b5_16_deep_dive'] = b516
    OUT_JSON.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding='utf-8')
    cols = ['case_id', 'brand', 'cited_in_v11', 'platform_status', 'platform_evidence',
            'frames', 'time_s', 'fact_text', 'traceable', 'rule_hit']
    with OUT_CSV.open('w', encoding='utf-8-sig', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        for c in cases:
            for r in c['rows']:
                ev = r['platform_evidence']
                if r['platform_raw_evidence_empty']:
                    ev = ev + ' （平台原始 evidence=空串，页面即显示为：未提供可见依据）'
                w.writerow([
                    r['case_id'], r['brand'],
                    'yes' if r['cited_in_v11'] else 'no',
                    r['platform_status'], ev,
                    r['frames_s'], r['times_s'], r['fact_text'],
                    'yes' if r['traceable'] else 'no',
                    r['rule_hit'],
                ])
    print('[ok] json:', OUT_JSON)
    print('[ok] csv :', OUT_CSV)
    payload = {k: v for k, v in stats.items()
               if k not in ('lacking_frame_evidence_cases',
                            'traceable_but_absent_in_machine_facts_cases')}
    print('[totals]', json.dumps(payload, ensure_ascii=False))
    print('[b5-16]', json.dumps(b516['verdict'], ensure_ascii=False))


if __name__ == '__main__':
    main()
