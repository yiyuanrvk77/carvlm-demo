
# -*- coding: utf-8 -*-
"""生成 eval/cases.json：从 30 条纯 car 样本里挑"表现不好"的，并接上可下载的原始链接。

选择规则（可复现）：
  reasons 至少命中一条：invalid（无目标/失败）、brand_unknown、violation_unknown
  然后按 reasons 数量降序，取前 --limit 条。

数据来源：
  car30_YOLO_AB-20261218.xlsx  —— 系统输出（有效性/品牌/违规/证据）
  226条新采集任务-20261218.xlsx —— 原始 URL、平台、帧数、OCR 汇总、AI 摘要
  四批全量清单-653条-20261217.xlsx —— 边界子类型、原 AI 摘要（仅作泄露检查来源）
"""
import argparse, json, re, sys, unicodedata
import openpyxl

sys.stdout.reconfigure(encoding='utf-8')

def load(path):
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb.worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    hdr = [str(c).strip() if c is not None else '' for c in rows[0]]
    return [{hdr[i]: ('' if v is None else str(v).strip()) for i, v in enumerate(r) if i < len(hdr)} for r in rows[1:]]

def norm(s):
    s = unicodedata.normalize('NFKC', s or '').lower()
    return re.sub(r'[^0-9a-z\u4e00-\u9fff]+', '', s)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default='eval/cases.json')
    ap.add_argument('--limit', type=int, default=30)
    args = ap.parse_args()

    c30 = load('car30_YOLO_AB-20261218.xlsx')
    r226 = {norm(x['标题']): x for x in load('226条新采集任务-20261218.xlsx') if x.get('标题')}
    r653 = {norm(x['标题']): x for x in load('四批全量清单-653条-20261217.xlsx') if x.get('标题')}

    cases, skipped = [], []
    for row in c30:
        key = norm(row['标题'])
        src = r226.get(key) or {}
        meta = r653.get(key) or {}
        valid = row.get('B有效性', '')
        brand = row.get('B品牌', '')
        viol = row.get('B违规', '')

        reasons = []
        if valid != '有效':
            reasons.append('invalid')
        if brand == 'unknown':
            reasons.append('brand_unknown')
        if viol == 'unknown':
            reasons.append('violation_unknown')
        if not reasons:
            continue

        url = src.get('URL', '')
        if not url:
            skipped.append({'title': row['标题'], 'why': 'no_url'})
            continue

        cases.append({
            'id': 'c30-%02d' % int(row['#']),
            'title': row['标题'],
            'url': url,
            'platform': src.get('平台', ''),
            'batch': 'car30',
            'seq': int(row['#']),
            'subtype': meta.get('类型', ''),
            'maas_task': row.get('Maas任务', ''),
            'frames_reported': src.get('帧数', ''),
            'status': src.get('状态', ''),
            'fail_reason': src.get('失败原因', ''),
            'duration_s': None,
            'system': {
                'valid': valid,
                'brand': brand,
                'violation': viol,
                'frames': row.get('B目标帧', ''),
                'evidence': row.get('B证据', ''),
                'tokens': row.get('tokens', ''),
            },
            # 以下字段禁止进入提示词
            'summary': src.get('AI分析摘要', '') or meta.get('原AI摘要', ''),
            'review_note': row.get('人工复核', ''),
            'expect': '',
            # 允许作为模型输入（来自画面像素，不是人工标注）
            'ocr': src.get('OCR汇总', ''),
            'reasons': reasons,
        })

    cases.sort(key=lambda c: (-len(c['reasons']), c['seq']))
    cases = cases[:args.limit]

    out = {
        'generated_at': '2026-12-18',
        'note': 'id/title/summary/subtype/review_note/expect 均为禁入字段，只用于泄露检查与报告，不送模型。',
        'cases': cases,
    }
    with open(args.out, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)

    from collections import Counter
    cnt = Counter(r for c in cases for r in c['reasons'])
    print('cases:', len(cases), 'skipped:', len(skipped))
    print('reasons:', dict(cnt))
    print('with url:', sum(1 for c in cases if c['url']))
    for c in cases[:5]:
        print(' ', c['id'], c['reasons'], c['system']['brand'], c['system']['violation'], (c['url'] or '')[:60])

if __name__ == '__main__':
    main()
