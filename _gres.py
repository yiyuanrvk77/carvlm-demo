# -*- coding: utf-8 -*-
import glob, io, json, sys
sys.path.insert(0, 'eval')
import gate as G
gold = {r['id']: r for r in json.load(io.open('_merged37_v2.json', encoding='utf-8'))}
rows = [json.loads(l) for l in io.open('eval/results_v3_33_vote_even/results.jsonl', encoding='utf-8') if l.strip()]
blocked = [r for r in rows if r.get('status') in ('insufficient', 'no_frames')]
res = []
unblocked_pos = unblocked_neg = 0
for r in blocked:
    cid = r['id']
    paths = sorted(glob.glob('eval/results_v3_33_vote_even/frames/%s/*.jpg' % cid))
    g = G.check(paths) if paths else {'ok': False, 'reason': 'no_files', 'max_car_px': 0, 'sharp': 0.0}
    act = ((gold.get(cid) or {}).get('人工行为类型') or '').strip()
    if g['ok'] and act.startswith('有·'):
        unblocked_pos += 1
    if g['ok'] and act == '无':
        unblocked_neg += 1
    res.append({'id': cid, 'human': act, 'frames': len(paths), 'gate': g})
    print('%s %-14s frames=%2d -> ok=%s %s px=%s sh=%s' % (cid, act, len(paths), g['ok'], g['reason'], g['max_car_px'], g['sharp']))
print()
print('解封正例 %d，解封负例 %d' % (unblocked_pos, unblocked_neg))
json.dump(res, io.open('_gate_resample.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
