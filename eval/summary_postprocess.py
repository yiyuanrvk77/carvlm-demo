# -*- coding: utf-8 -*-
"""摘要生成后的确定性收尾：无帧级依据的品牌降级、路名收窄、ASR 补采、句末闭合。

这些规则原先靠人工修（见报告 §11）。现在固化为生成后处理，下一批 45 条不用再手修。
只做能被证据核实的事：品牌只能删名/降级，路名只能用 OCR 实读的，ASR 只贴原文。
"""
from __future__ import annotations

import re

import claim_gate as CG

BRANDS = ("华为 智界 小鹏 蔚来 极氪 特斯拉 理想 比亚迪 长安 路虎 日产 奔驰 宝马 奥迪 大众 丰田 本田 吉利 问界 AITO 赛力斯 小米 五菱 别克 奇瑞 埃安 深蓝 岚图 领克 腾势 凯迪拉克 宝骏 极越 智己").split()
ROAD_RE = re.compile(r"[\u4e00-\u9fa5]{2,4}路")


def _facts(pack, *, frame_level=True):
    out = []
    for fact in (pack or {}).get("timeline") or []:
        if frame_level and fact.get("frame") is None:
            continue
        out.append(fact)
    return out


def frame_level_brand_text(pack):
    return " ".join(str(f.get("text") or "") for f in _facts(pack))


def brands_in(text):
    return [b for b in BRANDS if b in str(text or "")]


def _negated_or_tagged(text, brand):
    """#理想进行曲、“未出现理想车辆”这类提及不算品牌断言。"""
    t = str(text or "")
    start = 0
    while True:
        pos = t.find(brand, start)
        if pos < 0:
            return True
        left = t[max(0, pos - 2):pos]
        ctx = t[max(0, pos - 40):pos + 40]
        if "#" in left or "进行曲" in ctx:
            start = pos + len(brand)
            continue
        if any(x in ctx for x in ("未出现", "未发现", "没有出现", "无任何", "并非")):
            start = pos + len(brand)
            continue
        return False


def unbacked_brands(text, pack):
    """摘要里出现、但事件包里没有带帧视觉/OCR 事实的品牌（排除话题标签和否定式提及）。"""
    grounded = frame_level_brand_text(pack)
    out = []
    for b in brands_in(text):
        if b in grounded or _negated_or_tagged(text, b):
            continue
        out.append(b)
    return out


def filter_required(pack):
    """评分题面不惩罚“无帧级证据的品牌不点名”：这类品牌词从 required 里剔除。"""
    required = [t for t in ((pack or {}).get("required_terms") or []) if t]
    grounded = frame_level_brand_text(pack)
    out = []
    dropped = []
    for term in required:
        if term in BRANDS and term not in grounded:
            dropped.append(term)
            continue
        out.append(term)
    return out, dropped


def downgrade_unbacked_brands(text, pack):
    """把无帧级依据的品牌改成外观描述；返回 (新文本, 被降级的品牌)。"""
    changed = []
    out = str(text or "")
    unbacked = set(unbacked_brands(out, pack))
    if not unbacked:
        return out, changed
    # “疑似华为智界 / 疑似蔚来ET7”这类复合品牌名要整体替换，不能只删第一个品牌词。
    compound = r"(?:" + "|".join(re.escape(b) for b in sorted(BRANDS, key=len, reverse=True)) + r")"
    pattern = re.compile(r"疑似\s*为?\s*(" + compound + r"(?:\s*" + compound + r")*)")

    def repl(match):
        names = [b for b in BRANDS if b in match.group(1)]
        if any(n in unbacked for n in names):
            changed.extend(n for n in names if n in unbacked)
            return "该车型（车标不可辨识）"
        return match.group(0)

    out = pattern.sub(repl, out)
    for brand in sorted(unbacked, key=len, reverse=True):
        out = re.sub(r"品牌为\s*" + re.escape(brand), "品牌未经确认", out)
        out = re.sub(re.escape(brand) + r"\s*品牌", "该品牌", out)
    return out, sorted(set(changed))


def ocr_road_names(pack):
    names = []
    for fact in _facts(pack, frame_level=False):
        if "carocr" not in str(fact.get("source") or ""):
            continue
        for name in ROAD_RE.findall(str(fact.get("text") or "")):
            if name not in names:
                names.append(name)
    return names


def road_names(text):
    return ROAD_RE.findall(str(text or ""))


def cap_road_names(text, pack, keep=3):
    """把“A、B、C、D”式长路名清单收窄到最多 keep 个，优先 OCR 实读到的。"""
    out = str(text or "")
    ocr = ocr_road_names(pack)
    pattern = re.compile(r"(?:[\u4e00-\u9fa5]{2,4}路[、，,]){3,}[\u4e00-\u9fa5]{2,4}路")

    def repl(match):
        names = ROAD_RE.findall(match.group(0))
        ordered = [n for n in names if n in ocr]
        if not ordered:
            ordered = names
        return "、".join(ordered[:keep])

    new = pattern.sub(repl, out)
    return new, (new != out)


