# -*- coding: utf-8 -*-
"""把 ab_review.json 汇总成 A/B 胜负表；支持 v1.8/v1.9 双版本。"""
from __future__ import annotations

import argparse
import collections
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
LABEL = {'a': 'A 更好（MaaS）', 'b': 'B 更好（v11）', 'tie': '持平', 'none': '都不可用', '': '未评'}
ORDER = ['A 更好（MaaS）', 'B 更好（v11）', '持平', '都不可用', '未评']


def summarize(items):
    counts = collections.Counter()
    chips = collections.Counter()
    rows = []
    for item in items:
        choice = str(item.get('choice') or '').strip()
        counts[choice] += 1
        for chip in item.get('chips') or []:
            chips[chip] += 1
        rows.append({'id': item.get('id'), 'choice': LABEL.get(choice, choice), 'chips': item.get('chips') or [], 'note': item.get('note') or ''})
    total = sum(counts.values())
    decided = total - counts.get('', 0)
    return {'total': total, 'decided': decided, 'counts': {LABEL[k]: v for k, v in counts.items()}, 'chips': dict(chips), 'rows': rows}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--review', default=os.path.join(ROOT, 'ab_review.json'))
    ap.add_argument('--out-json', default=os.path.join(HERE, 'ab_review_summary.json'))
    ap.add_argument('--out-md', default=os.path.join(ROOT, 'A-B标注汇总-20261230.md'))
    args = ap.parse_args(argv)
    data = json.load(open(args.review, encoding='utf-8'))
    items = data.get('items') if isinstance(data, dict) else data
    groups = collections.OrderedDict()
    for item in items or []:
        ver = str(item.get('b_version') or 'single')
        groups.setdefault(ver, []).append(item)
    summary = {ver: summarize(rows) for ver, rows in groups.items()}
    json.dump({'groups': summary}, open(args.out_json, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    md = ['# A/B 摘要标注汇总（2026-12-30）', '', '> 人工主观判断，不是金标；每个 B 版本单独汇总。', '']
    for ver, s in summary.items():
        title = {'v1.8': 'B = v1.8', 'v1.9': 'B = v1.9'}.get(ver, 'B = %s' % ver)
        md += ['## %s（已判 %d / %d）' % (title, s['decided'], s['total']), '', '| 结论 | 条数 |', '|---|---:|']
        for key in ORDER:
            md.append('| %s | %d |' % (key, s['counts'].get(key, 0)))
        md += ['', '标签频次：' + ('、'.join('%s×%d' % (k, v) for k, v in sorted(s['chips'].items(), key=lambda x: -x[1])) or '无'), '']
        md += ['| id | 结论 | 标签 | 备注 |', '|---|---|---|---|']
        for r in s['rows']:
            md.append('| %s | %s | %s | %s |' % (r['id'], r['choice'], '、'.join(r['chips']), (r['note'] or '').replace('|', '/')[:80]))
        md.append('')
    open(args.out_md, 'w', encoding='utf-8').write('\n'.join(md) + '\n')
    print(json.dumps({ver: {'total': s['total'], 'decided': s['decided'], 'counts': s['counts']} for ver, s in summary.items()}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())