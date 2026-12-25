import base64, json, urllib.request, urllib.error, sys
key='ak_ea9d92b5-e0e0-4485-a85e-a0cbf2d91cdee9d6783b-e26a-4408-9a60-aa2c64ce0a49'
path=r'C:/Users/jinxi/Documents/deepseek-harness/default-workspace/carvlm-demo/eval/results_c8_lite/frames/b5-72/m_00.jpg'
b=base64.b64encode(open(path,'rb').read()).decode()
url='data:image/jpeg;base64,'+b
msgs=[{'role':'user','content':[{'type':'text','text':'用一句话描述这张图：画面里有什么车？地面有没有标线？'},{'type':'image_url','image_url':{'url':url}}]}]
for m in ['doubao-seed-2-1-lite','glm-5.3-flash','deepseek-v4-flash','deepseek-v4-pro']:
    body={'model':m,'messages':msgs,'max_tokens':120}
    req=urllib.request.Request('https://maas.zhiruicx.com/token/v1/chat/completions',data=json.dumps(body).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer '+key})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            d=json.loads(r.read().decode())
            print('---',m,'usage',d.get('usage'))
            print((d['choices'][0]['message'].get('content') or '')[:300].replace(chr(10),' '))
    except urllib.error.HTTPError as e:
        print('---',m,'HTTP',e.code,e.read().decode()[:180])
    except Exception as e:
        print('---',m,'ERR',str(e)[:150])