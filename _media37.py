# -*- coding: utf-8 -*-
import io, json, os, sys
sys.path.insert(0, 'eval')
import fetch as FETCH
KEY = os.environ['MAAS_API_KEY']
gold = json.load(io.open('_merged37_v2.json', encoding='utf-8'))
cache = json.load(io.open('eval/maas-detail-cache.json', encoding='utf-8'))
out = []
for r in gold:
    cid = r['id']
    c = cache.get(cid) or {}
    tid = c.get('task_id')
    if not tid:
        out.append({'id': cid, 'err': 'no_task'})
        continue
    try:
        info = FETCH.maas_media_info('https://maas.zhiruicx.com/analyse-admin/tasks/' + tid, KEY)
    except Exception as e:
        out.append({'id': cid, 'err': repr(e)[:60]})
        continue
    visual = (info.get('n_frames') or 0) > 0 or any(k in ('image', 'video') for k in info.get('kinds') or [])
    out.append({'id': cid, 'unit': info.get('unit_type'), 'frames': info.get('n_frames'),
                'kinds': info.get('kinds'), 'visual': visual,
                'gold': (r.get('人工行为类型') or '').strip()})
json.dump(out, io.open('_media_audit_37.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
novis = [x for x in out if x.get('visual') is False]
print('无可用画面：', [(x['id'], x['unit'], x['kinds'], x['gold']) for x in novis])
print('总数', len(out), '无画面', len(novis))
