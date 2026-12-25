# -*- coding: utf-8 -*-
"""把标注 JSON 冻结成 v1 固定评测集（打指纹，之后回归都要过它）。"""
import hashlib, io, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main(src):
    rows = json.load(io.open(src, encoding='utf-8'))
    clean = []
    for r in rows:
        clean.append({
            'id': r['id'],
            'brand': r.get('brand') or '看不清',
            'type': r.get('type') or '看不清',
            'evidence_frames': [int(x) for x in str(r.get('evidence') or '').replace('，', ',').split(',') if x.strip().isdigit()],
            'disposition': r.get('disp') or '待定',
            'alive': r.get('alive') or '有效',
            'cause': r.get('cause') or '不适用',
        })
    clean.sort(key=lambda x: x['id'])
    fp = hashlib.sha256(json.dumps(clean, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]
    out = {'version': 'fx45-v1', 'n': len(clean), 'fingerprint': fp, 'cases': clean}
    dst = os.path.join(ROOT, 'eval', 'fixed_eval_set_v1.json')
    with io.open(dst, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    pos = sum(1 for c in clean if c['type'].startswith('有'))
    neg = sum(1 for c in clean if c['type'] == '无')
    unk = sum(1 for c in clean if c['type'] == '看不清')
    ev = sum(1 for c in clean if c['evidence_frames'])
    print('frozen', len(clean), 'pos', pos, 'neg', neg, 'unclear', unk, 'with_evidence', ev)
    print('fingerprint', fp)
    print('->', dst)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else 'label-45.json'))