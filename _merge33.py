# -*- coding: utf-8 -*-
import io, json
gold = {r['id']: r for r in json.load(io.open('_merged37_v2.json', encoding='utf-8'))}
def load(p):
    out = {}
    for line in io.open(p, encoding='utf-8'):
        if line.strip():
            r = json.loads(line); out[r['id']] = r
    return out
base = load('eval/results_v3_33_vote_even/results.jsonl')
patch = load('eval/results_gate10/results.jsonl')
merged = dict(base); merged.update(patch)
tp = fp = fn = tn = insuf = 0
per = []
for cid, r in merged.items():
    g = (gold.get(cid) or {}).get('人工行为类型') or ''
    g = g.strip()
    types = r.get('violation_types') or []
    has = bool(types)
    if r.get('status') != 'ok':
        insuf += 1
        per.append({'id': cid, 'human': g, 'status': r.get('status'), 'types': '—'})
        continue
    if g.startswith('有·'):
        if has: tp += 1
        else: fn += 1
    elif g == '无':
        if has: fp += 1
        else: tn += 1
    per.append({'id': cid, 'human': g, 'status': 'ok', 'types': '/'.join(types) or '—'})
pos = tp + fn; neg = fp + tn
print(json.dumps({'tp': tp, 'fp': fp, 'fn': fn, 'tn': tn, 'insufficient': insuf,
                  'pos': pos, 'neg': neg,
                  'precision': round(100.0*tp/(tp+fp), 1) if tp+fp else None,
                  'recall': round(100.0*tp/pos, 1) if pos else None}, ensure_ascii=False))
print('检出违规的:', [(x['id'], x['human'], x['types']) for x in per if x['types'] != '—'])
print('仍 insufficient:', [(x['id'], x['human'], x['status']) for x in per if x['status'] != 'ok'])
json.dump(per, io.open('_merged33_after_gate.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
