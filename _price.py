import os
import json, urllib.request, urllib.error
key='os.environ.get("MAAS_API_KEY", "")'
paths=['/pricing','/price','/models/pricing','/billing/pricing','/plans','/quota','/usage','/me','/account']
for p in paths:
    try:
        req=urllib.request.Request('https://maas.zhiruicx.com/token/v1'+p, headers={'Authorization':'Bearer '+key})
        with urllib.request.urlopen(req, timeout=15) as r:
            print(p, r.status, r.read().decode()[:400])
    except urllib.error.HTTPError as e:
        print(p, 'HTTP', e.code)
    except Exception as e:
        print(p, 'ERR', str(e)[:120])