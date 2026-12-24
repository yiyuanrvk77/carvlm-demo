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
def vote_raw(r):
    ans = r.get('run_answers_all') or []
    if not ans: return []
    strict = len(((r.get('two_pass') or {}).get('groups') or [])) > 1
    ex = [VIO._extract_raw(a, strict_segments=strict, target_brand='理想') for a in ans]
    from collections import Counter
    cnt = Counter()
    for e in ex:
        for t in {x['type'] for x in e}: cnt[t] += 1
    need = len(ans)//2 + 1
    return [t for t,c in cnt.items() if c >= need]
rows = []
brand_block = []
for cid, r in merged.items():
    g = ((gold.get(cid) or {}).get('人工行为类型') or '').strip()
    if not g.startswith('有·'): continue
    if r.get('status') != 'ok': continue
    want = g.split('·',1)[1]
    cur = r.get('violation_types') or []
    if want in cur: continue
    raw = vote_raw(r)
    subj = ((r.get('run_answers_all') or [{}])[0] or {}).get('subject') or {}
    rows.append({'id': cid, 'want': want, 'current': cur, 'raw_types': raw,
                 'brand': subj.get('brand'), 'evidence': str(subj.get('brand_evidence'))[:20]})
    if raw and want in raw:
        brand_block.append(cid)
hit = [x for x in rows if x['want'] in x['raw_types']]
print('FN 且可复盘:', len(rows))
print('其中「规则层本可判出、被品牌门挡掉」:', len(hit), [x['id'] for x in hit])
for x in rows:
    print(' ', x['id'], 'want=', x['want'], 'cur=', x['current'], 'raw=', x['raw_types'], 'brand=', x['brand'], 'ev=', x['evidence'])
json.dump(rows, io.open('_fn_attribution.json','w',encoding='utf-8'), ensure_ascii=False, indent=1)