# -*- coding: utf-8 -*-
"""三元组试验：只让模型描述实体和关系，判定交给规则。

验证两件事：
  1. 模型能不能稳定说出「谁 × 什么关系 × 什么对象 × 哪几帧」；
  2. 规则层能不能从这些关系里还原出违规结论。
"""
from __future__ import annotations

import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import frames as F  # noqa: E402
import prompts as P  # noqa: E402
from model import call as model_call, data_url  # noqa: E402

SYSTEM = (
    '你是画面事实标注器。只描述画面里的实体和它们之间的关系，'
    '不做任何合规判断、不评价对错。看不见的关系就写进 unknowns。'
)

USER = '''这是同一段视频的 {n} 帧，按时间顺序排列。
{frame_lines}

请只输出实体和关系，不要输出任何违规结论（不要说违规、乱停、违法、应处罚）。

实体类型只能是：vehicle | parking_slot | slot_line | lane_line | entrance | charging_pile | stop_line | traffic_light | other
关系谓词只能是：inside | outside | crosses | overlaps | adjacent_to | blocks | stationary | moving | lane_change | reversing | at_red_light

输出 JSON：
{{
  "entities": [{{"id": "car1", "type": "vehicle", "label": "黑色SUV", "frames": [1,2]}}],
  "relations": [{{"s": "car1", "p": "crosses", "o": "line1", "frames": [2,3], "conf": 0.0, "note": "怎么判定这个关系的"}}],
  "unknowns": ["看不出来的东西"]
}}

规则：
- 每个关系必须带 frames（哪几帧能看到），只有一帧看见的写进 unknowns。
- o 必须是 entities 里出现过的 id。
- 只描述看得见的，不推测。'''


def build(frames):
    lines = '\n'.join('- 第 %d 帧（frame=%d, t=%.1fs）' % (i + 1, no, t) for i, (no, t, _) in enumerate(frames))
    text = USER.format(n=len(frames), frame_lines=lines)
    content = [{'type': 'text', 'text': text}]
    for _, _, url in frames:
        content.append({'type': 'image_url', 'image_url': {'url': url}})
    return [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': content}]


def rules(triples):
    """关系 → 违规。规则是显式的，加场景就加规则。"""
    ents = {e['id']: e for e in triples.get('entities', [])}
    rels = triples.get('relations', [])
    out = []

    def rels_of(p, stype=None, otype=None):
        res = []
        for r in rels:
            if r.get('p') != p or len(r.get('frames') or []) < 2:
                continue
            s = ents.get(r.get('s'), {})
            o = ents.get(r.get('o'), {})
            if stype and s.get('type') != stype:
                continue
            if otype and o.get('type') != otype:
                continue
            res.append(r)
        return res

    if rels_of('crosses', 'vehicle', 'slot_line'):
        out.append('跨线斜停')
    slots = [r for r in rels_of('overlaps', 'vehicle') if ents.get(r.get('o'), {}).get('type') == 'parking_slot']
    if len({r['o'] for r in slots}) >= 2:
        out.append('占用双车位')
    if rels_of('blocks', 'vehicle', 'entrance') and rels_of('stationary', 'vehicle'):
        out.append('堵出入口')
    if rels_of('inside', 'vehicle', 'charging_pile') or rels_of('overlaps', 'vehicle', 'charging_pile'):
        out.append('占充电位')
    if rels_of('lane_change', 'vehicle'):
        out.append('变道')
    if rels_of('crosses', 'vehicle', 'stop_line') and rels_of('at_red_light', 'vehicle', 'traffic_light'):
        out.append('闯红灯')
    return sorted(set(out))


def main():
    ids = sys.argv[1:] or ['c30-08', 'c30-24', 'c30-12']
    cases = {c['id']: c for c in json.load(open(os.path.join(os.path.dirname(__file__), 'cases.json'), encoding='utf-8'))['cases']}
    out = []
    for cid in ids:
        vid = os.path.join(os.path.dirname(__file__), 'videos', cid + '.mp4')
        if not os.path.exists(vid):
            print('skip', cid, 'no video')
            continue
        info = F.probe(vid)
        work = os.path.join(os.path.dirname(__file__), 'results', 'triples', cid)
        coarse = F.extract_coarse(vid, os.path.join(work, 'coarse'), 95, F.coarse_fps(info['duration_s']))
        picks = F.pick_peaks(coarse, F.frame_budget(info['duration_s']) or 8)
        hires = F.dedupe(F.extract_hires(vid, picks, os.path.join(work, 'hires')), 0.8)
        fr = [(i + 1, t, data_url(p)) for i, (t, p) in enumerate(hires)]
        t0 = time.time()
        res = model_call(build(fr), model=os.environ.get('ARK_MODEL', 'doubao-seed-2-1-lite'),
                         api_key=os.environ.get('ARK_API_KEY', ''),
                         base_url=os.environ.get('ARK_BASE_URL', 'https://maas.zhiruicx.com/token/v1'))
        dt = time.time() - t0
        txt = res.get('text') or ''
        try:
            triples = json.loads(txt[txt.index('{'): txt.rindex('}') + 1])
        except Exception:
            triples = {'entities': [], 'relations': [], 'unknowns': ['parse_failed'], 'raw': txt[:300]}
        got = rules(triples)
        print('%s  %.1fs  tok=%s  entities=%d relations=%d  rules=%s' % (
            cid, dt, res.get('total_tokens'), len(triples.get('entities', [])),
            len(triples.get('relations', [])), got))
        for r in triples.get('relations', [])[:6]:
            print('    %s -%s-> %s %s' % (r.get('s'), r.get('p'), r.get('o'), r.get('frames')))
        out.append({'id': cid, 'triples': triples, 'rules': got, 'tokens': res.get('total_tokens'), 's': round(dt, 1)})
    json.dump(out, open(os.path.join(os.path.dirname(__file__), 'results', 'triples', 'result.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()