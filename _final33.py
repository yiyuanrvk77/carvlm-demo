# -*- coding: utf-8 -*-
import io, json, sys
sys.path.insert(0, 'eval')
import violations as VIO, vote as VOTE
gold = {r['id']: r for r in json.load(io.open('_merged37_v2.json', encoding='utf-8'))}
def load(p):
    out = {}
    for line in io.open(p, encoding='utf-8'):
        if line.strip():
            r = json.loads(line); out[r['id']] = r
    return out
merged = load('eval/results_v3_33_vote_even/results.jsonl')
merged.update(load('eval/results_gate10/results.jsonl'))
def replay(r):
    ans = r.get('run_answers_all') or []
    if not ans:
        return r.get('violation_types') or []
    strict = len(((r.get('two_pass') or {}).get('groups') or [])) > 1
    ex = [VIO.extract(a, strict_segments=strict) for a in ans]
    keep, st = VOTE.apply(ans, ex)
    return keep if keep else ([] if st.get('has_violation') else [])
tp = fp = fn = tn = insuf = 0
rows = []
for cid, r in merged.items():
    g = ((gold.get(cid) or {}).get('人工行为类型') or '').strip()
    if r.get('status') != 'ok':
        insuf += 1
        rows.append({'id': cid, 'human': g, 'status': r.get('status'), 'types': '—'})
        continue
    t = replay(r)
    has = bool(t)
    if g.startswith('有·'):
        if has: tp += 1
        else: fn += 1
    elif g == '无':
        if has: fp += 1
        else: tn += 1
    rows.append({'id': cid, 'human': g, 'status': 'ok', 'types': '/'.join(t) or '—'})
pos = tp + fn; neg = fp + tn
print(json.dumps({'tp': tp, 'fp': fp, 'fn': fn, 'tn': tn, 'insufficient': insuf, 'pos': pos, 'neg': neg,
                  'precision': round(100.0*tp/(tp+fp), 1) if tp+fp else None,
                  'recall': round(100.0*tp/pos, 1) if pos else None}, ensure_ascii=False))
print('检出:', [(x['id'], x['human'], x['types']) for x in rows if x['types'] not in ('—',)])
print('不可判:', [(x['id'], x['human'], x['status']) for x in rows if x['status'] != 'ok'])
json.dump(rows, io.open('_final33.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
