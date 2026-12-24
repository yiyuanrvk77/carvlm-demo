# -*- coding: utf-8 -*-
import glob, io, json, os, sys
sys.path.insert(0, 'eval')
import platform_enrich as PE
KEY = os.environ['MAAS_API_KEY']
cache = json.load(io.open('eval/maas-detail-cache.json', encoding='utf-8'))
gold = {r['id']: r for r in json.load(io.open('_merged37_v2.json', encoding='utf-8'))}
down = set((json.load(io.open('下架清单-20261221.json', encoding='utf-8')) or {}).get('ids') or [])
stat = {'n':0,'asr':0,'shots':0,'shots_fr':0,'both':0}
rows = []
for cid, v in sorted(cache.items()):
    if cid in down: continue
    tid = v.get('task_id')
    if not tid: continue
    try:
        ev = PE.evidence('https://maas.zhiruicx.com/analyse-admin/tasks/' + tid, KEY)
    except Exception as e:
        continue
    stat['n'] += 1
    if ev['asr_text'].strip(): stat['asr'] += 1
    if ev['shots']: stat['shots'] += 1
    rows.append({'id': cid, 'asr': len(ev['asr_text']), 'shots': len(ev['shots']),
                 'gold': (gold.get(cid) or {}).get('人工行为类型')})
print(json.dumps(stat, ensure_ascii=False))
print('有 ASR %d/%d；有镜头分段 %d/%d' % (stat['asr'], stat['n'], stat['shots'], stat['n']))
json.dump(rows, io.open('_platform_enrich_149.json','w',encoding='utf-8'), ensure_ascii=False, indent=1)