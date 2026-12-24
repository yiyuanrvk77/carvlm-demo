# -*- coding: utf-8 -*-
import glob, io, json, sys
sys.path.insert(0, 'eval')
import gate as G
gold = {r['id']: r for r in json.load(io.open('_merged37_v2.json', encoding='utf-8'))}
rows = [json.loads(l) for l in io.open('eval/results_v3_33_vote_even/results.jsonl', encoding='utf-8') if l.strip()]
out = []
for r in rows:
    cid = r['id']
    paths = sorted(glob.glob('eval/results_v3_33_vote_even/frames/%s/*.jpg' % cid))
    if not paths:
        out.append({'id': cid, 'ok': False, 'reason': 'no_files'}); continue
    g = G.check(paths)
    out.append({'id': cid, 'ok': g['ok'], 'reason': g['reason'], 'px': g['max_car_px'], 'sharp': g['sharp'],
                'human': ((gold.get(cid) or {}).get('人工行为类型') or '').strip()})
json.dump(out, io.open('_gate33_after.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
ok = [x for x in out if x['ok']]
bad = [x for x in out if not x['ok']]
print('33 条：可处理 %d，仍拦 %d' % (len(ok), len(bad)))
print('仍拦：', [(x['id'], x['reason'], x['human']) for x in bad])
pos = [x for x in ok if x['human'].startswith('有·')]
neg = [x for x in ok if x['human'] == '无']
print('可处理正例 %d，可处理负例 %d' % (len(pos), len(neg)))
