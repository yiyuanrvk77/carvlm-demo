# -*- coding: utf-8 -*-
"""按跑批同参数重建帧目录，清掉历史残留（不调模型）。"""
import json, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import frames as F, twopass as T
HERE = os.path.dirname(os.path.abspath(__file__))
run = sys.argv[1] if len(sys.argv) > 1 else 'car30_final'
rows = [r for r in json.load(open(os.path.join(HERE,'results',run,'car30.json'),encoding='utf-8')) if r.get('status')=='ok']
for r in rows:
    cid = r['id']
    vid = os.path.join(HERE,'videos','car30',cid+'.mp4')
    if not os.path.exists(vid): print(cid,'no video'); continue
    work = os.path.join(HERE,'results',run,'frames',cid)
    shutil.rmtree(work, ignore_errors=True)
    info = F.probe(vid)
    tw = T.build(vid, info['duration_s'], work, max_windows=1, fine_fps=3.0, max_frames=12, width=768)
    n = len(tw['frames'])
    print(cid, 'frames', n, 'windows', len(tw['windows']))