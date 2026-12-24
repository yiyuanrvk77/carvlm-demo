# -*- coding: utf-8 -*-
import glob, io, json, sys
sys.path.insert(0, 'eval')
import gate as G
gold = {r['id']: r for r in json.load(io.open('_merged37_v2.json', encoding='utf-8'))}
ids = ['b5-18','b5-40','b5-54','b5-21','b5-39','b5-19','b5-35','b5-172','b5-218','b3-018']
res = []
for cid in ids:
    paths = sorted(glob.glob('eval/results_v3_33_vote_even/frames/%s/*.jpg' % cid)) or \
            sorted(glob.glob('eval/results_quality14/frames/%s/*.jpg' % cid))
    if not paths:
        print(cid, 'NO FRAMES'); continue
    g = G.check(paths)
    act = ((gold.get(cid) or {}).get('人工行为类型') or '').strip()
    res.append({'id': cid, 'human': act, 'ok': g['ok'], 'reason': g['reason'],
                'px': g['max_car_px'], 'sharp': g['sharp']})
    print('%s %-14s ok=%s %-20s px=%s sharp=%s' % (cid, act, g['ok'], g['reason'], g['max_car_px'], g['sharp']))
json.dump(res, io.open('_gate_robust.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
pos = [x for x in res if x['ok'] and x['human'].startswith('有·')]
neg = [x for x in res if x['ok'] and x['human'] == '无']
print('解封正例', len(pos), [x['id'] for x in pos])
print('解封负例', len(neg), [x['id'] for x in neg])
