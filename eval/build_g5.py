# -*- coding: utf-8 -*-
"""第 5 组（all-203 / all-007）：不是同一视频，各自标；附 MaaS 链接。"""
import base64, io, json, os, sys
import openpyxl
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
THUMB_W = 320
SIDES = [
    ('all-203', 'heldout2', r'C:\Users\jinxi\Downloads\留出集2-40条-金标-20261220-全填.xlsx', '头条 7711343506081481235'),
    ('all-007', 'heldout3', r'C:\Users\jinxi\Downloads\留出集3-40条-金标-20261221-全填.xlsx', '头条 7719116086574137899'),
]


def thumb(p):
    im = Image.open(p).convert('RGB')
    if im.width > THUMB_W:
        im = im.resize((THUMB_W, int(im.height * THUMB_W / im.width)), Image.LANCZOS)
    b = io.BytesIO(); im.save(b, format='JPEG', quality=72)
    return base64.b64encode(b.getvalue()).decode()


def frames(run, cid):
    root = os.path.join(HERE, 'results', run, 'frames', cid)
    out = []
    if not os.path.isdir(root):
        return out
    for r, _, fs in os.walk(root):
        out += [os.path.join(r, f) for f in sorted(fs) if f.lower().endswith(('.jpg', '.png'))]
    return sorted(out)


def label(x, cid):
    ws = openpyxl.load_workbook(x, data_only=True)['金标回填']
    d = list(ws.iter_rows(values_only=True)); head = [str(h) for h in d[0]]; idx = {h: i for i, h in enumerate(head)}
    for r in d[1:]:
        if str(r[idx['用例']]) == cid:
            return {'has': str(r[idx['人工·是否有违规(有/无/看不清)']]),
                    'type': str(r[idx['人工·违规类型']]),
                    'note': str(r[idx['人工·备注']] or ''),
                    'title': str(r[idx['标题']] or '')}
    return {}


def maas(cid):
    for c in json.load(open(os.path.join(HERE, 'cases-all.json'), encoding='utf-8'))['cases']:
        if c.get('id') == cid:
            return c.get('maas_task') or ''
    return ''


def esc(s):
    return (str(s or '').replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;'))


def main():
    cols = []
    for cid, run, x, src in SIDES:
        L = label(x, cid)
        imgs = ''.join('<img src="data:image/jpeg;base64,%s">' % thumb(p) for p in frames(run, cid)[:10])
        cols.append(f'''<div class="side" data-id="{cid}">
  <h3>{cid} <span class="src">{src} · {len(frames(run, cid))} 帧 · <a href="{maas(cid)}" target="_blank">MaaS</a></span></h3>
  <p class="lab">原标注：<b>{esc(L.get('has'))}</b> {esc(L.get('type'))}<br><span>{esc(L.get('note'))}</span></p>
  <div class="imgs">{imgs}</div>
  <div class="form">
    <div class="row"><label>判定</label>
      <button class="opt" data-f="has" data-v="有">有</button>
      <button class="opt" data-f="has" data-v="无">无</button>
      <button class="opt" data-f="has" data-v="看不清">看不清</button></div>
    <div class="row"><label>类型</label><select data-f="type"><option value="">（选）</option>
      <option>压线</option><option>占两个车位</option><option>堵通道</option><option>停人行道或黄线区</option>
      <option>事故/碰撞</option><option>无违规</option><option>看不清</option></select></div>
    <div class="row"><label>备注</label><input data-f="note" placeholder="一句话"></div>
  </div>
</div>''')
    css = open(os.path.join(HERE, 'review_page.css'), encoding='utf-8').read() + '''
.cols{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.side{background:#fff;border:1px solid #e5e6eb;border-radius:6px;padding:12px 14px}
.side h3{font-size:14px;margin:0 0 6px}.side .src{color:#86909c;font-weight:400;font-size:12px}
.side .lab{font-size:12px;color:#4e5969;margin:0 0 8px}.side .lab span{color:#86909c}
.side .imgs{display:flex;gap:6px;overflow-x:auto;padding-bottom:6px}
.side .imgs img{height:140px;border-radius:3px;flex:0 0 auto}
'''
    js = '''
const KEY='g5_v1';const store=JSON.parse(localStorage.getItem(KEY)||'{}');
function save(){localStorage.setItem(KEY,JSON.stringify(store))}
document.querySelectorAll('.side').forEach(s=>{const id=s.dataset.id;const d=store[id]||(store[id]={has:'',type:'',note:''});
 s.querySelectorAll('.opt').forEach(b=>{if(d.has===b.dataset.v)b.classList.add('on');b.onclick=()=>{d.has=b.dataset.v;s.querySelectorAll('.opt').forEach(x=>x.classList.toggle('on',x===b));save()};});
 s.querySelectorAll('select').forEach(e=>{const f=e.dataset.f;e.value=d[f]||'';e.onchange=()=>{d[f]=e.value;save()};});
 const n=s.querySelector('input[data-f="note"]');n.value=d.note||'';n.oninput=()=>{d.note=n.value;save()};
});
document.getElementById('exp').onclick=()=>{const b=new Blob([JSON.stringify(store,null,1)],{type:'application/json'});const a=document.createElement('a');a.href=URL.createObjectURL(b);a.download='g5.json';a.click()};
'''
    html = '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>第 5 组金标</title><style>%s</style></head><body>' % css
    html += '<div class="top"><h1>第 5 组 · all-203 / all-007（两条不同视频）</h1><span class="sp"></span><button id="exp">导出 JSON</button></div>'
    html += '<div class="wrap"><p style="color:#4e5969">已核实：两条是不同视频（头条 ID 不同），各自独立判定。</p><div class="cols">' + ''.join(cols) + '</div></div>'
    html += '<script>' + js + '</script></body></html>'
    out = os.path.join(ROOT, '第5组-金标-20261221.html')
    open(out, 'w', encoding='utf-8').write(html)
    print(out, round(os.path.getsize(out)/1e6, 1), 'MB')


if __name__ == '__main__':
    main()