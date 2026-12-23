# -*- coding: utf-8 -*-
"""生成《信息要素标注》抽检页（26 条 v3 摘要）：人工从视频列四类要素，再对照摘要标 covered / wrong。"""
import glob, json, os, sys
sys.stdout.reconfigure(encoding='utf-8')

def frames_for(cid):
    for d in ('eval/results/b5run_all/frames', 'eval/results/b5xrun/frames', 'eval/results/b3run/frames'):
        p = os.path.join(d, cid)
        if not os.path.isdir(p): continue
        jp = sorted(glob.glob(os.path.join(p, '**', '*.jpg'), recursive=True))
        if jp:
            # 优先均匀帧 w00，其次 ctx，再按序
            pri = [x for x in jp if '/w00/' in x.replace('\\','/')] or [x for x in jp if '/ctx/' in x.replace('\\','/')] or jp
            return [x.replace('\\','/') for x in pri[:8]]
    return []

rs = [json.loads(l) for l in open('_exp_v3_all.jsonl', encoding='utf-8') if l.strip()]
data = []
for r in rs:
    sm = r.get('summary') or {}
    sl = sm.get('slots') or {}
    data.append({
        'id': r['id'], 'title': (r.get('title') or '')[:80],
        'route': r.get('frame_route') or 'video_multimodal',
        'human': sm.get('human_summary') or '',
        'slots': {k: str((sl.get(k) or {}).get('value') or '') for k in ('what_happened','brands_models','location','disposition')},
        'sources': {k: (sl.get(k) or {}).get('sources') or [] for k in ('what_happened','brands_models','location','disposition')},
        'frames': frames_for(r['id']),
    })
print('cases', len(data), 'with frames', sum(1 for x in data if x['frames']))
json.dump(data, open('_info_elements_data.json','w',encoding='utf-8'), ensure_ascii=False)