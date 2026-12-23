# -*- coding: utf-8 -*-
import json, sys
sys.path.insert(0,'eval'); sys.stdout.reconfigure(encoding='utf-8')
import metrics as M, replay_rules as RR, violations as VIO
labels = json.load(open('证据召回-标注-总表-20261221.json', encoding='utf-8'))
down = set(json.load(open('下架清单-20261221.json', encoding='utf-8')).get('ids') or [])
rows = {}
for run in ('b5run_all','b5xrun','b3run','importrun','import123'):
    for r in RR.load_run(run): rows.setdefault(str(r['id']), r)
hits = []
for cid, r in rows.items():
    if cid in down: continue
    ans = M.parse_answer(r.get('answer') or '')
    types = VIO.types(ans)
    brand = str((ans.get('subject') or {}).get('brand') or 'unknown')
    if types and brand.lower() in ('unknown','', '他牌'):
        lab = labels.get(cid) or {}
        hits.append((cid, brand, '/'.join(types), lab.get('act'), lab.get('act_type')))
print('brand unknown 但判了违规：', len(hits))
for h in hits: print('  ', h)