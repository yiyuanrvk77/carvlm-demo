import io, json, os, sys
sys.path.insert(0,'eval')
import gate as G
gold = {r['id']: r for r in json.load(io.open('_merged37_v2.json',encoding='utf-8'))}
out = {}
for tag in ('even','adaptive'):
    p = 'eval/results_v3_33_vote_%s/results.jsonl' % tag
    rows = [json.loads(l) for l in io.open(p,encoding='utf-8') if l.strip()]
    blocked = []
    for r in rows:
        if r.get('status') in ('insufficient','no_frames'):
            blocked.append(r['id'])
    out[tag] = blocked
print(json.dumps(out, ensure_ascii=False))
