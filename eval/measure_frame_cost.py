# -*- coding: utf-8 -*-
"""测量：帧数 / 分辨率对 token 与延迟的影响（b5-47）。"""
from __future__ import annotations

import json
import os
import sys
import time

HERE = r'C:\Users\jinxi\Documents\deepseek-harness\default-workspace\carvlm-demo\eval'
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import prompts as P  # noqa: E402
import video_evidence as VE  # noqa: E402
from model import call, data_url  # noqa: E402

KEY = os.environ.get('ARK_API_KEY', '')
CID = 'b5-47'
rows = [json.loads(l) for l in open(os.path.join(HERE, 'results_sum45_v11_frame_refs', 'results.jsonl'), encoding='utf-8') if l.strip()]
row = [x for x in rows if x['id'] == CID][0]
pack = row['event_pack']
fx = {x['id']: x for x in json.load(open(os.path.join(ROOT, '_fx45v7.json'), encoding='utf-8'))}
frames_dir = (fx.get(CID) or {}).get('frames_dir')
refs = {int(r['frame_index']): float(r.get('time_s') or 0) for r in ((pack.get('engineering') or {}).get('frame_refs') or []) if r.get('frame_index') is not None}
files = row.get('frame_files') or []
items = []
for name in files:
    idx = int(str(name).split('_')[-1].split('.')[0])
    p = os.path.join(ROOT, frames_dir, name)
    if os.path.exists(p):
        items.append((idx, refs.get(idx, 0.0), p))
pack_text = VE.format_event_pack(pack, max_items=36)
if pack.get('required_terms'):
    pack_text = '【必含事实清单（能在证据找到依据的必须覆盖）】' + '、'.join(str(x) for x in pack['required_terms']) + '\n\n' + pack_text
maas = None
for c in json.load(open(os.path.join(ROOT, 'v11-ab15.json'), encoding='utf-8'))['cases']:
    if c['id'] == CID:
        maas = c.get('maas') or ''


def measure(label, frames, max_side):
    payload = [(i, t, data_url(p, max_side)) for i, t, p in frames]
    msgs = P.build_v11_summary_messages_v21(payload, pack_text, maas or '') if payload else P.build_v11_summary_messages_v21([], pack_text, maas or '')
    t0 = time.time()
    r = call(msgs, model='doubao-seed-2-1-lite', api_key=KEY, base_url='https://maas.zhiruicx.com/token/v1', max_tokens=5000, thinking_disabled=True)
    dt = round(time.time() - t0, 1)
    print(json.dumps({'label': label, 'frames': len(payload), 'max_side': max_side, 'tokens': r.get('total_tokens'), 'latency_s': r.get('latency_s') or dt, 'chars': len(r.get('text') or '')}, ensure_ascii=False))


def main():
    if not KEY:
        print('缺少 ARK_API_KEY')
        return 2
    measure('text_only', [], 0)
    measure('12frames_1280', items, 0)
    measure('12frames_768', items, 768)
    measure('24frames_768', (items + items)[:24], 768)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())