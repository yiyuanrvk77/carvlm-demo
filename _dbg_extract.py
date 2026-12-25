import io, json, sys
sys.path.insert(0,'eval')
import violations as VIO
rows=[json.loads(l) for l in io.open('eval/results_smoke_doubao-seed-2-1-lite/results.jsonl',encoding='utf-8') if l.strip()]
for r in rows:
    a=json.loads(r['answer'])
    print('---', r['id'], 'final=', r['violation_types'])
    for f in a.get('facts') or []:
        print('   fact type=%s quote=%s' % (f.get('type'), f.get('quote')))
    print('   extract ->', VIO.extract(a))