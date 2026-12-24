# -*- coding: utf-8 -*-
import io, json, os, re, urllib.request
KEY = os.environ['MAAS_API_KEY']
cache = json.load(io.open('eval/maas-detail-cache.json', encoding='utf-8'))
for cid in ['b5-265','b5-252','b5-91']:
    tid = cache[cid]['task_id']
    req = urllib.request.Request('https://maas.zhiruicx.com/api/v1/tasks/' + tid,
                                 headers={'Authorization': 'Bearer ' + KEY})
    res = json.loads(urllib.request.urlopen(req, timeout=30).read().decode())['data']['result']
    body = res.get('body') or ''
    an = res.get('analysis')
    if isinstance(an, str):
        try: an = json.loads(an)
        except Exception: an = {}
    print('=====', cid, 'body_len=', len(body))
    print('  body:', body[:200].replace(chr(10), ' '))
    print('  facts:', json.dumps((an or {}).get('facts') or [], ensure_ascii=False)[:300])
    print('  entities:', json.dumps(((an or {}).get('entities') or {}), ensure_ascii=False)[:200])
    urls = re.findall(r'https?://[^\s"\')]+', body)
    print('  urls in body:', urls[:5])
    m = res.get('media') or []
    print('  media kinds:', [(x.get('kind'), (x.get('url') or '')[:60]) for x in m if isinstance(x, dict)][:5])
