# -*- coding: utf-8 -*-
"""把事件包转成“主张账本”：每条事实带来源类型、主体、绑定证据与冲突标记。

原则：
- 平台 card/scene/violation 只能算 platform_clue；visual/ocr/asr 才是观察。
- 主体级断言必须能追到绑定证据（车位编号 / 帧 / 相对位置 / 车标 OCR）。
- 平台线索若没有绑定证据或没有独立观察印证，就不能当事实。
"""
from __future__ import annotations

import re

BRANDS = ('华为 智界 小鹏 蔚来 极氪 特斯拉 理想 比亚迪 长安 路虎 日产 奔驰 宝马 奥迪 大众 丰田 本田 吉利 问界 AITO 赛力斯 小米 五菱 别克 奇瑞 埃安 深蓝 岚图 领克 腾势 凯迪拉克 JETOUR 捷途').split()
VIOLATION_VERBS = ('横跨', '跨压', '压在', '跨过', '斜停', '占用', '占两个', '压线', '跨两个', '跨占', '超出车位', '越出车位')
POSITION_WORDS = ('左侧', '右侧', '中间', '相邻', '立柱', '通道', '车位内', '车位区域', '近前')
NEGATIVE = ('未超出', '未越过', '未违规', '无违规', '未占用', '不构成', '未发现违规', '未见违规')


def source_type(source):
    s = str(source or '').lower()
    if 'platform' in s or s in ('scene', 'violation', 'clue'):
        return 'platform_clue'
    if s in ('carocr',):
        return 'ocr'
    if s == 'asr':
        return 'asr'
    if 'title' in s:
        return 'title'
    if s in ('visual', 'frame_ocr_carvlm', 'frame_ocr'):
        return 'visual'
    return 'other'


def slot_numbers(text):
    t = str(text or '')
    out = []
    for m in re.finditer(r'(?:编号|车位号?|第)?\s*(\d{1,3})\s*(?:号)?(?:车位|泊位|分区)', t):
        out.append(m.group(1))
    for m in re.finditer(r'\b(1[0-9]|2[0-9]{2})\b', t):
        val = m.group(1)
        if val not in out and ('车位' in t or '编号' in t or '分区' in t or 'JETOUR' in t):
            out.append(val)
    return list(dict.fromkeys(out))


def subjects(text):
    t = str(text or '')
    out = [b for b in BRANDS if b in t]
    for m in re.finditer(r'(黑色|白色|银色|灰色|深色|浅色)?[\u4e00-\u9fa5]{0,4}(SUV|MPV|轿车|越野车|面包车)', t):
        out.append(m.group(0))
    return list(dict.fromkeys(out))[:3]


def is_violation(text):
    return any(v in str(text or '') for v in VIOLATION_VERBS)


def build_claims(pack):
    claims = []
    for i, fact in enumerate((pack or {}).get('timeline') or []):
        text = str(fact.get('text') or '')
        if not text.strip():
            continue
        st = source_type(fact.get('source'))
        subs = subjects(text)
        slots = slot_numbers(text)
        binding = []
        if slots:
            binding.append('slot:' + ','.join(slots))
        if fact.get('frame') is not None:
            binding.append('frame:%s' % fact.get('frame'))
        if any(w in text for w in POSITION_WORDS):
            binding.append('position')
        claims.append({
            'claim_id': 'c%02d' % i,
            'text': text,
            'source': fact.get('source') or '',
            'source_type': st,
            'frame': fact.get('frame'),
            'time_s': fact.get('time_s'),
            'subjects': subs,
            'slots': slots,
            'binding': binding,
            'violation': is_violation(text),
            'grounded': st in ('visual', 'ocr', 'asr') or bool(slots),
        })
    return claims


PARKING_WORDS = ('车位', '泊位', '停车', '通道', '标线', '隔离带', '导流线')


def norm_subject(s):
    s = str(s or '')
    for b in BRANDS:
        if b in s:
            return b
    return s[-6:]


def _parking(c):
    t = c.get('text') or ''
    return c.get('violation') and (any(w in t for w in PARKING_WORDS) or any(v in t for v in ('横跨', '跨压', '压在', '斜停', '占用', '压线')))


def category(text):
    t = str(text or '')
    if any(v in t for v in ('横跨', '跨压', '压在', '跨过', '斜停', '压线', '跨占', '跨两个')):
        return 'crossing'
    if any(v in t for v in ('占用', '占两个', '堵', '阻挡')):
        return 'blocking'
    return None


def _single_subject(c):
    raw = [norm_subject(x) for x in (c['subjects'] or [])]
    uniq = [x for x in dict.fromkeys(raw) if x]
    return uniq[0] if len(uniq) == 1 else None


def conflicts(claims):
    out = []
    # 1) 同类型违规挂到多个单主体，且至少一条平台线索没有绑定证据
    by_cat = {}
    for c in claims:
        if not _parking(c):
            continue
        cat = category(c['text'])
        sub = _single_subject(c)
        if cat and sub:
            by_cat.setdefault(cat, []).append((sub, c))
    for cat, items in by_cat.items():
        unbound = sorted({s for s, c in items if not c['grounded']})
        if len(unbound) >= 2:
            out.append({'type': 'multi_subject_violation', 'category': cat, 'subjects': unbound})
    # 2) 同一单主体：inside 与 crossing 跨来源矛盾
    for c in claims:
        if not any(x in c['text'] for x in ('未超出', '停在标线内', '完整停', '车位内')):
            continue
        sub = _single_subject(c)
        if not sub:
            continue
        for v in claims:
            if category(v['text']) != 'crossing' or v['source_type'] == c['source_type']:
                continue
            if _single_subject(v) == sub:
                out.append({'type': 'inside_vs_crossing', 'subjects': [sub]})
    seen = set()
    uniq = []
    for c in out:
        key = (c['type'], tuple(c.get('subjects') or []))
        if key in seen:
            continue
        seen.add(key)
        uniq.append(c)
    return uniq


def summary(pack):
    claims = build_claims(pack)
    return {'claims': claims, 'conflicts': conflicts(claims),
            'platform_clue_n': sum(1 for c in claims if c['source_type'] == 'platform_clue'),
            'unbound_platform_clue_n': sum(1 for c in claims if c['source_type'] == 'platform_clue' and not c['grounded'])}