import json, sys
sys.stdout.reconfigure(encoding='utf-8')
rs = [json.loads(l) for l in open('_exp_v3_all.jsonl', encoding='utf-8') if l.strip()]
r = rs[0]
print('frames=', r['frames'], type(r['frames']))
print('summary.frames=', str(r['summary'].get('frames'))[:500])
print('summary.frame_source', r['summary'].get('frame_source'))
print('frame_route', r.get('frame_route'), 'all_frames_same', r.get('all_frames_same'), 'single_frame', str(r.get('single_frame'))[:200])