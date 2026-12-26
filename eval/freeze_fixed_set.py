# -*- coding: utf-8 -*-
"""把标注 JSON 冻结成固定评测集 v1（打指纹）。四槽中文档位；未评 -> skip。"""
import hashlib, io, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SLOTS = ('s_what', 's_brand', 's_loc', 's_disp')
SLOT_MAP = {'说全了': 'covered', '说了一半': 'partial', '没提': 'missing',
            '说错了': 'wrong', '跳过': 'skip', '未评': 'skip'}


def main(src):
    rows = json.load(io.open(src, encoding='utf-8'))
    clean = []
    for r in rows:
        slots = {k: SLOT_MAP.get((r.get(k) or '未评').strip(), 'skip') for k in SLOTS}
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
           'note': '固定验收集，调参只在开发池。两层分开报：违规识别(presence/type) vs 该不该处置(disposition)。',
           'cases': clean}
    dst = os.path.join(ROOT, 'eval', 'fixed_eval_set_v1.json')
    with io.open(dst, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    pos = [c for c in clean if c['type'].startswith('有')]
    neg = [c for c in clean if c['type'] == '无']
    unk = [c for c in clean if c['type'] == '看不清']
    dispo = [c for c in pos if c['disposition'] != '待定']
    ev = [c for c in pos if c['evidence_available'] == '有']
    cov = [c for c in clean if any(v != 'skip' for v in c['slots'].values())]
    print('frozen %d | 正例 %d / 负例 %d / 不可判 %d' % (len(clean), len(pos), len(neg), len(unk)))
    print('处置层可评正例 %d/%d' % (len(dispo), len(pos)))
    print('可定位帧为「有」的正例 %d/%d' % (len(ev), len(pos)))
    print('可评摘要的条目 %d' % len(cov))
    print('fingerprint', fp)
    print('->', dst)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else 'label-45.json'))