import io, json, sys
sys.path.insert(0,'eval')
import violations as VIO
rows=[json.loads(l) for l in io.open('eval/results_vb3_doubao-seed-2-1-lite/results.jsonl',encoding='utf-8') if l.strip()]
for cid in ['b5-72','b5-36','b5-165']:
    r=[x for x in rows if x['id']==cid]
    if not r: continue
    r=r[0]
    print('---',cid,'final=',r.get('violation_types'))
    for i,a in enumerate(r.get('run_answers_all') or []):
        s=(a or {}).get('subject') or {}
        print('   run%d brand=%s ev=%s extract=%s' % (i, s.get('brand'), str(s.get('brand_evidence'))[:20], [x['type'] for x in VIO.extract(a)]))