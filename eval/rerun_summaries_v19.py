# -*- coding: utf-8 -*-
"""v1.9 重跑：复用 v1.8 已存事件包与帧，只换提示词与后处理，隔离 prompt 变量。"""
from __future__ import annotations

import argparse
import copy
import io
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import prompts as P  # noqa: E402
import refresh_summaries_v11 as RV  # noqa: E402
import summary_postprocess as SP  # noqa: E402
import video_evidence as VE  # noqa: E402
from model import call as model_call, data_url  # noqa: E402

SRC = os.path.join(HERE, 'results_sum45_v11_frame_refs', 'results.jsonl')
OUT = os.path.join(HERE, 'results_sum45_v11_v19_smoke15')
FX = {x['id']: x for x in json.load(open(os.path.join(ROOT, '_fx45v7.json'), encoding='utf-8'))}
MAAS = {c['id']: (c.get('maas') or '') for c in json.load(open(os.path.join(ROOT, 'v11-ab15.json'), encoding='utf-8'))['cases']}

def parse_json(text):
    raw = (text or '').strip()
    if raw.startswith('```'):
        raw = raw.strip('`')
        if raw.lower().startswith('json'):
            raw = raw[4:].lstrip()
    start = raw.find('{')
    if start < 0:
        return {}
    try:
        obj, _ = json.JSONDecoder().raw_decode(raw[start:])
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def normalize(ans):
    ans = ans if isinstance(ans, dict) else {}
    hv = ans.get('human_summary')
    if isinstance(hv, dict):
        hv = hv.get('human_summary') or hv.get('text') or ''
    ans['human_summary'] = str(hv or '').strip()
    return ans


def run_one(row, args):
    cid = row['id']
    pack = copy.deepcopy(row.get('event_pack') or {})
    required, dropped = SP.filter_required(pack)
    pack['required_terms'] = required
    pack.setdefault('engineering', {})['dropped_required_brands'] = dropped
    frames_dir = (FX.get(cid) or {}).get('frames_dir') or ''
    refs = {}
    for r in ((pack.get('engineering') or {}).get('frame_refs') or []):
        if r.get('frame_index') is None:
            continue
        try:
            refs[int(r['frame_index'])] = float(r.get('time_s') or 0)
        except (TypeError, ValueError):
            continue
    files = row.get('frame_files') or []
    payload = []
    for name in files:
        try:
            idx = int(str(name).split('_')[-1].split('.')[0])
        except ValueError:
            continue
        path = os.path.join(ROOT, frames_dir, name)
        if os.path.exists(path):
            payload.append((idx, refs.get(idx, 0.0), data_url(path, 0)))
    pack_text = VE.format_event_pack(pack, max_items=36)
    if getattr(args, 'v21', False) and pack.get('required_terms'):
        pack_text = '【必含事实清单（能在证据找到依据的必须覆盖）】' + '、'.join(str(x) for x in pack['required_terms']) + '\n\n' + pack_text
    if getattr(args, 'v21', False):
        msgs = P.build_v11_summary_messages_v21(payload, pack_text, '' if getattr(args, 'no_maas_summary', False) else (MAAS.get(cid) or ''))
    elif getattr(args, 'v20', False):
        msgs = P.build_v11_summary_messages_v20(payload, pack_text, MAAS.get(cid) or '')
    else:
        msgs = P.build_v11_summary_messages(payload, pack_text, MAAS.get(cid) or '')
    calls = []
    candidates = []
    try:
        r = model_call(msgs, model=args.model, api_key=args.api_key, base_url=args.base_url, thinking_disabled=True, max_tokens=args.max_tokens)
        ans = RV.normalize_ans(parse_json(r.get('text') or ''), r.get('text') or '')
        calls.append({'label': 'primary', 'tokens': r.get('total_tokens'), 'latency_s': r.get('latency_s'), 'finish_reason': r.get('finish_reason'), 'json_ok': bool(ans.get('slots'))})
        candidates.append(('primary', ans))
        val = VE.validate_v11_text(ans.get('human_summary') or '', pack, min_chars=args.min_chars, declared_stages=len(ans.get('timeline_narrative') or []))
        if args.repair and not val['ok']:
            repair_msgs = P.build_v11_repair_messages(ans, pack_text, val['errors'])
            r2 = model_call(repair_msgs, model=args.model, api_key=args.api_key, base_url=args.base_url, thinking_disabled=True, max_tokens=args.max_tokens)
            ans2 = RV.normalize_ans(parse_json(r2.get('text') or ''), r2.get('text') or '')
            calls.append({'label': 'repair', 'tokens': r2.get('total_tokens'), 'latency_s': r2.get('latency_s'), 'finish_reason': r2.get('finish_reason'), 'json_ok': bool(ans2.get('slots'))})
            candidates.append(('repair', ans2))
    except Exception as e:
        candidates.append(('error', {'slots': {}, 'human_summary': '', 'error': str(e)[:300]}))
    best = None
    for label, ans in candidates:
        text = ans.get('human_summary') or ''
        if not text:
            continue
        val = VE.validate_v11_text(text, pack, min_chars=args.min_chars, declared_stages=len(ans.get('timeline_narrative') or []))
        rank = (val['ok'], val['metrics'].get('coverage', 0), val['metrics'].get('chars', 0), -len(val['errors']))
        if best is None or rank > best[0]:
            best = (rank, label, ans, val)
    if best is None:
        base = {'slots': {}, 'human_summary': '', 'timeline_narrative': []}
        text = VE.compose_fallback_summary(pack, base)
        val = VE.validate_v11_text(text, pack, min_chars=args.min_chars)
        best = ((val['ok'], val['metrics'].get('coverage', 0), len(text), -len(val['errors'])), 'fallback', base, val)
    _, label, ans, val = best
    text, notes = SP.apply_postprocess(ans.get('human_summary') or '', pack)
    ans['human_summary'] = text
    val = VE.validate_v11_text(text, pack, min_chars=args.min_chars, declared_stages=len(ans.get('timeline_narrative') or []))
    return {
        'id': cid, 'title': row.get('title') or '', 'status': 'ok' if text else 'error', 'stage': 'summary_only_v11_v19',
        'model': args.model, 'temperature': 0, 'thinking': 'disabled', 'prompt_template': (P.V11_TEMPLATE_VERSION_V21 if getattr(args, 'v21', False) else (P.V11_TEMPLATE_VERSION_V20 if getattr(args, 'v20', False) else P.V11_TEMPLATE_VERSION)),
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'summary': {
            'slots': ans.get('slots') or {}, 'machine_facts': ans.get('machine_facts') or [],
            'timeline_narrative': ans.get('timeline_narrative') or [], 'uncertainties': ans.get('uncertainties') or [],
            'evidence_gaps': ans.get('evidence_gaps') or pack.get('evidence_gaps') or [], 'human_summary': text,
            'validation_errors': val.get('errors') or [], 'validation_v11': val, 'postprocess': notes, 'selected_source': label,
        },
        'event_pack': pack, 'platform_evidence': row.get('platform_evidence') or {}, 'calls': calls,
        'frame_files': files, 'all_frame_count': row.get('all_frame_count'),
    }


