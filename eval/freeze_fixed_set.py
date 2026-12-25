# -*- coding: utf-8 -*-
"""把标注 JSON 冻结成固定评测集 v1（打指纹）。四槽用中文档位。"""
import hashlib, io, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SLOTS = ('s_what', 's_brand', 's_loc', 's_disp')
# 中文档位 -> 规范值
SLOT_MAP = {'说全了': 'covered', '说了一半': 'partial', '没提': 'missing',
            '说错了': 'wrong', '跳过': 'skip', 'covered': 'covered',
            'partial': 'partial', 'missing': 'missing', 'wrong': 'wrong'}


def main(src):
    rows = json.load(io.open(src, encoding='utf-8'))
    clean = []
    for r in rows:
        slots = {}
        for k in SLOTS:
            v = (r.get(k) or '跳过').strip()
            slots[k] = SLOT_MAP.get(v, 'skip')
        clean.append({
            'id': r['id'],
            'brand': r.get('brand') or '看不清',
            'type': r.get('type') or '看不清',
            'evidence_available': r.get('evidence') or '待定',
            'disposition': r.get('disp') or '待定',
            'slots': slots,
            'cause': r.get('cause') or '不适用',
        })
    clean.sort(key=lambda x: x['id'])
    fp = hashlib.sha256(json.dumps(clean, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]
    out = {'version': 'fx45-v1', 'n': len(clean), 'fingerprint': fp,
           'note': '固定验收集：调参只在开发池做，本集只用于对外验收。',
           'cases': clean}
    dst = os.path.join(ROOT, 'eval', 'fixed_eval_set_v1.json')
    with io.open(dst, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    pos = [c for c in clean if c['type'].startswith('有')]
    neg = [c for c in clean if c['type'] == '无']
    unk = [c for c in clean if c['type'] == '看不清']
    ev = [c for c in pos if c['evidence_available'] == '有']
    cov = [c for c in clean if any(v != 'skip' for v in c['slots'].values())]
    print('frozen %d | 正例 %d / 负例 %d / 不可判 %d' % (len(clean), len(pos), len(neg), len(unk)))
    print('可定位帧为「有」的正例 %d/%d' % (len(ev), len(pos)))
    print('可评摘要的条目 %d' % len(cov))
    print('fingerprint', fp)
    print('->', dst)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else 'label-45.json'))