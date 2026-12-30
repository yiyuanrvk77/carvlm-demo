# -*- coding: utf-8 -*-
"""用 no-MaaS 版 v2.1 摘要重跑机器 reader/judge/audit，和 MaaS 做公平对照（同一批题）。"""
from __future__ import annotations

import argparse
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import run_machine_tests as RM  # noqa: E402

Q = json.load(open(os.path.join(HERE, 'questions_draft.json'), encoding='utf-8'))
QMAP = {x['id']: x for x in Q}
ROWS = {x['id']: x for x in [json.loads(l) for l in open(os.path.join(HERE, '..', 'results_sum45_v11_v21_nomaas', 'results.jsonl'), encoding='utf-8') if l.strip()]}
REP = {x['id']: x for x in json.load(open(os.path.join(ROOT, 'v11-ab15.json'), encoding='utf-8'))['cases']}


def run_case(cid, key, url):
    item = QMAP[cid]
    qs = item['questions']
    gold = [{'i': i + 1, 'question': q.get('question'), 'answer': q.get('draft_answer'), 'unanswerable': bool(q.get('unanswerable'))} for i, q in enumerate(qs)]
    v11_summary = (ROWS[cid].get('summary') or {}).get('human_summary') or ''
    maas_summary = REP[cid].get('maas') or ''
    maas_ans = RM.reader_call(maas_summary, cid + '-maas', qs, key, url)
    v11_ans = RM.reader_call(v11_summary, cid + '-v11', qs, key, url)
    judged = RM.judge_call(gold, maas_ans, v11_ans, key, url)
    audit = RM.audit_call(cid, maas_summary, v11_summary, key, url)
    return {'id': cid, 'title': REP[cid].get('title', ''), 'gold': gold, 'maas_answers': maas_ans, 'v11_answers': v11_ans, 'judge': judged, 'audit': audit}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--api-key', default=os.environ.get('ARK_API_KEY', ''))
    ap.add_argument('--base-url', default='https://maas.zhiruicx.com/token/v1')
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--out', default=os.path.join(HERE, 'machine_raw_v21_nomaas.json'))
    args = ap.parse_args()
    if not args.api_key:
        raise SystemExit('missing ARK_API_KEY')
    ids = [x['id'] for x in Q]
    results = {}
    if os.path.exists(args.out):
        try:
            results = {x['id']: x for x in json.load(open(args.out, encoding='utf-8'))}
        except Exception:
            results = {}
    todo = [cid for cid in ids if cid not in results]
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
        futs = {ex.submit(run_case, cid, args.api_key, args.base_url): cid for cid in todo}
        for f in as_completed(futs):
            cid = futs[f]
            try:
                r = f.result()
            except Exception as e:
                r = {'id': cid, 'error': str(e)[:300]}
            results[cid] = r
            json.dump([results[i] for i in ids if i in results], open(args.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
            print(cid, 'ok' if 'error' not in r else r['error'], flush=True)
    print('done', len(results))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())