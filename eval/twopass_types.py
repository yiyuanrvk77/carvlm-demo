# -*- coding: utf-8 -*-
"""两遍式的第二遍：纯文本「逐类核查」。

第一遍模型看图抽 facts（保持现状不动）；
第二遍把 facts + geometry + scene 喂给模型（不带图），要求它对着 8 类违规逐条回答，
并**只能引用第一遍已经写出来的句子**作为依据，不许凭想象补证据。

设计约束：
  1. 纯文本，约 1k tokens，约为带图调用的 1/10；
  2. 返回的每条 violation 必须带 quote，且 quote 必须是输入 facts 里某条的子串；
  3. 返回类型必须在 VIOLATION_ENUM 内；
  4. 只输出「第一遍漏掉」的类，已判出的不重复。
"""
from __future__ import annotations

import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from prompts import VIOLATION_ENUM  # noqa: E402

CLASSES = ('压线', '占两个车位', '堵通道', '停人行道或黄线区', '停禁停区', '加塞或别车', '逆行', '闯红灯')

SYSTEM = ('你是违规类型核查员。你只能依据给定的画面事实句子做判断，不许补充任何未写出的事实。'
          '拿不准就回答 unknown。')

USER = '''下面是一条视频的「画面事实」和「车轮-标线几何」。请对着 8 类违规逐条核查。

【画面事实】
{facts}

【车轮-标线几何】
{geometry}

【场景】{scene}

【8 类判据】
1. 压线：任一车轮压在或跨过车位线/分隔线/车道实线/导流线/黄线/斑马线/停止线。
2. 占两个车位：一辆车跨占相邻两个车位（两辆车各停一位不算）。
3. 堵通道：静止车辆占用/挡住通道、出入口、消防通道、地库行车通道、通行路面；露天停车场靠边停放不算。
4. 停人行道或黄线区：车身或车轮位于人行道、盲道、非机动车道、黄线区、路缘石上。
5. 停禁停区：停在禁停区、黄色网格线、充电车位（未充电）。
6. 加塞或别车：行驶中有强行并线、变道加塞、别车动作。
7. 逆行：逆向行驶或对向来车方向行驶。
8. 闯红灯：越过停止线通过路口。

只输出 JSON：
{{
  "check": {{"压线": true|false|"unknown", "占两个车位": ..., "堵通道": ..., "停人行道或黄线区": ...,
             "停禁停区": ..., "加塞或别车": ..., "逆行": ..., "闯红灯": ...}},
  "violations": [{{"type": "{type_enum}", "frames": [1,2], "quote": "必须是上面某条事实的原句片段"}}],
  "why": "一句话说明"
}}

硬规则：
- violations 里的 quote 必须**逐字来自上面某条事实**，不许改写、不许新增事实；
- 没有对应事实就回答 false 或 unknown，不要写进 violations；
- frames 只能从该条事实的帧号里取，至少 1 个（静态违停 1 帧即可，动态动作要 2 帧）；
- type 只能用上面 8 个词或 other。'''


def _fmt_facts(facts):
    lines = []
    for i, f in enumerate(facts or [], 1):
        if not isinstance(f, dict):
            continue
        lines.append('%d. [frames=%s] %s' % (i, f.get('frames'), f.get('quote')))
    return '\n'.join(lines) or '（无）'


def _fmt_geometry(geom):
    wl = (geom or {}).get('wheel_line') or []
    if not wl:
        return '（无）'
    return '; '.join('%s-%s-%s@f%s' % (w.get('wheel'), w.get('line'), w.get('side'), w.get('frame'))
                     for w in wl if isinstance(w, dict))




_CLASS_KW = {
    '压线': ('压', '跨', '标线', '实线', '导流', '斑马', '停止线', '黄线'),
    '占两个车位': ('两个车位', '跨位', '双位', '相邻车位', '跨占'),
    '堵通道': ('通道', '出入口', '消防', '堵', '挡', '通行', '地库', '车库'),
    '停人行道或黄线区': ('人行道', '盲道', '非机动车道', '黄线', '路缘', '路肩', '绿化带'),
    '停禁停区': ('禁停', '网格', '充电位', '充电桩'),
    '加塞或别车': ('加塞', '并线', '变道', '别车', '挤入', '切入'),
    '逆行': ('逆行', '逆向', '对向'),
    '闯红灯': ('闯红灯', '红灯', '停止线'),
}


def _synth(check, facts):
    out = []
    for cls, val in (check or {}).items():
        if val is not True:
            continue
        kws = _CLASS_KW.get(cls)
        if not kws:
            continue
        best = None
        score = 0
        for f in facts:
            if not isinstance(f, dict):
                continue
            q = str(f.get('quote') or '')
            sc = sum(1 for k in kws if k in q)
            if sc > score:
                best = f
                score = sc
        if best is None or score <= 0:
            continue
        fr = [int(x) for x in (best.get('frames') or []) if isinstance(x, (int, float))]
        if not fr:
            continue
        out.append({'type': cls, 'frames': fr, 'quote': str(best.get('quote') or '')[:60], 'rule': 'twopass_synth'})
    return out


def classify(answer: dict, call_fn, min_quote_len: int = 2):
    """跑第二遍；返回 (violations, raw)。violations 已过滤掉无原文依据的项。"""
    facts = answer.get('facts') or []
    if not facts:
        return [], {}
    geom = answer.get('geometry') or {}
    body = USER.format(facts=_fmt_facts(facts), geometry=_fmt_geometry(geom),
                       scene=answer.get('scene') or 'unknown', type_enum=VIOLATION_ENUM)
    msgs = [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': body}]
    res = call_fn(msgs)
    txt = res.get('text') if isinstance(res, dict) else str(res)
    import re
    m = re.search(r'\{.*\}', txt or '', re.S)
    try:
        raw = json.loads(m.group(0)) if m else {}
    except Exception:
        raw = {}
    quotes = [str(f.get('quote') or '') for f in facts if isinstance(f, dict)]
    out = []
    for v in (raw.get('violations') or []):
        if not isinstance(v, dict):
            continue
        t = str(v.get('type') or '').strip()
        q = str(v.get('quote') or '').strip()
        if t not in CLASSES or len(q) < min_quote_len:
            continue
        if not any(q[:20] in qq or qq[:20] in q for qq in quotes if qq):
            continue          # 依据不是原文 → 丢弃
        fr = v.get('frames')
        fr = [int(x) for x in fr if isinstance(x, (int, float))] if isinstance(fr, list) else []
        if not fr:
            for f in facts:
                if isinstance(f, dict) and q[:20] and q[:20] in str(f.get('quote') or ''):
                    fr = [int(x) for x in (f.get('frames') or []) if isinstance(x, (int, float))]
                    break
        if not fr:
            continue
        out.append({'type': t, 'frames': fr, 'quote': q[:60], 'rule': 'twopass'})
    if not out:
        out = _synth(raw.get('check'), facts)
    return out, raw


if __name__ == '__main__':
    print('two-pass type classifier; used via run.py --twopass-types')