import json, urllib.request, urllib.error
key='ak_ea9d92b5-e0e0-4485-a85e-a0cbf2d91cdee9d6783b-e26a-4408-9a60-aa2c64ce0a49'
def probe(body, tag):
    req=urllib.request.Request('https://maas.zhiruicx.com/token/v1/chat/completions',
        data=json.dumps(body, ensure_ascii=False).encode(),
        headers={'Content-Type':'application/json','Authorization':'Bearer '+key})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            d=json.loads(r.read().decode())
            print(tag, 'OK', json.dumps(d.get('usage'), ensure_ascii=False))
    except urllib.error.HTTPError as e:
        print(tag, 'HTTP', e.code, e.read().decode()[:200])
    except Exception as e:
        print(tag, 'ERR', str(e)[:150])
imgs=[1,2,3,4,5,6]
url='https://yiyuanrvk77.github.io/carvlm-demo/evidence-v2.html'
content=[{'type':'text','text':'这是什么？一句话。'}]+[{'type':'image_url','image_url':{'url':url}} for _ in imgs]
probe({'model':'deepseek-v4-flash','messages':[{'role':'user','content':content}],'max_tokens':50}, 'flash 6imgs')
probe({'model':'doubao-seed-2-1-lite','messages':[{'role':'user','content':content}],'max_tokens':50}, 'lite 6imgs')