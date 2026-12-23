# -*- coding: utf-8 -*-
import collections, json, sys
sys.path.insert(0,'eval'); sys.stdout.reconfigure(encoding='utf-8')
import metrics as M, replay_rules as RR, violations as VIO
down = set(json.load(open('下架清单-20261221.json', encoding='utf-8')).get('ids') or [])
rows = {}
for run in ('b5run_all','b5xrun','b3run','importrun','import123'):
    for r in RR.load_run(run): rows.setdefault(str(r['id']), r)
c = collections.Counter()
for cid, r in rows.items():
    if cid in down: continue
    ans = M.parse_answer(r.get('answer') or '')
    c[str((ans.get('subject') or {}).get('brand') or 'unknown')] += 1
print(c.most_common(20))