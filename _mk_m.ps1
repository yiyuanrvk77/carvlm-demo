$code = @'
import io, json, sys
from collections import Counter
sys.path.insert(0,'eval')
import violations as VIO
fin=json.load(io.open('_final33.json',encoding='utf-8'))
det=[x for x in fin if x['types'] != chr(8212)]
print('33 tri-run outputs', len(det))
for x in det: print('  ', x['id'], x['human'], x['types'])
bench=json.load(io.open('eval/vision_bench_30.json',encoding='utf-8'))
gold={c['id']:c for c in bench['cases']}
rows=[json.loads(l) for l in io.open('eval/results_vb3_doubao-seed-2-1-lite/results.jsonl',encoding='utf-8') if l.strip()]
q=0
qs=[]
for r in rows:
    c=gold.get(r.get('id'))
    if not c or r.get('status')!='ok': continue
    runs=[]
    for a in r.get('run_answers_all') or []:
        try: runs.append({v['type'] for v in VIO.extract(a)})
        except Exception: runs.append(set())
    n=len(runs)
    if not n: continue
    cnt=Counter()
    for s in runs:
        for t in s: cnt[t]+=1
    need=n//2+1
    maj=set(t for t,x in cnt.items() if x>=need)
    anyv=set(t for s in runs for t in s)
    if anyv and not maj:
        q+=1
        qs.append((c['id'], c['gold_type'] or 'NONE', sorted(anyv)))
print('anyrun_not_majority', q)
print(qs)
'@
Set-Content -Path '_m.py' -Value $code -Encoding UTF8