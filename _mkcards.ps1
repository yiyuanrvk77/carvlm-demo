$code = @'
import base64, glob, io, json, os
from PIL import Image
rows=[json.loads(l) for l in io.open('eval/results_neg30/results.jsonl',encoding='utf-8') if l.strip()]
cache=json.load(io.open('eval/maas-detail-cache.json',encoding='utf-8'))
out=[]
for r in rows:
    cid=r['id']
    ps=sorted(glob.glob('eval/results_neg30/frames/' + cid + '/*.jpg'))[:4]
    thumbs=[]
    for p in ps:
        im=Image.open(p).convert('RGB')
        r2=min(240/im.width, 150/im.height)
        im=im.resize((max(1,int(im.width*r2)), max(1,int(im.height*r2))))
        b=io.BytesIO(); im.save(b,'JPEG',quality=70)
        thumbs.append('data:image/jpeg;base64,'+base64.b64encode(b.getvalue()).decode())
    c=cache.get(cid,{})
    out.append({'id':cid,'title':(c.get('title') or '')[:60],
                'task':'https://maas.zhiruicx.com/analyse-admin/tasks/'+(c.get('task_id') or ''),
                'status':r.get('status'),'reason':r.get('reason') or '',
                'types':r.get('violation_types') or [],'thumbs':thumbs})
with io.open('_neg_cards.json','w',encoding='utf-8') as f:
    json.dump(out, f, ensure_ascii=False)
print(len(out))
'@
Set-Content -Path '_mkcards.py' -Value $code -Encoding UTF8