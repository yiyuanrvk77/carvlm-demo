# -*- coding: utf-8 -*-
"""对比 v1.8 与 v1.9（仅换提示词 + 后处理）的摘要侧指标与已知缺陷数量。"""
from __future__ import annotations

import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import summary_postprocess as SP  # noqa: E402
import video_evidence as VE  # noqa: E402

V18 = os.path.join(HERE, 'results_sum45_v11_frame_refs', 'results.jsonl')
V19 = os.path.join(HERE, 'results_sum45_v11_v19_smoke15', 'results.jsonl')


def load(path):
    out = {}
    for line in open(path, encoding='utf-8'):
        if line.strip():
            row = json.loads(line)
            out[row['id']] = row
    return out


def metrics(rows):
    ids = sorted(rows)
    vals = []
    for cid in ids:
        row = rows[cid]
        summary = row.get('summary') or {}
        text = summary.get('human_summary') or ''
        pack = row.get('event_pack') or {}
        val = summary.get('validation_v11') or {}
        m = val.get('metrics') or {}
        req, _dropped = SP.filter_required(pack)
        covered = sum(1 for t in req if any(a in text for a in VE.TERM_ALIASES.get(t, [t])))
        cov = round(100.0 * covered / max(1, len(req)), 1)
        vals.append({
            'id': cid,
            'errors': summary.get('validation_errors') or [],
            'chars': len(text),
            'coverage': cov,
            'frame_refs': m.get('frame_ref_n'),
            'unbacked': SP.unbacked_brands(text, pack),
            'asr_n': len(SP.asr_facts(pack)),
            'asr_used': SP.asr_used(text, pack),
            'roads': len(SP.road_names(text)),
            'redundancy': SP.redundancy_pct(text),
            'end_ok': bool(text.strip()) and text.strip()[-1] in '。！？；',
            'postprocess': summary.get('postprocess') or {},
            'calls': [c.get('label') for c in (row.get('calls') or [])],
            'text': text,
        })
    return vals


def summarize(vals):
    chars = [v['chars'] for v in vals]
    return {
        'n': len(vals),
        'gate_pass': sum(1 for v in vals if not v['errors']),
        'chars_p50': statistics.median(chars) if chars else 0,
        'chars_mean': round(statistics.mean(chars), 1) if chars else 0,
        'frame_refs': sum(v['frame_refs'] or 0 for v in vals),
        'coverage_mean': round(statistics.mean([v['coverage'] for v in vals if v['coverage'] is not None]), 1) if any(v['coverage'] is not None for v in vals) else None,
        'unbacked_brand_cases': sum(1 for v in vals if v['unbacked']),
        'unbacked_brand_n': sum(len(v['unbacked']) for v in vals),
        'asr_cases': sum(1 for v in vals if v['asr_n']),
        'asr_missing_cases': sum(1 for v in vals if v['asr_n'] and not v['asr_used']),
        'road_over3_cases': sum(1 for v in vals if v['roads'] > 3),
        'redundancy_p50': statistics.median([v['redundancy'] for v in vals]) if vals else 0,
        'redundancy_over12_cases': sum(1 for v in vals if v['redundancy'] > 12),
        'end_ok_n': sum(1 for v in vals if v['end_ok']),
        'repaired_cases': sum(1 for v in vals if 'repair' in v['calls']),
        'postprocess_cases': sum(1 for v in vals if v['postprocess']),
    }


def main():
    v18 = metrics(load(V18))
    v19 = metrics(load(V19))
    s18, s19 = summarize(v18), summarize(v19)
    rows = []
    by18 = {v['id']: v for v in v18}
    for v in v19:
        a = by18.get(v['id']) or {}
        rows.append({'id': v['id'], 'chars18': a.get('chars'), 'chars19': v['chars'], 'cov18': a.get('coverage'), 'cov19': v['coverage'],
                     'refs18': a.get('frame_refs'), 'refs19': v['frame_refs'], 'unbacked18': a.get('unbacked'), 'unbacked19': v['unbacked'],
                     'red18': a.get('redundancy'), 'red19': v['redundancy'], 'asr18': a.get('asr_used'), 'asr19': v['asr_used'],
                     'postprocess': v['postprocess'], 'errors19': v['errors'], 'text19': v['text']})
    out = {'v1.8': s18, 'v1.9': s19, 'rows': rows}
    json.dump(out, open(os.path.join(HERE, 'v18_v19_compare.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    md = ['# v1.9 重跑对比（提示词 + 后处理，证据不变）', '', '> 只换提示词与生成后处理，事件包/帧沿用 v1.8，隔离 prompt 变量。15 条 smoke，不能当正式验收。', '',
          '## 总览', '', '| 指标 | v1.8 | v1.9 |', '|---|---:|---:|',
          '| 质检通过 | %d/%d | %d/%d |' % (s18['gate_pass'], s18['n'], s19['gate_pass'], s19['n']),
          '| 长度 p50 | %s | %s |' % (s18['chars_p50'], s19['chars_p50']),
          '| 长度均值 | %s | %s |' % (s18['chars_mean'], s19['chars_mean']),
          '| 必含覆盖均值 | %s%% | %s%% |' % (s18['coverage_mean'], s19['coverage_mean']),
          '| 合法帧引用 | %d | %d |' % (s18['frame_refs'], s19['frame_refs']),
          '| 无帧级依据品牌 | %d 条/%d 案例 | %d 条/%d 案例 |' % (s18['unbacked_brand_n'], s18['unbacked_brand_cases'], s19['unbacked_brand_n'], s19['unbacked_brand_cases']),
          '| 有 ASR 的案例 / 未引用 | %d / %d | %d / %d |' % (s18['asr_cases'], s18['asr_missing_cases'], s19['asr_cases'], s19['asr_missing_cases']),
          '| 路名>3 的案例 | %d | %d |' % (s18['road_over3_cases'], s19['road_over3_cases']),
          '| 8-gram 重复率 p50 | %s%% | %s%% |' % (s18['redundancy_p50'], s19['redundancy_p50']),
          '| 重复率>12%% 的案例 | %d | %d |' % (s18['redundancy_over12_cases'], s19['redundancy_over12_cases']),
          '| 句末闭合 | %d/%d | %d/%d |' % (s18['end_ok_n'], s18['n'], s19['end_ok_n'], s19['n']),
          '| 触发修复重写 | - | %d 案例 |' % s19['repaired_cases'],
          '| 后处理改写 | - | %d 案例 |' % s19['postprocess_cases'],
          '', '## 逐条（v1.8 → v1.9）', '', '| id | 字数 | 覆盖 | 帧引用 | 无依据品牌 | 重复率 | ASR | 后处理 | 质检错误 |', '|---|---:|---:|---:|---|---:|---|---|---|']
    for r in rows:
        md.append('| %s | %s→%s | %s→%s | %s→%s | %s→%s | %s→%s | %s→%s | %s | %s |' % (
            r['id'], r['chars18'], r['chars19'], r['cov18'], r['cov19'], r['refs18'], r['refs19'],
            '/'.join(r['unbacked18'] or []) or '-', '/'.join(r['unbacked19'] or []) or '-', r['red18'], r['red19'],
            r['asr18'], r['asr19'], json.dumps(r['postprocess'], ensure_ascii=False) if r['postprocess'] else '-',
            '；'.join(r['errors19']) or '通过'))
    open(os.path.join(ROOT, 'v1.9重跑对比-20261230.md'), 'w', encoding='utf-8').write('\n'.join(md) + '\n')
    print(json.dumps({'v1.8': s18, 'v1.9': s19}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())