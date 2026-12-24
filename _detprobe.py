# -*- coding: utf-8 -*-
import glob, io, json, os, sys
sys.path.insert(0, 'eval')
import numpy as np
from PIL import Image
import detector as DET

def detect_conf(path, conf):
    DET.CONF = conf
    return DET.detect(path)

def tile_detect(path, conf=0.2, grid=2, overlap=0.2):
    im = Image.open(path).convert('RGB')
    W, H = im.size
    out = []
    for gy in range(grid):
        for gx in range(grid):
            x0 = int(max(0, gx * W / grid - overlap * W / grid))
            y0 = int(max(0, gy * H / grid - overlap * H / grid))
            x1 = int(min(W, (gx + 1) * W / grid + overlap * W / grid))
            y1 = int(min(H, (gy + 1) * H / grid + overlap * H / grid))
            tile = im.crop((x0, y0, x1, y1))
            tmp = '_tile_tmp.jpg'
            tile.save(tmp, quality=95)
            DET.CONF = conf
            for bx1, by1, bx2, by2, sc, cls in DET.detect(tmp):
                out.append((bx1 + x0, by1 + y0, bx2 + x0, by2 + y0, sc, cls))
    return out

cases = {}
for cid in ['b5-18', 'b5-40', 'b5-54', 'b5-21', 'b5-39']:
    paths = sorted(glob.glob('eval/results_v3_33_vote_even/frames/%s/*.jpg' % cid))
    if not paths:
        paths = sorted(glob.glob('eval/results_media6/frames/%s/*.jpg' % cid))
    best_base = best_low = best_tile = 0
    n_base = n_low = n_tile = 0
    for p in paths:
        for bx1, by1, bx2, by2, sc, cls in detect_conf(p, 0.35):
            if cls in ('car', 'bus', 'truck'):
                best_base = max(best_base, int(bx2 - bx1)); n_base += 1
        for bx1, by1, bx2, by2, sc, cls in detect_conf(p, 0.15):
            if cls in ('car', 'bus', 'truck'):
                best_low = max(best_low, int(bx2 - bx1)); n_low += 1
        if best_base == 0 and len(paths) <= 30:
            for bx1, by1, bx2, by2, sc, cls in tile_detect(p):
                if cls in ('car', 'bus', 'truck'):
                    best_tile = max(best_tile, int(bx2 - bx1)); n_tile += 1
    cases[cid] = {'frames': len(paths), 'base_px': best_base, 'base_n': n_base,
                  'lowconf_px': best_low, 'lowconf_n': n_low,
                  'tile_px': best_tile, 'tile_n': n_tile}
    print(cid, cases[cid])
json.dump(cases, io.open('_detector_probe.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
