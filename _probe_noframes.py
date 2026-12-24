# -*- coding: utf-8 -*-
import io, json, os, urllib.request
KEY = os.environ['MAAS_API_KEY']
cache = json.load(io.open('eval/maas-detail-cache.json', encoding='utf-8'))
for cid in ['b5-91','b5-265','b5-252']:
    tid = cache[cid]['task_id']
    req = urllib.request.Request('https://maas.zhiruicx.com/api/v1/tasks/' + tid,
                                 headers={'Authorization': 'Bearer ' + KEY})
    res = json.loads(urllib.request.urlopen(req, timeout=30).read().decode())['data']['result']
    print('=====', cid, 'unit=', res.get('unit_type'), 'frames=', res.get('frame_count'))
    for k in ('media','assets','source_media','url','original_url','status','stages','post_status'):
        v = res.get(k)
        s = json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v
        print(' ', k, '=', (s or '')[:300])
