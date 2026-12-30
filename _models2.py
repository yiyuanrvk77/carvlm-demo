import os
import json, urllib.request
key='os.environ.get("MAAS_API_KEY", "")'
req=urllib.request.Request('https://maas.zhiruicx.com/token/v1/models', headers={'Authorization':'Bearer '+key})
raw=urllib.request.urlopen(req, timeout=20).read().decode()
d=json.loads(raw)['data']
with open('C:/Users/jinxi/Documents/deepseek-harness/default-workspace/carvlm-demo/_maas_models.json','w',encoding='utf-8') as f:
    json.dump(d, f, ensure_ascii=False, indent=1)
print('total', len(d))
for m in d:
    if m.get('tokenwise_model_type')=='chat':
        print(m['id'], '| vision=', m.get('supports_vision'), '| ctx=', m.get('context_window'), '| max_out=', m.get('max_output_tokens'))