# -*- coding: utf-8 -*-
"""细化泄露审计：人标 / 测试题 / 平台摘要注入 / case id。"""
from __future__ import annotations

import json
import os
import re
import sys
from openpyxl import load_workbook

HERE = r'C:\Users\jinxi\Documents\deepseek-harness\default-workspace\carvlm-demo\eval'
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import prompts as P  # noqa: E402
import video_evidence as VE  # noqa: E402

REP = json.load(open(os.path.join(ROOT, 'v11-ab15.json'), encoding='utf-8'))
ROWS = {x['id']: x for x in [json.loads(l) for l in open(os.path.join(HERE, 'results_sum45_v11_frame_refs', 'results.jsonl'), encoding='utf-8') if l.strip()]}
QD = json.load(open(os.path.join(HERE, 'summary_equivalence_pilot', 'questions_draft.json'), encoding='utf-8'))


def grams(text, n=12):
    t = ''.join(str(text or '').split())
    return {t[i:i+n] for i in range(max(0, len(t)-n+1))}


def prompt_for(cid):
    case = [c for c in REP['cases'] if c['id'] == cid][0]
    pack = (ROWS.get(cid) or {}).get('event_pack') or {}
    pack_text = VE.format_event_pack(pack, max_items=36)
    if pack.get('required_terms'):
        pack_text = '【必含事实清单】' + '、'.join(str(x) for x in pack['required_terms']) + '\n\n' + pack_text
    msgs = P.build_v11_summary_messages_v21([(1, 0.0, 'data:image/jpeg;base64,')], pack_text, case.get('maas') or '')
    return case, pack, msgs[1]['content'][0]['text']


def human_labels():
    p = os.path.join(ROOT, 'carvlm-人工标注-45条-20261227-多源对齐-v2.xlsx')
    wb = load_workbook(p, read_only=True, data_only=True)
    ws = wb['待标注45条']
    rows = list(ws.iter_rows(values_only=True))
    wb.close()
    head = [str(x or '') for x in rows[0]]
    human_cols = [i for i, h in enumerate(head) if h in ('主体品牌', '行为类型', '可定位帧', '该不该处置', '漏判归因', '摘要①发生了什么', '摘要②品牌型号')]
    out = {}
    for r in rows[1:]:
        cid = str(r[1] or '').strip()
        vals = []
        for i in human_cols:
            v = str(r[i] or '').strip()
            if v and v not in ('未评', '待定', '不适用', '无', '—', '-'):
                vals.append(v)
        out[cid] = vals
    return out


def main():
    hl = human_labels()
    qmap = {x['id']: x for x in QD}
    report = []
    for case in REP['cases']:
        cid = case['id']
        _, pack, prompt = prompt_for(cid)
        pg = grams(prompt)
        # 1) 人标泄露
        human = hl.get(cid) or []
        human_hits = []
        for v in human:
            if grams(v) & pg:
                human_hits.append(v[:40])
        # 2) 测试题/答案泄露（12-gram 命中率）
        q = qmap.get(cid) or {}
        qtext = ' '.join(str(x.get('question') or '') + ' ' + str(x.get('draft_answer') or '') for x in q.get('questions') or [])
        qg = grams(qtext)
        q_hit = len(qg & pg) / max(1, len(qg)) if qg else None
        # 3) 平台 ai_summary 注入
        maas = case.get('maas') or ''
        mg = grams(maas)
        maas_ratio = len(mg & pg) / max(1, len(mg)) if mg else None
        # 4) case id 是否出现
        id_ctx = []
        for m in re.finditer(re.escape(cid), prompt):
            id_ctx.append(prompt[max(0, m.start()-40):m.start()+40])
        report.append({'id': cid, 'human_label_n': len(human), 'human_leak': human_hits,
                       'question_12gram_in_prompt_ratio': round(q_hit, 3) if q_hit is not None else None,
                       'maas_summary_in_prompt_ratio': round(maas_ratio, 3) if maas_ratio is not None else None,
                       'case_id_in_prompt': len(id_ctx), 'case_id_context': id_ctx[:2]})
    json.dump({'cases': report}, open(os.path.join(ROOT, '提示词泄露审计-细化-20261230.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    for r in report:
        print(r['id'], '人标', r['human_label_n'], '人标泄露', len(r['human_leak']), '题面命中率', r['question_12gram_in_prompt_ratio'], 'MaaS摘要注入', r['maas_summary_in_prompt_ratio'], 'caseid', r['case_id_in_prompt'])
    return 0


if __name__ == '__main__':
    raise SystemExit(main())