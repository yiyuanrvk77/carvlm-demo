import io, json, sys
sys.path.insert(0,'eval')
import violations as VIO
def load(p):
    out={}
    for line in io.open(p,encoding='utf-8'):
        if line.strip():
            r=json.loads(line); out[r['id']]=r
    return out
m=load('eval/results_v3_33_vote_even/results.jsonl'); m.update(load('eval/results_gate10/results.jsonl'))
for cid in ['b5-36','b5-218']:
    r=m[cid]; ans=r.get('run_answers_all') or []
    print(cid, 'runs', len(ans))
    for i,a in enumerate(ans):
        s=(a or {}).get('subject') or {}
        print('  run%d brand=%s ev=%s -> %s' % (i, s.get('brand'), s.get('brand_evidence'), [x['type'] for x in VIO.extract(a)]))