import io, json, sys
sys.path.insert(0,'eval')
import platform_enrich as PE
import os
KEY=os.environ['MAAS_API_KEY']
cache=json.load(io.open('eval/maas-detail-cache.json',encoding='utf-8'))
g=json.load(io.open('_merged37_v2.json',encoding='utf-8'))
labeled={r['id'] for r in g}
rows=[]
for cid,v in sorted(cache.items()):
    if cid in labeled: continue
    tid=v.get('task_id')
    if not tid: continue
    rows.append({'id':cid,'task_id':tid,'title':(v.get('title') or '')[:70],'fc':v.get('frame_count') or 0,'body':(v.get('body') or '')[:80]})
print(len(rows))
json.dump(rows, io.open('_negpool_raw.json','w',encoding='utf-8'), ensure_ascii=False, indent=1)