# -*- coding: utf-8 -*-
"""三种聚合口径对比（离线重算，零模型调用）：

  majority : 现口径，类型需 >= ceil(n/2)+1 跑都给出（vote.py 的规则）
  anyrun   : 任跑命中即报（B 方案），把各跑抽出的类型取并集
  anyrun_presence_majority_type : presence 用任跑，类型用多数票（C 方案）

用法：python eval/vote_anyrun.py  （读 results_vb3_* 三跑结果）
"""
from __future__ import annotations

import io, json, os, sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import violations as VIO  # noqa: E402

BENCH = os.path.join(HERE, 'vision_bench_30.json')


def _per_run(rec):
    """每条跑抽出的类型集合（已过品牌门）。"""
    out = []
    for a in rec.get('run_answers_all') or []:
        try:
            out.append({v['type'] for v in VIO.extract(a)})
        except Exception:
            out.append(set())
    return out


def aggregate(rec):
    runs = _per_run(rec)
    n = len(runs)
    if not n:
        return {'majority': [], 'anyrun': [], 'mixed': []}
    cnt = Counter()
    for s in runs:
        for t in s:
            cnt[t] += 1
    need = n // 2 + 1
    majority = [t for t, c in cnt.items() if c >= need]
    anyrun = sorted({t for s in runs for t in s})
    mixed = anyrun if anyrun else []
    return {'majority': sorted(majority), 'anyrun': anyrun, 'mixed': mixed,
            'runs': n, 'votes': dict(cnt)}


def score(dirs, bench, mode):
    gold = {c['id']: c for c in bench['cases']}
    tp = fp = fn = tn = 0
    exact = 0
    pos = neg = 0
    detail = []
    for d in dirs:
        p = os.path.join(d, 'results.jsonl')
        if not os.path.exists(p):
            continue
        with io.open(p, encoding='utf-8') as f:
            for line in f:
                if not line.strip():
                    continue
                r = json.loads(line)
                c = gold.get(r.get('id'))
                if not c or r.get('status') != 'ok':
                    continue
                agg = aggregate(r)
                types = agg[mode]
                has = bool(types)
                if c['gold_type']:
                    pos += 1
                    if has:
                        tp += 1
                        if c['gold_type'] in types:
                            exact += 1
                    else:
                        fn += 1
                else:
                    neg += 1
                    if has:
                        fp += 1
                        detail.append(('FP', c['id'], '/'.join(types)))
                    else:
                        tn += 1
    return {'mode': mode, 'pos': pos, 'neg': neg, 'exact': exact,
            'exact_rate': round(100.0 * exact / pos, 1) if pos else None,
            'presence_tp': tp, 'presence_rate': round(100.0 * tp / pos, 1) if pos else None,
            'fp': fp, 'tn': tn, 'fp_rate': round(100.0 * fp / neg, 1) if neg else None,
            'detail': detail}


def main():
    with io.open(BENCH, encoding='utf-8') as f:
        bench = json.load(f)
    dirs = [os.path.join(HERE, d) for d in ('results_vb3_doubao-seed-2-1-lite',
                                            'results_vb3_doubao-seed-2-0-lite',
                                            'results_vb3_doubao-seed-2-1-pro_merged')]
    rows = [score([d], bench, m) for d in dirs for m in ('majority', 'anyrun')]
    lines = ['# 聚合口径对比（三跑离线重算，零模型调用）', '',
             '| 模型 | 口径 | 计分 | 类型命中 | 命中率 | presence | 误报 | 误报率 |',
             '|---|---|---:|---:|---:|---:|---:|---:|']
    for r in rows:
        name = os.path.basename(r.get('dir', '') or '')
        lines.append('| %s | %s | %d | %d | %s%% | %d | %d | %s%% |' % (
            r.get('name', ''), r['mode'], r['pos'] + r['neg'], r['exact'],
            r['exact_rate'], r['presence_tp'], r['fp'], r['fp_rate']))
    print('\n'.join(lines))
    print()
    print(json.dumps(rows, ensure_ascii=False, indent=1)[:3000])
    return 0


if __name__ == '__main__':
    sys.exit(main())