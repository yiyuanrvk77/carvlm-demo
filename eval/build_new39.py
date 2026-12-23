# -*- coding: utf-8 -*-
"""新增 39 条（batch3 37 + p0 2）标注页，MaaS/原链接在标题行。"""
import base64, io, json, os, re
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TW = 320

def thumb(p):
    im = Image.open(p).convert('RGB')
    if im.width > TW: im = im.resize((TW, int(im.height*TW/im.width)), Image.LANCZOS)
    b = io.BytesIO(); im.save(b, format='JPEG', quality=72)
    return base64.b64encode(b.getvalue()).decode()

def frames(run, cid):
    root = os.path.join(HERE,'results',run,'frames',cid); out=[]
    if not os.path.isdir(root): return out
    for r,_,fs in os.walk(root): out += [os.path.join(r,f) for f in sorted(fs) if f.lower().endswith(('.jpg','.png'))]
    return sorted(out)

def esc(s):
    return str(s or '').replace('&','&amp;').replace('<','&lt;').replace('>','&gt;').replace('"','&quot;')

def main():
    b3 = {c['id']: c for c in json.load(open(os.path.join(HERE,'batch3-new.json'),encoding='utf-8'))['cases']}
    p0 = {c['id']: c for c in json.load(open(os.path.join(HERE,'p0-cases.json'),encoding='utf-8'))['cases']}
    items=[]
    for run, srcs, tag in (('b3run', b3, 'MaaS帧'), ('p0run', p0, '本地视频')):
        rows=[json.loads(l) for l in open(os.path.join(HERE,'results',run,'results.jsonl'),encoding='utf-8') if l.strip()]
        for r in rows:
            if r.get('status')!='ok': continue
            cid=r['id']; s=srcs.get(cid,{})
            items.append({'run':run,'id':cid,'title':r.get('title') or s.get('title'),'tag':tag,
                          'maas':s.get('maas_task') or '','url':s.get('url') or '',
                          'types':r.get('violation_types') or [],'frames':frames(run,cid)})
    cards=[]
    for i,it in enumerate(items,1):
        imgs=''.join('<img src="data:image/jpeg;base64,%s">'%thumb(p) for p in it['frames'][:10])
        if it['maas']: link='<a class="maas" href="%s" target="_blank">MaaS 任务</a>'%esc(it['maas'])
        elif it['url']: link='<a class="maas" href="%s" target="_blank">原链接</a>'%esc(it['url'])
        else: link=''
        cards.append('''<section class="card" data-id="{id}">
  <header><span class="idx">{i}</span><b>{id}</b><span class="grp">{tag}</span>{link}<span class="t">{title}</span></header>
  <div class="sys"><span class="tag">系统判：{vio}</span><span>{n} 帧</span></div>
  <div class="imgs">{imgs}</div>
  <div class="form">
    <div class="row"><label>有违规？</label>
      <button class="opt" data-f="has" data-v="有">有</button>
      <button class="opt" data-f="has" data-v="无">无</button>
      <button class="opt" data-f="has" data-v="看不清">看不清</button></div>
    <div class="row"><label>类型</label><select data-f="type"><option value="">（选）</option><option>压线</option><option>占两个车位</option><option>堵通道</option><option>停人行道或黄线区</option><option>逆行</option><option>闯红灯</option><option>停禁停区</option><option>变道加塞</option><option>事故/碰撞</option><option>无违规</option></select></div>
    <div class="row"><label>系统对错</label><select data-f="correct"><option value="">（选）</option><option>对</option><option>错</option><option>部分</option></select></div>
    <div class="row"><label>备注</label><input data-f="note" placeholder="说偏/漏了什么"></div>
  </div></section>'''.format(id=it['id'], i=i, tag=it['tag'], link=link, title=esc(it['title']),
                            vio=esc('/'.join(it['types']) or '无'), n=len(it['frames']), imgs=imgs))
    css=open(os.path.join(HERE,'review_page.css'),encoding='utf-8').read()+'\n.card header{display:flex;gap:10px;align-items:center;flex-wrap:wrap}\n.grp{background:#e8f3ff;color:#165dff;border-radius:3px;padding:0 6px;font-size:12px}\na.maas{background:#165dff;color:#fff!important;border-radius:3px;padding:1px 8px;font-size:12px;text-decoration:none}\n.card .t{color:#4e5969;flex:1;min-width:180px;font-size:13px}\n'
    js='''const KEY='new39_v1';const store=JSON.parse(localStorage.getItem(KEY)||'{}');
function save(){localStorage.setItem(KEY,JSON.stringify(store));pg()}
function pg(){let n=0;document.querySelectorAll('.card').forEach(c=>{const d=store[c.dataset.id]||{};if(d.has&&d.correct)n++;});document.getElementById('pg').textContent=`已填 ${n}/${document.querySelectorAll('.card').length}`}
document.querySelectorAll('.card').forEach(c=>{const id=c.dataset.id;const d=store[id]||(store[id]={has:'',type:'',correct:'',note:''});
c.querySelectorAll('.opt').forEach(b=>{if(d.has===b.dataset.v)b.classList.add('on');b.onclick=()=>{d.has=b.dataset.v;c.querySelectorAll('.opt').forEach(x=>x.classList.toggle('on',x===b));save()};});
c.querySelectorAll('select').forEach(s=>{const f=s.dataset.f;s.value=d[f]||'';s.onchange=()=>{d[f]=s.value;save()};});
const n=c.querySelector('input[data-f="note"]');n.value=d.note||'';n.oninput=()=>{d.note=n.value;save()};});
pg();
document.getElementById('exp').onclick=()=>{const b=new Blob([JSON.stringify(store,null,1)],{type:'application/json'});const a=document.createElement('a');a.href=URL.createObjectURL(b);a.download='new39.json';a.click()};'''
    html='<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>新增 39 条</title><style>%s</style></head><body>'%css
    html+='<div class="top"><h1>新增 39 条（batch3 37 + 本地 2）</h1><span id="pg"></span><span class="sp"></span><button id="exp">导出 JSON</button></div>'
    html+='<div class="wrap"><p style="color:#4e5969">MaaS 链接在标题行；只看画面，拿不准选“看不清”。</p>'+'\n'.join(cards)+'</div><script>'+js+'</script></body></html>'
    out=os.path.join(ROOT,'待标-新增39条-20261221.html')
    open(out,'w',encoding='utf-8').write(html)
    print(out,len(items),round(os.path.getsize(out)/1e6,1),'MB')

if __name__=='__main__': main()