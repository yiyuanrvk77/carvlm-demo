# -*- coding: utf-8 -*-
"""主体大图 A/B：同一案例交替跑 基线 / 大图，避免时段差异干扰时延对比。"""
from __future__ import annotations

import json
import os
import sys
import types

import openpyxl

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import fetch as FETCH
import run as R


def load(ids):
    wb = openpyxl.load_workbook(os.path.join(ROOT, 'car30_YOLO_AB-20261218.xlsx'), data_only=True)
    rows = list(wb.worksheets[0].iter_rows(values_only=True))
    head = [str(h) for h in rows[0]]
    idx = {h: i for i, h in enumerate(head)}
    out = []
    for r in rows[1:]:
        no = str(r[idx['#']]).strip()
        cid = 'c30-%02d' % int(no)
        if ids and cid not in ids:
            continue
        out.append({'id': cid, 'title': str(r[idx['标题']] or ''), 'maas_task': str(r[idx['Maas任务']] or '')})
    return out


def args_for(out, crop, margin=0.05):
    return types.SimpleNamespace(
        videos=os.path.join(HERE, 'videos', 'car30'), out=out, mock=False, synthetic=2,
        dump_prompts=False, api_key=os.environ.get('ARK_API_KEY', ''),
        model='doubao-seed-2-1-lite',
        base_url=os.environ.get('ARK_BASE_URL', 'https://maas.zhiruicx.com/token/v1'),
        frames_source='video', maas_ak=os.environ.get('MAAS_AK', ''), thinking=False,
        brand_pass=False, brand_v2=False, prefilter=False, gate=False, hint_from_title=True,
        track=False, frame_seed=None, fixed_fps=False, select_peaks=False,
        two_pass=True, two_pass_windows=2, fine_fps=3.0, subject_score=True,
        subject_crop=crop, crop_margin=margin, wheel_vote=0, wheel_vote_adaptive=False,
        max_frames=12, frame_width=768, review_queue=False)


def main():
    ids = set(sys.argv[1].split(',')) if len(sys.argv) > 1 else set()
    cases = load(ids)
    margin = float(sys.argv[2]) if len(sys.argv) > 2 else 0.05
    tag = sys.argv[3] if len(sys.argv) > 3 else ("m%02d" % int(margin * 100))
    out = os.path.join(HERE, 'results', 'ab_crop_' + tag)
    os.makedirs(out, exist_ok=True)
    ak = os.environ.get('MAAS_AK', '')
    vdir = os.path.join(HERE, 'videos', 'car30')
    a0 = args_for(out, False)
    a1 = args_for(out, True, margin)
    rows = []
    for c in cases:
        vid = os.path.join(vdir, c['id'] + '.mp4')
        if not (os.path.exists(vid) and os.path.getsize(vid) > 100 * 1024):
            if not (c['maas_task'] and FETCH.from_maas_video(c['maas_task'], ak, vid)):
                print(c['id'], 'no_video', flush=True)
                continue
        ra, rb = R.run_one(c, a0), R.run_one(c, a1)
        def brief(x):
            return {'status': x.get('status'), 'frames': x.get('frames'),
                    'tokens': x.get('total_tokens'), 'seconds': x.get('total_s'),
                    'violations': x.get('violation_types'),
                    'wheel_n': len((json.loads(x.get('answer') or '{}').get('geometry') or {}).get('wheel_line') or []),
                    'crop': x.get('subject_crop')}
        rows.append({'id': c['id'], 'base': brief(ra), 'crop': brief(rb)})
        print('%s base=%s/%ss/%stok crop=%s/%ss/%stok' % (
            c['id'], ra.get('status'), ra.get('total_s'), ra.get('total_tokens'),
            rb.get('status'), rb.get('total_s'), rb.get('total_tokens')), flush=True)
    json.dump(rows, open(os.path.join(out, 'ab_crop.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    ok = [r for r in rows if r['base'].get('status') == 'ok' and r['crop'].get('status') == 'ok']
    if ok:
        mb = sum(r['base']['seconds'] for r in ok) / len(ok)
        mc = sum(r['crop']['seconds'] for r in ok) / len(ok)
        tb = sum(r['base']['tokens'] or 0 for r in ok) / len(ok)
        tc = sum(r['crop']['tokens'] or 0 for r in ok) / len(ok)
        print('n=%d base %.1fs/%.0ftok | crop %.1fs/%.0ftok' % (len(ok), mb, tb, mc, tc))


if __name__ == '__main__':
    main()