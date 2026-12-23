# -*- coding: utf-8 -*-
"""给任意一次跑批打分：对回归集 v2 的金标算判定 P/R，并给沉默率/成本。

用法：
  python eval/score_run.py --run _exp_even34
  python eval/score_run.py --run _exp_ab/arm_plain2 --label "A 现行"
"""
import argparse, glob, json, os, statistics, sys
sys.path.insert(0, 'eval'); sys.stdout.reconfigure(encoding='utf-8')
import metrics as M, violations as VIO, eval_policy as EP

def load_rows(path):
    if os.path.isdir(path):
        p = os.path.join(path, 'results.jsonl')
        if not os.path.exists(p):
            for f in sorted(os.listdir(path)):
                if f.endswith('.json'):
                    try: d = json.load(open(os.path.join(path, f), encoding='utf-8'))
                    except Exception: continue
                    if isinstance(d, list) and any(isinstance(x, dict) and 'answer' in x for x in d[:5]):
                        return {str(x['id']): x for x in M.ok_rows(d)}
            return {}
        path = p
    return {str(r['id']): r for r in M.ok_rows(M.load_rows(path))}

def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', required=True)
    ap.add_argument('--label', default='')
    args = ap.parse_args(argv)
    rows = load_rows(args.run)
    v2 = json.load(open('回归集-20261221-v2.json', encoding='utf-8'))
    tp=fp=fn=tn=typed=type_ok=silent=judged=labeled=0
    facts_n, toks, secs = [], [], []
    metric_ids = [str(c['id']) for c in v2['cases'] if str(c['id']) in rows and c.get('gold_has') in ('有','无')]
    try:
        EP.assert_three_run_majority(rows, metric_ids, context='score_run 对外指标')
    except EP.PolicyViolation as e:
        print('口径阻断：' + str(e), file=sys.stderr)
        print('单跑结果只能当探索；请用 --vote 3 重跑后再出指标。', file=sys.stderr)
        return 2
    for c in v2['cases']:
        cid = str(c['id']); r = rows.get(cid)
        ans = M.parse_answer((r or {}).get('answer') or '') if r else {}
        per_run = (r or {}).get('run_types')
        if not per_run:
            per_run = ((r or {}).get('whole_vote') or {}).get('types_per_run') or []
        if c.get('gold_has') in ('有','无') and len(per_run) < EP.MIN_RUNS:
            print('口径阻断：%s 缺少每次跑的现行规则抽取结果' % cid, file=sys.stderr)
            return 2
        types = EP.majority_types(per_run) if per_run else VIO.types(ans)
        facts = ans.get('facts') or []; wl = (ans.get('geometry') or {}).get('wheel_line') or []
        if not r: continue
        facts_n.append(len(facts)); judged += 1 if types else 0
        silent += 1 if (not facts and not wl) else 0
        if r.get('total_tokens'): toks.append(r['total_tokens'])
        if r.get('total_s'): secs.append(r['total_s'])
        has = c['gold_has']
        if has not in ('有','无'): continue
        labeled += 1
        if has == '有':
            if types:
                tp += 1
                if c.get('gold_type'):
                    typed += 1; type_ok += 1 if M.type_hit(c['gold_type'], types, True) else 0
            else: fn += 1
        else:
            if types: fp += 1
            else: tn += 1
    pos, pred = tp+fn, tp+fp
    P = round(100.0*tp/pred,1) if pred else None
    R = round(100.0*tp/pos,1) if pos else None
    n = len([1 for c in v2['cases'] if str(c['id']) in rows])
    cells = [str(x) for x in (
        args.label or args.run, n, labeled, silent, judged, tp, fp, fn, tn, P, R,
        "%d/%d" % (type_ok, typed),
        int(statistics.median(toks)) if toks else "-",
        round(statistics.median(secs), 1) if secs else "-")]
    print("| " + " | ".join(cells) + " |")
    return 0

if __name__ == '__main__':
    sys.exit(main())