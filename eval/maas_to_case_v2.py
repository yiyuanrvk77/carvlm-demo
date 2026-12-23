# -*- coding: utf-8 -*-
"""MaaS analysis -> 事件级 schema v2 适配器（一条内容 -> N 个主体）。

输入：GET /api/v1/tasks/{task_id} 的 result
输出：evidence_event_schema_v2 里的 case 对象

只能做“结构映射”，不能凭空补品牌：
  · entities.brands 里有几个品牌 -> subjects 里就有几个“候选主体”
  · violations[].subject 是自然语言，映射成 subject_id 只能靠描述串匹配，匹配不上标 null
  · 品牌证据来源用 modelname_map 在 facts/scenes 文本里找型号字
"""
from __future__ import annotations

import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from modelname_map import match_all  # noqa: E402


def _analysis(res):
    a = res.get("analysis")
    if isinstance(a, str):
        try: return json.loads(a)
        except Exception: return {}
    return a or {}


_CAR_KW = ("SUV", "轿车", "MPV", "皮卡", "车头", "车尾", "车身", "车标", "车辆")
_STORE_KW = ("门店", "4S", "展厅", "充电站", "场站", "店铺")
_PERSON_KW = ("驾驶员", "司机", "乘客", "车主", "行人", "男子", "女子", "人员", "顾客", "技师")


def _entity_type_of(desc: str) -> str:
    """先车后店后人：因为 vehicle 描述里常出现“车主”，不能只按关键词先后。"""
    if not desc:
        return "环境/其他"
    car = any(k in desc for k in _CAR_KW)
    store = any(k in desc for k in _STORE_KW)
    person = any(k in desc for k in _PERSON_KW)
    if store and not car:
        return "门店"
    if car:
        return "目标车"
    if person:
        return "人物"
    return "环境/其他"


_PAREN = re.compile(r"[（(][^）)]*[）)]")


def _norm_brand(x: str) -> str:
    """'理想汽车（依据：Li字标）' -> '理想'；'五菱（依据：车尾车标）' -> '五菱'。"""
    t = _PAREN.sub("", str(x or "")).strip()
    for suf in ("汽车", "品牌"):
        if t.endswith(suf) and len(t) > len(suf) + 1:
            t = t[:-len(suf)]
    return t.strip()


def _overlap(a: str, b: str) -> int:
    """中文按 2-gram 重合计分，用于把 violations[].subject 对到 entities.people。"""
    if not a or not b:
        return 0
    ga = {a[i:i + 2] for i in range(len(a) - 1)}
    gb = {b[i:i + 2] for i in range(len(b) - 1)}
    return len(ga & gb)


