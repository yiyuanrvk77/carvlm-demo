import json, sys
sys.stdout.reconfigure(encoding='utf-8')
rs = [json.loads(l) for l in open('_exp_v3_all.jsonl', encoding='utf-8') if l.strip()]
print('n', len(rs))
r = rs[0]
print(list(r.keys()))
for k in ('id','run_types','vote','frame_route','human_summary','slots'):
    v = r.get(k)
    print('==', k, ':', str(v)[:500])
print(json.dumps(r.get('summary') or {}, ensure_ascii=False)[:800])