def postprocess_only(args):
    path = os.path.join(args.out, 'results.jsonl')
    rows = [json.loads(l) for l in io.open(path, encoding='utf-8') if l.strip()]
    out = []
    for row in rows:
        summary = row.get('summary') or {}
        pack = row.get('event_pack') or {}
        text = summary.get('human_summary') or ''
        text, notes = SP.apply_postprocess(text, pack)
        summary['human_summary'] = text
        summary['postprocess'] = notes
        summary['validation_v11'] = VE.validate_v11_text(text, pack, min_chars=args.min_chars, declared_stages=len(summary.get('timeline_narrative') or []))
        summary['validation_errors'] = summary['validation_v11'].get('errors') or []
        row['summary'] = summary
        out.append(row)
        print(row['id'], summary['validation_errors'], notes, flush=True)
    with io.open(path, 'w', encoding='utf-8') as f:
        for row in out:
            f.write(json.dumps(row, ensure_ascii=False) + '\n')
    print(json.dumps({'postprocess_only': len(out), 'gate_pass': sum(1 for r in out if not ((r.get('summary') or {}).get('validation_errors')))}, ensure_ascii=False))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--api-key', default=os.environ.get('ARK_API_KEY', ''))
    ap.add_argument('--base-url', default='https://maas.zhiruicx.com/token/v1')
    ap.add_argument('--model', default='doubao-seed-2-1-lite')
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--max-tokens', type=int, default=5000)
    ap.add_argument('--min-chars', type=int, default=500)
    ap.add_argument('--repair', action='store_true', default=True)
    ap.add_argument('--out', default=OUT)
    default_out = OUT
    ap.add_argument('--postprocess-only', action='store_true')
    ap.add_argument('--v20', action='store_true')
    ap.add_argument('--v21', action='store_true')
    ap.add_argument('--only', default='')
    ap.add_argument('--no-maas-summary', action='store_true')
    args = ap.parse_args(argv)
    if args.postprocess_only:
        return postprocess_only(args)
    if not args.api_key:
        print('缺少 ARK_API_KEY', file=sys.stderr)
        return 2
    os.makedirs(args.out, exist_ok=True)
    rows = [json.loads(l) for l in io.open(SRC, encoding='utf-8') if l.strip()]
    if getattr(args, 'only', ''):
        wanted = {x.strip() for x in args.only.split(',') if x.strip()}
        rows = [r for r in rows if r.get('id') in wanted]
    results = []
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(run_one, row, args): row['id'] for row in rows}
        for fut in as_completed(futs):
            try:
                rec = fut.result()
            except Exception as e:
                rec = {'id': futs[fut], 'status': 'error', 'error': str(e)[:300]}
            results.append(rec)
            errs = len((rec.get('summary') or {}).get('validation_errors') or [])
            print(rec.get('id'), rec.get('status'), 'errors=%d' % errs, (rec.get('summary') or {}).get('postprocess'), flush=True)
    order = {row['id']: i for i, row in enumerate(rows)}
    results.sort(key=lambda r: order.get(r.get('id'), 99))
    with io.open(os.path.join(args.out, 'results.jsonl'), 'w', encoding='utf-8') as f:
        for rec in results:
            f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    template = P.V11_TEMPLATE_VERSION_V21 if getattr(args, 'v21', False) else (P.V11_TEMPLATE_VERSION_V20 if getattr(args, 'v20', False) else P.V11_TEMPLATE_VERSION)
    report = {'generated_at': datetime.now(timezone.utc).isoformat(), 'n': len(results), 'template': template,
              'gate_pass': sum(1 for r in results if not ((r.get('summary') or {}).get('validation_errors'))),
              'postprocess_cases': sum(1 for r in results if (r.get('summary') or {}).get('postprocess'))}
    json.dump(report, open(os.path.join(args.out, 'run_report.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())