# -*- coding: utf-8 -*-
"""把 ab_review.json 汇总成 A/B 胜负表：choice 计数、标签频次、逐条明细。"""
from __future__ import annotations

import argparse
import collections
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
LABEL = {'a': 'A 更好（MaaS）', 'b': 'B 更好（v11）', 'tie': '持平', 'none': '都不可用', '': '未评'}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--review', default=os.path.join(ROOT, 'ab_review.json'))
    ap.add_argument('--out-json', default=os.path.join(HERE, 'ab_review_summary.json'))
    ap.add_argument('--out-md', default=os.path.join(ROOT, 'A-B标注汇总-20261230.md'))
    args = ap.parse_args(argv)
    data = json.load(open(args.review, encoding='utf-8'))
    items = data.get('items') if isinstance(data, dict) else data
    counts = collections.Counter()
    chips = collections.Counter()
    rows = []
    for item in items or []:
        choice = str(item.get('choice') or '').strip()
        counts[choice] += 1
        for chip in item.get('chips') or []:
            chips[chip] += 1
        rows.append({'id': item.get('id'), 'choice': LABEL.get(choice, choice), 'chips': item.get('chips') or [], 'note': item.get('note') or ''})
    total = sum(counts.values())
    decided = total - counts.get('', 0)
    summary = {'total': total, 'decided': decided, 'counts': {LABEL[k]: v for k, v in counts.items()}, 'chips': dict(chips), 'rows': rows}
    json.dump(summary, open(args.out_json, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    md = ['# A/B 摘要标注汇总（2026-12-30）', '', '> 标注条数 %d，已判 %d；只作人工主观判断，不是金标。' % (total, decided), '', '| 结论 | 条数 |', '|---|---:|']
    for key in ('A 更好（MaaS）', 'B 更好（v11）', '持平', '都不可用', '未评'):
        md.append('| %s | %d |' % (key, summary['counts'].get(key, 0)))
    md += ['', '## 标签频次', '']
    if chips:
        for name, n in chips.most_common():
            md.append('- %s：%d' % (name, n))
    else:
        md.append('- 无')
    md += ['', '## 逐条', '', '| id | 结论 | 标签 | 备注 |', '|---|---|---|---|']
    for r in rows:
        md.append('| %s | %s | %s | %s |' % (r['id'], r['choice'], '、'.join(r['chips']), (r['note'] or '').replace('|', '/')[:80]))
    open(args.out_md, 'w', encoding='utf-8').write('\n'.join(md) + '\n')
    print(json.dumps({'total': total, 'decided': decided, 'counts': summary['counts'], 'chips': dict(chips)}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())