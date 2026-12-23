import json, sys
sys.stdout.reconfigure(encoding='utf-8')
v2 = json.load(open('回归集-20261221-v2.json', encoding='utf-8'))
by = {str(c['id']): c for c in v2['cases']}
for cid in ('b5-6','b5-91','b5-218'):
    c = by.get(cid)
    print(cid, 'in v2:', bool(c), c and {k: c.get(k) for k in ('pool','gold_has','gold_type','batch','run')})
gf = json.load(open('金标修正-20261221.json', encoding='utf-8'))['cases']
for cid in ('b5-6','b5-91','b5-218'): print('goldfix', cid, gf.get(cid))
print('total n', len(json.load(open('证据召回-标注-总表-20261221.json', encoding='utf-8'))))