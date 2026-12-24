# -*- coding: utf-8 -*-
import io, json, os, sys
ROOT = '.'
def load(tag):
    p = 'eval/results_v3_33_vote_%s/results.jsonl' % tag
    out = {}
    for line in io.open(p, encoding='utf-8'):
        if line.strip():
            r = json.loads(line); out[r['id']] = r
    return out
gold = {r['id']: r for r in json.load(io.open('_merged37_v2.json', encoding='utf-8'))}
E, A = load('even'), load('adaptive')
ids = sorted(set(E) & set(A))
common = [i for i in ids if E[i].get('status')=='ok' and A[i].get('status')=='ok']
def layer(store, rows):
    pres_tp=pres_fp=type_tp=type_fp=0; pos=neg=0
    for i in rows:
        g=((gold.get(i) or {}).get('人工行为类型') or '').strip()
        types=[str(x) for x in (store[i].get('violation_types') or [])]
        has=bool(types)
        if g.startswith('有·'):
            pos+=1; want=g.split('·',1)[1]
            if has: pres_tp+=1
            if want in types: type_tp+=1
        elif g=='无':
            neg+=1
            if has: pres_fp+=1
            if types: type_fp+=1
    return {'pos':pos,'neg':neg,'presence_tp':pres_tp,'presence_fp':pres_fp,
            'presence_recall':round(100.0*pres_tp/pos,1) if pos else None,
            'type_tp':type_tp,'type_fp':type_fp,
            'type_recall':round(100.0*type_tp/pos,1) if pos else None}
rep={'all33':{'even':layer(E,E),'adaptive':layer(A,A)},
     'intersection':{'n':len(common),'even':layer(E,common),'adaptive':layer(A,common)}}
fb_hit=[];nofb_hit=[];fb_fp=[];nofb_fp=[]
for i in ids:
    g=((gold.get(i) or {}).get('人工行为类型') or '').strip()
    types=[str(x) for x in (A[i].get('violation_types') or [])]
    fb=A[i].get('frame_fallback_used')
    if g.startswith('有·') and g.split('·',1)[1] in types:
        (fb_hit if fb else nofb_hit).append(i)
    if g=='无' and types:
        (fb_fp if fb else nofb_fp).append(i)
rep['fallback_split']={'hit_with_fallback':fb_hit,'hit_without_fallback':nofb_hit,
                       'fp_with_fallback':fb_fp,'fp_without_fallback':nofb_fp,
                       'fallback_cases':[i for i in ids if A[i].get('frame_fallback_used')]}
print(json.dumps(rep, ensure_ascii=False, indent=1))
json.dump(rep, io.open('_ab33_report.json','w',encoding='utf-8'), ensure_ascii=False, indent=1)
