# -*- coding: utf-8 -*-
import json, os, sys, glob
sys.stdout.reconfigure(encoding='utf-8')
rs = [json.loads(l) for l in open('_exp_v3_all.jsonl', encoding='utf-8') if l.strip()]
print('n', len(rs))
miss = []
for r in rs:
    cid = r['id']
    w = sorted(glob.glob('eval/results/b5run_all/frames/%s/w00/*.jpg' % cid)) + sorted(glob.glob('eval/results/b3run/frames/%s/m_*.jpg' % cid))
    if not w: miss.append(cid)
print('no-frame cases:', miss)
t = r['summary'].get('slots') or {}
print('slots keys:', list(t.keys()))
print('slot len stats:', {k: sum(len(str((x.get('value') or '')) for x in [v]) for v in t.values()) for k in []})
print('sample slot:', json.dumps(t, ensure_ascii=False)[:400])
print('titles sample:', rs[0].get('title'), '|', rs[1].get('title'))