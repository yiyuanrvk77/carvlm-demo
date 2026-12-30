# -*- coding: utf-8 -*-
"""审计摘要提示词里是否混入测试集金标/标注/期望答案（自证泄露）。"""
from __future__ import annotations

import csv
import json
import os
import sys

from openpyxl import load_workbook

ROOT = r'C:\Users\jinxi\Documents\deepseek-harness\default-workspace\carvlm-demo'
EVAL = os.path.join(ROOT, 'eval')
P = os.path.join(EVAL, 'summary_equivalence_pilot')
sys.path.insert(0, EVAL)
import prompts as PR  # noqa: E402
import video_evidence as VE  # noqa: E402

REP = json.load(open(os.path.join(ROOT, 'v11-ab15.json'), encoding='utf-8'))
ROWS = {x['id']: x for x in [json.loads(l) for l in open(os.path.join(EVAL, 'results_sum45_v11_frame_refs', 'results.jsonl'), encoding='utf-8') if l.strip()]}


def collect_strings(obj, out):
    if isinstance(obj, str):
        s = obj.strip()
        if len(s) >= 8:
            out.append(s)
    elif isinstance(obj, dict):
        for v in obj.values():
            collect_strings(v, out)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            collect_strings(v, out)


def gold_texts():
    out = []
    # 人工标注工作簿
    xlsx = os.path.join(ROOT, 'carvlm-人工标注-45条-20261227-多源对齐-v2.xlsx')
    if os.path.exists(xlsx):
        wb = load_workbook(xlsx, read_only=True, data_only=True)
        for ws in wb.worksheets:
            for row in ws.iter_rows(values_only=True):
                for cell in row:
                    if isinstance(cell, str) and len(cell.strip()) >= 8:
                        out.append(cell.strip())
        wb.close()
    # 人工复核/默认值/题面草案
    for rel in ('label-45-review-20261227.csv', 'label-45-page-defaults-20261227.json', 'label-45-missing-20261227.json'):
        p = os.path.join(ROOT, rel)
        if p.endswith('.csv') and os.path.exists(p):
            for row in csv.DictReader(open(p, encoding='utf-8-sig')):
                for v in row.values():
                    if isinstance(v, str) and len(v.strip()) >= 8:
                        out.append(v.strip())
        elif os.path.exists(p):
            collect_strings(json.load(open(p, encoding='utf-8')), out)
    q = os.path.join(P, 'questions_draft.json')
    if os.path.exists(q):
        collect_strings(json.load(open(q, encoding='utf-8')), out)
    # 人工 expected / review_note
    for rel in ('eval/cases-all.json', 'eval/cases-jetour.json'):
        p = os.path.join(ROOT, rel)
        if os.path.exists(p):
            data = json.load(open(p, encoding='utf-8'))
            cases = data.get('cases') if isinstance(data, dict) else data
            for c in cases or []:
                for k in ('expect', 'review_note', 'reasons'):
                    collect_strings(c.get(k), out)
    return list(dict.fromkeys(out))


def grams(text, n):
    t = ''.join(str(text or '').split())
    return {t[i:i+n] for i in range(max(0, len(t)-n+1))}


def main():
    gold = gold_texts()
    g12 = set()
    for s in gold:
        g12 |= grams(s, 12)
    print('gold strings', len(gold))
    findings = []
    for case in REP['cases']:
        cid = case['id']
        row = ROWS.get(cid) or {}
        pack = row.get('event_pack') or {}
        required = pack.get('required_terms') or []
        pack_text = VE.format_event_pack(pack, max_items=36)
        if required:
            pack_text = '【必含事实清单（能在证据找到依据的必须覆盖）】' + '、'.join(str(x) for x in required) + '\n\n' + pack_text
        frames = [(i, 0.0, 'data:image/jpeg;base64,') for i in range(1, 3)]
        msgs = PR.build_v11_summary_messages_v21(frames, pack_text, case.get('maas') or '')
        prompt = '\n'.join(str(c.get('text') or '') for c in msgs[1]['content'][:1])
        p12 = grams(prompt, 12)
        hits = sorted(g12 & p12)
        # 也检查 case id / task id 是否出现
        ids = [cid, str(pack.get('task_id') or '')]
        id_hits = [x for x in ids if x and x in prompt]
        findings.append({'id': cid, 'prompt_chars': len(prompt), 'gold_12gram_hits': len(hits), 'examples': hits[:5], 'id_hits': id_hits})
    json.dump({'gold_strings': len(gold), 'cases': findings}, open(os.path.join(ROOT, '提示词泄露审计-20261230.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    for f in findings:
        print(f['id'], 'prompt', f['prompt_chars'], 'gold12 hits', f['gold_12gram_hits'], f['examples'], 'id', f['id_hits'])
    return 0


if __name__ == '__main__':
    raise SystemExit(main())