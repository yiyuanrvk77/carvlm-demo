# -*- coding: utf-8 -*-
import io, json, os, urllib.request
from PIL import Image
KEY = os.environ['MAAS_API_KEY']
cache = json.load(io.open('eval/maas-detail-cache.json', encoding='utf-8'))
tid = cache['b5-91']['task_id']
req = urllib.request.Request('https://maas.zhiruicx.com/api/v1/tasks/' + tid, headers={'Authorization': 'Bearer ' + KEY})
res = json.loads(urllib.request.urlopen(req, timeout=30).read().decode())['data']['result']
url = (res.get('media') or [{}])[0].get('url')
os.makedirs('_probe_frames', exist_ok=True)
dst = '_probe_frames/b5-91_cover.png'
r = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30)
open(dst, 'wb').write(r.read())
im = Image.open(dst)
print('size', im.size, 'mode', im.mode, 'bytes', os.path.getsize(dst))
