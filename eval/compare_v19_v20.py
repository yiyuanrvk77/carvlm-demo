# -*- coding: utf-8 -*-
"""v1.9 vs v2.0（同一证据，只换提示词：v2.0 加输出契约）。"""
from __future__ import annotations

import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import claim_gate as CG  # noqa: E402
import claim_ledger as CL  # noqa: E402
import summary_postprocess as SP  # noqa: E402
import video_evidence as VE  # noqa: E402

V19 = os.path.join(HERE, 'results_sum45_v11_v19_smoke15', 'results.jsonl')
V20 = os.path.join(HERE, 'results_sum45_v11_v20_smoke15', 'results.jsonl')


def load(path):
    return {json.loads(l)['id']: json.loads(l) for l in open(path, encoding='utf-8') if l.strip()}


def met(rows):
    ids = sorted(rows)
    out = []
    for cid in ids:
        r = rows[cid]
        s = r.get('summary') or {}
        t = s.get('human_summary') or ''
        pack = r.get('event_pack') or {}
        v = CG.validate_contract(t, pack)
        req, _ = SP.filter_required(pack)
        cov = round(100.0 * sum(1 for x in req if any(a in t for a in VE.TERM_ALIASES.get(x, [x]))) / max(1, len(req)), 1)
        out.append({'id': cid, 'chars': len(t), 'refs': len(__import__('re').findall(r'帧\d+（\d+(?:\.\d+)?s）', t)),
                    'cov': cov, 'errors': s.get('validation_errors') or [], 'contract': v['errors'],
                    'notes': s.get('postprocess') or {}, 'redundancy': SP.redundancy_pct(t)})
    return out


def summ(v):
    return {'n': len(v), 'gate_pass': sum(1 for x in v if not x['errors']),
            'chars_p50': statistics.median([x['chars'] for x in v]),
            'refs': sum(x['refs'] for x in v), 'cov_mean': round(statistics.mean([x['cov'] for x in v]), 1),
            'contract_cases': sum(1 for x in v if x['contract']),
            'clue_attr_cases': sum(1 for x in v if (x['notes'].get('contract') or {}).get('clue_attributed')),
            'abstain_cases': sum(1 for x in v if (x['notes'].get('contract') or {}).get('conflict_abstained')),
            'red_p50': statistics.median([x['redundancy'] for x in v])}


def main():
    a = met(load(V19))
    b = met(load(V20))
    sa, sb = summ(a), summ(b)
    byid = {x['id']: x for x in a}
    md = ['# v1.9 vs v2.0（输出契约版）', '', '> 同一批证据、同一模型；v2.0 提示词新增“平台线索必须归因 / 主体绑定 / 冲突弃权 / 禁止否定式结论”。', '',
          '| 指标 | v1.9 | v2.0 |', '|---|---:|---:|',
          '| 质检通过 | %d/%d | %d/%d |' % (sa['gate_pass'], sa['n'], sb['gate_pass'], sb['n']),
          '| 长度 p50 | %s | %s |' % (sa['chars_p50'], sb['chars_p50']),
          '| 合法帧引用 | %d | %d |' % (sa['refs'], sb['refs']),
          '| 必含覆盖均值 | %s%% | %s%% |' % (sa['cov_mean'], sb['cov_mean']),
          '| 8-gram 重复率 p50 | %s%% | %s%% |' % (sa['red_p50'], sb['red_p50']),
          '| 契约未过案例（修补前） | %d | %d |' % (sa['contract_cases'], sb['contract_cases']),
          '| 平台线索被归因案例 | %d | %d |' % (sa['clue_attr_cases'], sb['clue_attr_cases']),
          '| 冲突弃权案例 | %d | %d |' % (sa['abstain_cases'], sb['abstain_cases']),
          '', '## 逐条', '', '| id | 字数 | 引用 | 覆盖 | 质检 | v1.9 契约问题 | v2.0 后处理 |', '|---|---:|---:|---:|---|---|---|']
    for x in b:
        y = byid.get(x['id']) or {}
        md.append('| %s | %s→%s | %s→%s | %s→%s | %s/%s | %s | %s |' % (
            x['id'], y.get('chars'), x['chars'], y.get('refs'), x['refs'], y.get('cov'), x['cov'],
            '通过' if not y.get('errors') else '未过', '通过' if not x['errors'] else '未过',
            '；'.join(y.get('contract') or []) or '-', json.dumps(x['notes'], ensure_ascii=False) if x['notes'] else '-'))
    open(os.path.join(ROOT, 'v1.9-v2.0对比-20261230.md'), 'w', encoding='utf-8').write('\n'.join(md) + '\n')
    print(json.dumps({'v1.9': sa, 'v2.0': sb}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())