$code = @'
# -*- coding: utf-8 -*-
import base64, glob, io, json, os
from PIL import Image
cases=json.load(io.open('_fx45v2.json',encoding='utf-8'))
for c in cases:
    ps=sorted(glob.glob(os.path.join(c['frames_dir'],'*.jpg')))
    if not ps:
        c['thumbs']=[]; c['n_frames']=0; continue
    step=max(1,len(ps)//4)
    sel=ps[::step][:4]
    th=[]
    for p in sel:
        im=Image.open(p).convert('RGB')
        r=min(300/im.width, 170/im.height)
        im=im.resize((max(1,int(im.width*r)), max(1,int(im.height*r))))
        b=io.BytesIO(); im.save(b,'JPEG',quality=68)
        th.append('data:image/jpeg;base64,'+base64.b64encode(b.getvalue()).decode())
    c['thumbs']=th; c['n_frames']=len(ps)
with io.open('_fx45v2_thumbs.json','w',encoding='utf-8') as f:
    json.dump(cases, f, ensure_ascii=False)
print('ok', len(cases), sum(1 for c in cases if c['thumbs']))
'@
Set-Content -Path '_fx2.py' -Value $code -Encoding UTF8