def asr_facts(pack):
    return [f for f in _facts(pack, frame_level=False) if f.get("source") == "asr"]


def asr_used(text, pack):
    t = str(text or "")
    for fact in asr_facts(pack):
        s = str(fact.get("text") or "").strip()
        if len(s) >= 10 and any(s[i:i + 10] in t for i in range(len(s) - 9)):
            return True
        if "口播" in t and len(s) >= 6 and any(s[i:i + 6] in t for i in range(len(s) - 5)):
            return True
    return False


def ensure_asr(text, pack):
    facts = asr_facts(pack)
    if not facts or asr_used(text, pack) or len(str(text or "")) > 1150:
        return text, False
    quotes = [str(f.get("text") or "").strip().rstrip("。！？；，,") for f in facts[:2] if str(f.get("text") or "").strip()]
    if not quotes:
        return text, False
    stamps = "、".join("%ss" % f.get("time_s") for f in facts[:2] if f.get("time_s") is not None)
    line = "口播（ASR%s）为%s。" % (("，" + stamps) if stamps else "", "".join("「%s」" % q for q in quotes))
    base = str(text or "").rstrip()
    if base and base[-1] not in "。！？；":
        base = base.rstrip("，,、") + "。"
    return base + line, True


CITATION_RE = re.compile(r"帧\s*(\d+)\s*（\s*(\d+(?:\.\d+)?)\s*s\s*）")


def frame_pool(pack):
    out = {}
    for ref in ((pack.get("engineering") or {}).get("frame_refs") or []):
        try:
            out[int(ref.get("frame_index"))] = float(ref.get("time_s") or 0)
        except (TypeError, ValueError):
            continue
    return out


def fix_frame_citations(text, pack):
    """删掉越界引用，把时间不一致的引用改成该帧真实时间；返回 (文本, 修订数)。"""
    pool = frame_pool(pack)
    if not pool:
        return text, 0
    fixed = 0

    def repl(match):
        nonlocal fixed
        idx = int(match.group(1))
        stamp = float(match.group(2))
        if idx not in pool:
            fixed += 1
            return "该画面"
        if abs(pool[idx] - stamp) > 0.51:
            fixed += 1
            return "帧%d（%ss）" % (idx, round(pool[idx], 2))
        return match.group(0)

    out = CITATION_RE.sub(repl, str(text or ""))
    # 残留的裸“帧N”（如“帧10至帧12”被拆掉后）统一收成“画面”
    out = re.sub(r"帧\s*\d+(?!\s*（)", "画面", out)
    return out, fixed


def anchor_time_to_frames(text, pack):
    """把“1.17s时”这类时间锚点换成 帧N（1.17s），前提是该时间能唯一对上一个选帧。"""
    pool = frame_pool(pack)
    if not pool:
        return text, 0
    by_time = {}
    for fi, ts in pool.items():
        by_time.setdefault(round(float(ts), 2), []).append(fi)
    fixed = 0

    def repl(match):
        nonlocal fixed
        stamp = round(float(match.group(1)), 2)
        frames = by_time.get(stamp) or []
        if len(frames) != 1:
            return match.group(0)
        fixed += 1
        return "帧%d（%ss）" % (frames[0], match.group(1))

    out = re.sub(r'(?<!\d)(\d+\.\d{1,2})\s*s\s*时', repl, str(text or ''))
    return out, fixed


def ensure_end(text):
    out = str(text or "").strip()
    if out and out[-1] not in "。！？；":
        out = out.rstrip("，,、；;：:") + "。"
    return out


def redundancy_pct(text):
    t = str(text or "")
    grams = [t[i:i + 8] for i in range(max(0, len(t) - 7))]
    if not grams:
        return 0.0
    return round(100.0 * (1 - len(set(grams)) / len(grams)), 1)


def apply_postprocess(text, pack):
    """依次：品牌降级 → 路名收窄 → ASR 补采 → 句末闭合。返回 (文本, 修订记录)。"""
    notes = {}
    out, contract_notes = CG.repair_contract(text, pack)
    if contract_notes:
        notes["contract"] = contract_notes
    out, brands = downgrade_unbacked_brands(out, pack)
    if brands:
        notes["brand_downgraded"] = brands
    out, roads = cap_road_names(out, pack)
    if roads:
        notes["roads_trimmed"] = True
    out, added = ensure_asr(out, pack)
    if added:
        notes["asr_added"] = True
    out, anchored = anchor_time_to_frames(out, pack)
    if anchored:
        notes["time_anchors_to_frames"] = anchored
    out, fixed = fix_frame_citations(out, pack)
    if fixed:
        notes["frame_citations_fixed"] = fixed
    out = ensure_end(out)
    return out, notes
