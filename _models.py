import os
import json, urllib.request
base='https://maas.zhiruicx.com/token/v1'
key='os.environ.get("MAAS_API_KEY", "")'
for path in ['/models','/model_list']:
    try:
        req=urllib.request.Request(base+path, headers={'Authorization':'Bearer '+key})
        with urllib.request.urlopen(req, timeout=20) as r:
            t=r.read().decode()
            print(path, r.status, t[:2000])
    except Exception as e:
        print(path, 'ERR', str(e)[:200])