# -*- coding: utf-8 -*-
import glob, sys
sys.path.insert(0, 'eval')
import detector as DET
paths = sorted(glob.glob('eval/results_v3_33_vote_even/frames/b5-40/*.jpg'))
best = []
for p in paths:
    r = DET.detect_robust(p)
    if r:
        best.append((p.split(chr(92))[-1], [(int(b[2]-b[0]), b[5], round(float(b[4]),2)) for b in r]))
print('frames with car:', best)
# also try with a stronger tile config
import numpy as np
from PIL import Image
def tiles3(p, conf=0.15):
    im = Image.open(p).convert('RGB'); W,H = im.size; out=[]
    old = DET.CONF; DET.CONF = conf
    try:
        for gy in range(3):
            for gx in range(3):
                px, py = int(W/3*0.25), int(H/3*0.25)
                x0=max(0,int(gx*W/3)-px); y0=max(0,int(gy*H/3)-py)
                x1=min(W,int((gx+1)*W/3)+px); y1=min(H,int((gy+1)*H/3)+py)
                tmp='_t3.jpg'; im.crop((x0,y0,x1,y1)).resize(((x1-x0)*2,(y1-y0)*2)).save(tmp,quality=95)
                for b in DET.detect(tmp):
                    if b[5] in ('car','bus','truck'):
                        out.append((int((b[2]-b[0])/2), b[5], round(float(b[4]),2), (gx,gy)))
    finally:
        DET.CONF = old
    return out
hit=[]
for p in paths:
    r = tiles3(p)
    if r: hit.append((p.split(chr(92))[-1], r[:3]))
print('tiles3x upscaled hits:', hit[:6])
