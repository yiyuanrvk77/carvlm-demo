import json, urllib.request
base='https://maas.zhiruicx.com/token/v1'
key='ak_ea9d92b5-e0e0-4485-a85e-a0cbf2d91cdee9d6783b-e26a-4408-9a60-aa2c64ce0a49'
for path in ['/models','/model_list']:
    try:
        req=urllib.request.Request(base+path, headers={'Authorization':'Bearer '+key})
        with urllib.request.urlopen(req, timeout=20) as r:
            t=r.read().decode()
            print(path, r.status, t[:2000])
    except Exception as e:
        print(path, 'ERR', str(e)[:200])