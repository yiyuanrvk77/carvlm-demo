# -*- coding: utf-8 -*-
"""汇总 v2.1-no-MaaS 机器 QA / 证据支持率，并与 MaaS、v1.8 历史值对照。"""
from __future__ import annotations

import collections
import json
import os

HERE = r'C:\Users\jinxi\Documents\deepseek-harness\default-workspace\carvlm-demo\eval\summary_equivalence_pilot'
ROOT = os.path.dirname(os.path.dirname(HERE))
raw = json.load(open(os.path.join(HERE, 'machine_raw_v21_nomaas.json'), encoding='utf-8'))

qa = collections.Counter()
per = []
for r in raw:
    mc = vc = mh = vh = mu = vu = 0
    for i in range(1, 6):
        x = (r.get('judge') or {}).get(str(i)) or {}
        mc += int(x.get('maas_correct') or 0); vc += int(x.get('v11_correct') or 0)
        mh += int(x.get('maas_hallucinated') or 0); vh += int(x.get('v11_hallucinated') or 0)
        if i == 5:
            mu += int(x.get('maas_correct') or 0); vu += int(x.get('v11_correct') or 0)
    qa['maas'] += mc; qa['v11'] += vc; qa['maas_h'] += mh; qa['v11_h'] += vh
    qa['maas_u'] += mu; qa['v11_u'] += vu; qa['u_n'] += 1
    per.append({'id': r['id'], 'maas': mc, 'v11': vc})

ev = {s: collections.Counter() for s in ('maas', 'v11')}
for r in raw:
    for s in ('maas', 'v11'):
        a = (r.get('audit') or {}).get(s) or {}
        for k in ('claims_total', 'supported', 'partial', 'unsupported', 'contradicted'):
            ev[s][k] += int(a.get(k) or 0)


def rate(c, k):
    return round(100.0 * c[k] / max(1, c['claims_total']), 1)


support = {s: {'claims': ev[s]['claims_total'], 'strict': rate(ev[s], 'supported'),
               'broad': round(100.0 * (ev[s]['supported'] + ev[s]['partial']) / max(1, ev[s]['claims_total']), 1),
               'unsupported': rate(ev[s], 'unsupported'), 'contradicted': rate(ev[s], 'contradicted')} for s in ev}
md = ['# v2.1（no-MaaS 提示）机器对比（2026-12-30）', '',
      '> 同一批 75 题、同一机器 reader/judge；v2.1 摘要在提示词中不带 MaaS 摘要。机器 reader 不是人工金标。', '',
      '## 摘要-only 问答（75 题）', '', '| 系统 | 正确 | 防硬编题 | 机器判定幻觉 |', '|---|---:|---:|---:|',
      '| MaaS | %d/75 | %d/%d | %d |' % (qa['maas'], qa['maas_u'], qa['u_n'], qa['maas_h']),
      '| v2.1（no-MaaS） | **%d/75** | **%d/%d** | **%d** |' % (qa['v11'], qa['v11_u'], qa['u_n'], qa['v11_h']),
      '', '历史对照：v1.8 = 58/75、MaaS = 43/75（旧机器 reader 批次）。', '',
      '## 证据支持率（同源证据，不是事实正确率）', '', '| 系统 | 严格有支持 | 支持+部分 | 无依据 | 与证据矛盾 |', '|---|---:|---:|---:|---:|']
for s, name in (('maas', 'MaaS'), ('v11', 'v2.1（no-MaaS）')):
    x = support[s]
    md.append('| %s | %s%% | %s%% | %s%% | %s%% |' % (name, x['strict'], x['broad'], x['unsupported'], x['contradicted']))
md += ['', '## 逐案问答', '', '| id | MaaS | v2.1 |', '|---|---:|---:|']
for p in per:
    md.append('| %s | %d/5 | %d/5 |' % (p['id'], p['maas'], p['v11']))
md += ['', '> 题面仍是机器草案；v2.1 提示不含 MaaS 摘要，但证据包与题面同源，结论只能作方向。']
json.dump({'qa': dict(qa), 'support': support, 'per_case': per}, open(os.path.join(HERE, 'machine_summary_v21_nomaas.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
open(os.path.join(ROOT, 'v2.1-nomaas-机器对比-20261230.md'), 'w', encoding='utf-8').write('\n'.join(md) + '\n')
print(json.dumps({'qa': dict(qa), 'support': support}, ensure_ascii=False))