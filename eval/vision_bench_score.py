# -*- coding: utf-8 -*-
"""视觉能力体检：统一评分器。

用法：
    python eval/vision_bench_score.py eval/results_vb_<model> [eval/results_vb_<model2> ...]

输出：每条模型的 类型命中 / presence / FP / TN / 平均 token / 平均耗时 / 千条成本系数，
并写 vision_bench_scorecard.md。
"""
from __future__ import annotations

import io, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
BENCH = os.path.join(HERE, 'vision_bench_30.json')


def load_bench():
    with io.open(BENCH, encoding='utf-8') as f:
        return json.load(f)


def load_rows(out_dir):
    p = os.path.join(out_dir, 'results.jsonl')
    rows = []
    if os.path.exists(p):
        with io.open(p, encoding='utf-8') as f:
            for line in f:
                if line.strip():
                    rows.append(json.loads(line))
    return rows


def score(out_dir, bench):
    gold = {c['id']: c for c in bench['cases']}
    rows = load_rows(out_dir)
    tp = fp = fn = tn = 0
    exact = 0
    pos = neg = 0
    tok, sec = [], []
    misses, fps = [], []
    for r in rows:
        c = gold.get(r.get('id'))
        if not c or r.get('status') != 'ok':
            continue
        types = r.get('violation_types') or []
        has = bool(types)
        if c['gold_type']:
            pos += 1
            if has:
                tp += 1
                if c['gold_type'] in types:
                    exact += 1
                else:
                    misses.append((c['id'], c['gold_type'], '/'.join(types)))
            else:
                fn += 1
                misses.append((c['id'], c['gold_type'], '—'))
        else:
            neg += 1
            if has:
                fp += 1
                fps.append((c['id'], '/'.join(types)))
            else:
                tn += 1
        if r.get('total_tokens'):
            tok.append(r['total_tokens'])
        if r.get('total_s'):
            sec.append(r['total_s'])
    n = tp + fn + fp + tn
    avg = lambda a: round(sum(a) / len(a), 1) if a else None
    return {
        'dir': os.path.basename(out_dir.rstrip('/\\')),
        'scored': n,
        'pos': pos, 'neg': neg,
        'exact': exact,
        'exact_rate': round(100.0 * exact / pos, 1) if pos else None,
        'presence_tp': tp,
        'presence_rate': round(100.0 * tp / pos, 1) if pos else None,
        'fp': fp, 'tn': tn,
        'fp_rate': round(100.0 * fp / neg, 1) if neg else None,
        'avg_tokens': avg(tok),
        'avg_sec': avg(sec),
        'tokens_per_1k': round(avg(tok) * 1000 / 1e6, 2) if tok else None,
        'hours_per_1k': round((avg(sec) or 0) * 1000 / 3600.0, 1) if sec else None,
        'misses': misses,
        'false_positives': fps,
    }


def main(argv):
    bench = load_bench()
    dirs = argv[1:]
    if not dirs:
        print('用法: python eval/vision_bench_score.py <results_dir> [...]')
        return 2
    out = [score(d, bench) for d in dirs]
    lines = ['# 视觉能力体检记分卡', '',
             'bench: %s（%d 条：%d 正例 / %d 负例）' % (bench['version'], bench['n'],
                                                       sum(1 for c in bench['cases'] if c['gold_type']),
                                                       sum(1 for c in bench['cases'] if not c['gold_type'])),
             '',
             '| 模型 | 计分 | 类型命中 | 命中率 | presence | 误报 | 误报率 | tokens/条 | 秒/条 | M token/千条 | 小时/千条 |',
             '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for r in out:
        lines.append('| %s | %d | %d | %s%% | %d | %d | %s%% | %s | %s | %s | %s |' % (
            r['dir'], r['scored'], r['exact'], r['exact_rate'], r['presence_tp'],
            r['fp'], r['fp_rate'], r['avg_tokens'], r['avg_sec'], r['tokens_per_1k'], r['hours_per_1k']))
    lines += ['', '## 逐条未命中', '']
    for r in out:
        if not r['misses'] and not r['false_positives']:
            continue
        lines.append('### ' + r['dir'])
        for m in r['misses']:
            lines.append('- 未命中 %s：人工 %s / 输出 %s' % m)
        for f in r['false_positives']:
            lines.append('- **误报** %s：输出 %s' % f)
        lines.append('')
    text = '\n'.join(lines)
    print(text)
    outp = os.path.join(HERE, '..', 'vision_bench_scorecard.md')
    with io.open(outp, 'w', encoding='utf-8') as f:
        f.write(text + '\n')
    with io.open(os.path.join(HERE, '..', 'vision_bench_scorecard.json'), 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))