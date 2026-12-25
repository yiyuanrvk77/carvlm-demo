# -*- coding: utf-8 -*-
import io, json, os, sys
from collections import Counter
sys.path.insert(0, 'eval')
import violations as VIO
bench = json.load(io.open('eval/vision_bench_30.json', encoding='utf-8'))
gold = {c['id']: c for c in bench['cases']}
DIRS = [('lite21','eval/results_vb3_doubao-seed-2-1-lite'),
        ('lite20','eval/results_vb3_doubao-seed-2-0-lite'),
        ('pro21','eval/results_vb3_doubao-seed-2-1-pro_merged')]
def per_run(rec):
    out=[]
    for a in rec.get('run_answers_all') or []:
        try: out.append({v['type'] for v in VIO.extract(a)})
        except Exception: out.append(set())
    return out
for name, d in DIRS:
    rows=[json.loads(l) for l in io.open(os.path.join(d,'results.jsonl'),encoding='utf-8') if l.strip()]
    acc={'majority':[0,0,0],'anyrun':[0,0,0]}  # exact, fp, tn
    pos=neg=0
    for r in rows:
        c=gold.get(r.get('id'))
        if not c or r.get('status')!='ok': continue
        runs=per_run(r)
        n=len(runs)
        cnt=Counter()
        for s in runs:
            for t in s: cnt[t]+=1
        need=n//2+1
        maj={t for t,x in cnt.items() if x>=need}
        any_={t for s in runs for t in s}
        if c['gold_type']:
            pos+=1
            if c['gold_type'] in maj: acc['majority'][0]+=1
            if c['gold_type'] in any_: acc['anyrun'][0]+=1
        else:
            neg+=1
            if maj: acc['majority'][1]+=1
            else: acc['majority'][2]+=1
            if any_: acc['anyrun'][1]+=1
            else: acc['anyrun'][2]+=1
    print('%-8s pos=%d neg=%d | majority exact=%d fp=%d | anyrun exact=%d fp=%d' % (name,pos,neg,acc['majority'][0],acc['majority'][1],acc['anyrun'][0],acc['anyrun'][1]))