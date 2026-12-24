# -*- coding: utf-8 -*-
import io, json
media = {x['id']: x for x in json.load(io.open('_media_audit_37.json', encoding='utf-8'))}
pr = json.load(io.open('_pr_after_gold_fix.json', encoding='utf-8'))['new']
rows = pr['rows']
novis = {k for k, v in media.items() if v.get('visual') is False}
kept = [r for r in rows if r['id'] not in novis]
tp = sum(1 for r in kept if r['verdict'] == 'TP')
fn = sum(1 for r in kept if r['verdict'] == 'FN')
fp = sum(1 for r in kept if r['verdict'] == 'FP')
tn = sum(1 for r in kept if r['verdict'] == 'TN')
print('剔除无画面后:', {'tp': tp, 'fp': fp, 'fn': fn, 'tn': tn,
      'precision': round(100.0*tp/(tp+fp), 1) if tp+fp else None,
      'recall': round(100.0*tp/(tp+fn), 1) if tp+fn else None})
print('被剔除的:', [(r['id'], r['gold'], r['verdict']) for r in rows if r['id'] in novis])
print('原:', {k: pr[k] for k in ('tp','fp','fn','tn','precision','recall','sensitivity_recall','type_agreement')})
