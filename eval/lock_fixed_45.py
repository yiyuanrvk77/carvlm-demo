# -*- coding: utf-8 -*-
"""冻结 45 条固定集：记录指纹、去重检查、类型配比与缺口，后续不再挑样本。"""
from __future__ import annotations

import collections
import hashlib
import json
import os
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CASES = os.path.join(HERE, 'fixed_cases_45.json')
META = os.path.join(HERE, 'summary_equivalence_pilot', 'content_metadata.json')


def task_id(url):
    return str(url or '').rstrip('/').split('/')[-1]


def main():
    raw = open(CASES, 'rb').read()
    data = json.loads(raw.decode('utf-8'))
    cases = data['cases']
    ids = [c['id'] for c in cases]
    tasks = [task_id(c.get('maas_task')) for c in cases]
    meta = {x['id']: x for x in json.load(open(META, encoding='utf-8'))}
    types = collections.Counter((meta.get(c['id']) or {}).get('content_type') or (meta.get(c['id']) or {}).get('unit_type') or 'missing_meta' for c in cases)
    sources = collections.Counter(c.get('source') or 'unknown' for c in cases)
    warn = []
    if len(set(ids)) != len(ids):
        warn.append('id 重复')
    dup_tasks = [k for k, v in collections.Counter(tasks).items() if v > 1 and k]
    if dup_tasks:
        warn.append('maas_task 重复: %s' % dup_tasks[:5])
    missing_meta = [c['id'] for c in cases if c['id'] not in meta]
    if missing_meta:
        warn.append('缺 content_metadata: %d 条' % len(missing_meta))
    if types.get('article', 0) == 0:
        warn.append('article 类为 0，文章类结论不能从这批外推')
    lock = {
        'locked_at': datetime.now(timezone.utc).isoformat(),
        'version': 'fixed45-v1',
        'n': len(cases),
        'sha256': hashlib.sha256(raw).hexdigest(),
        'ids': ids,
        'sources': dict(sources),
        'content_types': dict(types),
        'missing_content_metadata': missing_meta,
        'duplicate_maas_tasks': dup_tasks,
        'warnings': warn,
        'rule': '锁定后不再挑样本；确需替换必须记录原因、旧 id、新 id，并重跑全部指标',
    }
    out_json = os.path.join(HERE, 'fixed_set_45_lock.json')
    json.dump(lock, open(out_json, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    md = []
    md.append('# 45 条固定集锁定（2026-12-30）')
    md.append('')
    md.append('> 锁定后不再挑样本。指纹：`%s`（%d 条）。' % (lock['sha256'][:16], lock['n']))
    md.append('')
    md.append('| 项 | 值 |')
    md.append('|---|---|')
    md.append('| 条数 | %d |' % lock['n'])
    md.append('| 来源 | %s |' % ', '.join('%s=%d' % (k, v) for k, v in sources.items()))
    md.append('| 内容类型 | %s |' % ', '.join('%s=%d' % (k, v) for k, v in types.items()))
    md.append('| 缺 content_metadata | %d 条 |' % len(missing_meta))
    md.append('| 重复 maas_task | %d |' % len(dup_tasks))
    md.append('')
    md.append('## 缺口')
    md.append('')
    for w in (warn or ['无']):
        md.append('- ' + w)
    md.append('')
    md.append('## 说明')
    md.append('')
    md.append('- 这 45 条是正式验收的分母；15 条 smoke 只作 smoke。')
    md.append('- 缺 content_metadata 的条目要先补类型（video/mixed/article），否则类型覆盖不能报。')
    md.append('- article 类为 0 是当前采集盲区，文章类结论必须另采样本。')
    open(os.path.join(ROOT, '固定集45-锁定-20261230.md'), 'w', encoding='utf-8').write('\n'.join(md) + '\n')
    print(json.dumps({'n': len(cases), 'warnings': warn, 'types': dict(types), 'sha': lock['sha256'][:16]}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())