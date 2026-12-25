import base64, io, json, urllib.request, urllib.error
from PIL import Image, ImageDraw
key='ak_ea9d92b5-e0e0-4485-a85e-a0cbf2d91cdee9d6783b-e26a-4408-9a60-aa2c64ce0a49'
im=Image.new('RGB',(640,360),(20,90,200))
d=ImageDraw.Draw(im)
d.rectangle([60,60,580,300],fill=(250,250,250))
d.text((200,150),'7391',fill=(200,0,0))
buf=io.BytesIO(); im.save(buf,format='PNG')
url='data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode()
msgs=[{'role':'user','content':[{'type':'text','text':'图里白色矩形上的红色数字是什么？只回数字。'},{'type':'image_url','image_url':{'url':url}}]}]
for m in ['doubao-seed-2-1-lite','doubao-seed-2-0-lite','glm-5.3-flash','deepseek-v4-flash','deepseek-v4-pro']:
    body={'model':m,'messages':msgs,'max_tokens':200}
    req=urllib.request.Request('https://maas.zhiruicx.com/token/v1/chat/completions',data=json.dumps(body).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer '+key})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            d=json.loads(r.read().decode())
            u=d.get('usage') or {}
            c=(d['choices'][0]['message'].get('content') or '').strip()
            print('%-24s pt=%-7s ct=%-6s msg=%s' % (m, u.get('prompt_tokens'), u.get('completion_tokens'), c[:60].replace(chr(10),' ')))
    except urllib.error.HTTPError as e:
        print('%-24s HTTP %s %s' % (m, e.code, e.read().decode()[:120]))
    except Exception as e:
        print('%-24s ERR %s' % (m, str(e)[:100]))