import json, sys
sys.stdout.reconfigure(encoding='utf-8')
rs = [json.loads(l) for l in open('_exp_v3_all.jsonl', encoding='utf-8') if l.strip()]
r = rs[0]
print('frames field:', json.dumps(r.get('frames'))[:500])
print('keys:', [k for k in r if 'frame' in k.lower() or 'path' in k.lower()])
print('video_path', r.get('video_path'))
print('summary keys', list((r.get('summary') or {}).keys()))
print('human', str((r.get('summary') or {}).get('human_summary'))[:300])