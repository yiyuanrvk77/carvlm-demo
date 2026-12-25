import json, urllib.request, urllib.error
key='ak_ea9d92b5-e0e0-4485-a85e-a0cbf2d91cdee9d6783b-e26a-4408-9a60-aa2c64ce0a49'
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