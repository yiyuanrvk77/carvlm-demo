# -*- coding: utf-8 -*-
import glob, sys
sys.path.insert(0, 'eval')
import detector as DET
for cid in ['b5-40']:
    paths = sorted(glob.glob('eval/results_v3_33_vote_even/frames/%s/*.jpg' % cid))
    print(cid, 'frames', len(paths))
    for p in paths[:6]:
        base = DET.detect(p)
        low = DET.detect_robust(p)
        print(' ', p.split('\\')[-1], 'base', len(base), 'robust', [(int(b[2]-b[0]), b[5], round(float(b[4]),2)) for b in low])