def to_case(case_id: str, res: dict, *, target_brand: str = "理想") -> dict:
    an = _analysis(res)
    facts = [str(x) for x in (an.get("facts") or [])]
    scenes = an.get("scenes") or []
    ents = an.get("entities") or {}
    raw_brands = list((ents.get("brands") if isinstance(ents, dict) else []) or [])
    brands = []
    for b in raw_brands:
        nb = _norm_brand(b)
        if nb and nb not in brands:
            brands.append(nb)
    violations = an.get("violations") or []
    visual_text = " ".join(facts) + " " + " ".join(str((s or {}).get("description") or "") for s in scenes)

    # 1) 主体：品牌列表 -> 候选主体；位置/特征靠 facts 中最像的那句
    subjects = []
    used_desc = set()
    for idx, brand in enumerate(brands, start=1):
        hits = [h for h in match_all(visual_text) if h["brand"] == brand]
        evidence_kind = "none"
        evidence_text = None
        series = None
        if hits:
            h = hits[0]
            evidence_kind = "model_text_vlm"
            series = h["series"]
            span = h["span"]
            lo = max(0, span[0] - 40)
            evidence_text = visual_text[lo:span[1] + 40].strip()
        # 找包含该品牌名的 fact 作为描述
        desc = None
        for f in facts:
            if brand in f and f not in used_desc:
                desc = f
                used_desc.add(f)
                break
        status = "confirmed_target" if brand == target_brand else "confirmed_other"
        etype = _entity_type_of(desc or "") if desc else "目标车"
        if etype == "人物":   # 有品牌名的都当车，不让人物关键词抢走
            etype = "目标车"
        if brand == target_brand:
            etype = "目标车"
        subjects.append({
            "subject_id": "S%d" % idx,
            "track_id": None,
            "entity_type": etype,
            "is_primary": False,
            "brand": brand,
            "series": series,
            "brand_status": status,
            "brand_evidence": evidence_kind,
            "brand_evidence_text": evidence_text,
            "bbox_first_frame": None,
            "description": desc,
        })

    # 1b) 人物主体：entities.people -> subjects（violations.subject 多为人物指代）
    people = list((ents.get("people") if isinstance(ents, dict) else []) or [])
    for p in people:
        subjects.append({
            "subject_id": "S%d" % (len(subjects) + 1),
            "track_id": None,
            "entity_type": "人物",
            "is_primary": False,
            "brand": None,
            "series": None,
            "brand_status": "not_applicable",
            "brand_evidence": "none",
            "brand_evidence_text": None,
            "bbox_first_frame": None,
            "description": p,
        })

    if not subjects:
        subjects.append({
            "subject_id": "S1", "track_id": None, "entity_type": "目标车", "is_primary": True,
            "brand": None, "series": None, "brand_status": "unidentifiable",
            "brand_evidence": "none", "brand_evidence_text": None,
            "bbox_first_frame": None, "description": None,
        })
    else:
        # 主主体 = 第一个 target_brand 主体；没有就让第一个当主
        primary = next((s for s in subjects if s["brand"] == target_brand), subjects[0])
        primary["is_primary"] = True

    # 2) 事件：violations -> events，subject 描述串匹配 -> subject_id
    events = []
    for k, v in enumerate(violations, start=1):
        if not isinstance(v, dict):
            continue
        subj_desc = str(v.get("subject") or "")
        sid = None
        # 1) 若 subject 本身含型号字，直接对到同品牌车主体
        mind = [h["brand"] for h in match_all(subj_desc)]
        if mind:
            cand = [x for x in subjects if x.get("brand") == mind[0] and x["entity_type"] == "目标车"]
            if len(cand) == 1:
                sid = cand[0]["subject_id"]
        if sid is None and subj_desc:
            hit = None
            best = 0
            exact = False
            for s2 in subjects:
                d = (s2.get("description") or "")
                if not d:
                    continue
                if subj_desc in d or d in subj_desc:
                    hit, exact = s2["subject_id"], True
                    break
                sc = _overlap(subj_desc, d)
                if sc > best:
                    best, hit = sc, s2["subject_id"]
            # 子串命中，或 2-gram 重合 >=2 才算；否则宁可不指派
            sid = hit if (hit and (exact or best >= 2)) else None
        fi = v.get("frame_index")
        events.append({
            "event_id": "E%d" % k,
            "subject_id": sid,
            "action": str(v.get("type") or ""),
            "time": {"start_ms": int(v.get("time_ms") or 0), "end_ms": None,
                     "frame_index": [fi] if isinstance(fi, int) else None},
            "evidence": {"text": str(v.get("evidence") or ""),
                         "frames": [fi] if isinstance(fi, int) else [],
                         "source": "visual",
                         "quote": str(v.get("evidence") or "")[:60] or None},
            "target_brand": target_brand,
            "gold_violation": "unclear",
            "gold_type": str(v.get("type") or "") or None,
        })

    # 3) summary_claims：平台的 claims_without_visual_evidence 直接映射
    claims = []
    for c in (an.get("claims_without_visual_evidence") or []):
        claims.append({"claim": str(c), "source": "unknown", "verifiable": False,
                       "note": "平台标注为无视觉证据"})

    return {
        "case_id": case_id,
        "source": res.get("url") or "",
        "platform": res.get("platform_name") or "",
        "duration_s": None,
        "modality_presence": {"visual": True,
                              "ocr": bool(res.get("asr_full_text") is None and False),
                              "asr": bool((res.get("asr_full_text") or "").strip()),
                              "bgm": False, "title_metadata": True},
        "difficulty_tags": [],
        "subjects": subjects,
        "events": events,
        "summary_claims": claims,
        "attribution": "规则能解决" if events else "分析链路缺信息",
    }


if __name__ == "__main__":
    import urllib.request
    key = os.environ.get("MAAS_API_KEY", "").strip()
    ids = sys.argv[1:] or ["b5-41", "b5-93"]
    cache = json.load(open(os.path.join(os.path.dirname(HERE), "eval", "maas-detail-cache.json"), encoding="utf-8"))
    for cid in ids:
        tid = cache[cid]["task_id"]
        req = urllib.request.Request("https://maas.zhiruicx.com/api/v1/tasks/" + tid,
                                     headers={"Authorization": "Bearer " + key})
        with urllib.request.urlopen(req, timeout=30) as r:
            res = json.loads(r.read().decode())["data"]["result"]
        print(json.dumps(to_case(cid, res), ensure_ascii=False, indent=1))
