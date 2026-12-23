# -*- coding: utf-8 -*-
"""把标注裁决落成金标修正文件：decision=label 改金标、unclear 标不可判、gold 保持原样。

为什么不直接改回归集：回归集要留档可追溯。修正单独成文件，评测时叠加。
"""
import json, os, sys
sys.path.insert(0, 'eval'); sys.stdout.reconfigure(encoding='utf-8')
import metrics as M
total = json.load(open('证据召回-标注-总表-20261221.json', encoding='utf-8'))
gold = {}
for p in [r'C:\Users\jinxi\Downloads\第五批-21条-金标-20261221-全填.xlsx', '第五批-新增13条-金标-20261221.xlsx']:
    try:
        for k, v in M.load_gold(p).items():
            t = M._norm(v.get('title'))
            if t: gold.setdefault(t, v)
    except Exception: pass
split = json.load(open('回归集-20261221.json', encoding='utf-8'))
title_of = {str(c['id']): c.get('title') or '' for c in split['cases']}
down = set()
_dp = "下架清单-20261221.json"
if os.path.exists(_dp):
    down = set(json.load(open(_dp, encoding="utf-8")).get("ids") or [])
out = {}
for cid, v in sorted(total.items()):
    if cid in down:
        continue
    dec = str(v.get('decision') or '').strip()
    act = str(v.get('act') or '').strip()
    typ = str(v.get('act_type') or '').strip()
    g = gold.get(M._norm(title_of.get(cid, ''))) or {}
    rec = None
    if dec == 'label' and act in ('有', '无'):
        rec = {'has': act, 'type': typ, 'source': '标注', 'old_has': str(g.get('has') or ''), 'old_type': str(g.get('type') or '')}
    elif dec == 'unclear':
        rec = {'has': '', 'type': '', 'source': '不可判', 'old_has': str(g.get('has') or ''), 'old_type': str(g.get('type') or '')}
    elif act in ('有', '无') and not str(g.get('has') or '').strip():
        # 原金标文件里有行但 has 为空 → 也算「未标」（`not g` 会漏掉：一条空壳 dict 为真）
        rec = {'has': act, 'type': typ, 'source': '标注(原金标未标)', 'old_has': '', 'old_type': ''}
    if rec:
        out[cid] = rec
json.dump({'note': '标注裁决形成的金标修正；评测时叠加在回归集之上', 'cases': out},
          open('金标修正-20261221.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
changed = sum(1 for v in out.values() if v['source'] != '不可判' and v['has'] != v['old_has'])
print('修正 %d 条（其中改判定 %d 条，不可判 %d 条）' % (len(out), changed, sum(1 for v in out.values() if v['source'] == '不可判')))