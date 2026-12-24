# -*- coding: utf-8 -*-
import io, json, os, sys, urllib.request
sys.path.insert(0, 'eval')
import fetch as FETCH
cache = json.load(io.open('eval/maas-detail-cache.json', encoding='utf-8'))
KEY = os.environ['MAAS_API_KEY']
outdir = '_probe_frames/b5-91'
got = FETCH.maas_frames('https://maas.zhiruicx.com/analyse-admin/tasks/' + cache['b5-91']['task_id'], KEY, outdir)
print('b5-91 frames:', got)
# try cover url directly
tid = cache['b5-91']['task_id']
req = urllib.request.Request('https://maas.zhiruicx.com/api/v1/tasks/' + tid, headers={'Authorization': 'Bearer ' + KEY})
res = json.loads(urllib.request.urlopen(req, timeout=30).read().decode())['data']['result']
url = (res.get('media') or [{}])[0].get('url')
print('cover url:', (url or '')[:120])
try:
    r = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30)
    data = r.read()
    print('download ok bytes:', len(data), 'ctype:', r.headers.get('Content-Type'))
except Exception as e:
    print('download failed:', repr(e)[:200])
