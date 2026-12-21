# -*- coding: utf-8 -*-
"""合并待标 39 条（第五批新增 13 + 留出集5 26），MaaS 链接放在每张卡顶部。"""
import base64, io, json, os, re, sys
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
THUMB_W = 320


def parse(s):
    try:
        return json.loads(s)
    except Exception:
        m = re.search(r'\{.*\}', s or '', re.S)
        try:
            return json.loads(m.group(0)) if m else {}
        except Exception:
            return {}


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


def esc(s):
    return (str(s or '').replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;'))


def load(run):
    rows = [json.loads(l) for l in open(os.path.join(HERE, 'results', run, 'results.jsonl'), encoding='utf-8') if l.strip()]
    return [r for r in rows if r.get('status') == 'ok']


def main():
    b5 = {c['id']: c for c in json.load(open(os.path.join(HERE, 'b5x-cases.json'), encoding='utf-8'))['cases']}
    allc = {c['id']: c for c in json.load(open(os.path.join(HERE, 'cases-all.json'), encoding='utf-8'))['cases']}
    items = []
    for group, run in (('第五批新增', 'b5xrun'), ('留出集5', 'final_img')):
        for r in load(run):
            cid = r['id']
            maas = (allc.get(cid) or {}).get('maas_task') or ''
            src = (b5.get(cid) or {}).get('url') or ''
            items.append({'group': group, 'run': run, 'id': cid, 'title': r.get('title'),
                          'maas': maas, 'src': src, 'types': r.get('violation_types') or [],
                          'frames': frames(run, cid)})
    cards = []
    for i, it in enumerate(items, 1):
        imgs = ''.join('<img src="data:image/jpeg;base64,%s">' % thumb(p) for p in it['frames'][:10])
        link = ''
        if it['maas']:
            link = '<a class="maas" href="%s" target="_blank">MaaS 任务</a>' % esc(it['maas'])
        elif it['src']:
            link = '<a class="maas" href="%s" target="_blank">原链接</a>' % esc(it['src'])
        cards.append(f'''<section class="card" data-id="{it['id']}">
  <header><span class="idx">{i}</span><b>{it['id']}</b><span class="grp">{it['group']}</span>{link}
    <span class="t">{esc(it['title'])}</span></header>
  <div class="sys"><span class="tag">系统判：{esc('/'.join(it['types']) or '无')}</span><span>{len(it['frames'])} 帧</span></div>
  <div class="imgs">{imgs}</div>
  <div class="form">
    <div class="row"><label>有违规？</label>
      <button class="opt" data-f="has" data-v="有">有</button>
      <button class="opt" data-f="has" data-v="无">无</button>
      <button class="opt" data-f="has" data-v="看不清">看不清</button></div>
    <div class="row"><label>类型</label><select data-f="type"><option value="">（选）</option>
      <option>压线</option><option>占两个车位</option><option>堵通道</option><option>停人行道或黄线区</option>
      <option>逆行</option><option>闯红灯</option><option>停禁停区</option><option>变道加塞</option><option>事故/碰撞</option><option>无违规</option></select></div>
    <div class="row"><label>系统对错</label><select data-f="correct"><option value="">（选）</option><option>对</option><option>错</option><option>部分</option></select></div>
    <div class="row"><label>备注</label><input data-f="note" placeholder="说偏/漏了什么"></div>
  </div>
</section>''')
    css = open(os.path.join(HERE, 'review_page.css'), encoding='utf-8').read() + '''
.card header{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.grp{background:#e8f3ff;color:#165dff;border-radius:3px;padding:0 6px;font-size:12px}
a.maas{background:#165dff;color:#fff!important;border-radius:3px;padding:1px 8px;font-size:12px;text-decoration:none}
a.maas:hover{opacity:.85}
.card .t{color:#4e5969;flex:1;min-width:180px;font-size:13px}
'''
    js = '''
const KEY='pend39_v1';const store=JSON.parse(localStorage.getItem(KEY)||'{}');
function save(){localStorage.setItem(KEY,JSON.stringify(store));pg()}
function pg(){let n=0;document.querySelectorAll('.card').forEach(c=>{const d=store[c.dataset.id]||{};if(d.has&&d.correct)n++;});
 document.getElementById('pg').textContent=`已填 ${n}/${document.querySelectorAll('.card').length}`}
document.querySelectorAll('.card').forEach(c=>{const id=c.dataset.id;const d=store[id]||(store[id]={has:'',type:'',correct:'',note:''});
 c.querySelectorAll('.opt').forEach(b=>{if(d.has===b.dataset.v)b.classList.add('on');
  b.onclick=()=>{d.has=b.dataset.v;c.querySelectorAll('.opt').forEach(x=>x.classList.toggle('on',x===b));save()};});
 c.querySelectorAll('select').forEach(s=>{const f=s.dataset.f;s.value=d[f]||'';s.onchange=()=>{d[f]=s.value;save()};});
 const n=c.querySelector('input[data-f="note"]');n.value=d.note||'';n.oninput=()=>{d.note=n.value;save()};
});
pg();
document.getElementById('exp').onclick=()=>{const b=new Blob([JSON.stringify(store,null,1)],{type:'application/json'});
 const a=document.createElement('a');a.href=URL.createObjectURL(b);a.download='pending39.json';a.click()};
'''
    html = '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>待标 39 条</title><style>%s</style></head><body>' % css
    html += '<div class="top"><h1>待标 39 条（第五批新增 13 + 留出集5 26）</h1><span id="pg"></span><span class="sp"></span><button id="exp">导出 JSON</button></div>'
    html += '<div class="wrap"><p style="color:#4e5969">MaaS 链接在每张卡标题行；没有 MaaS 的显示“原链接”。只看画面，拿不准选“看不清”。</p>'
    html += '\n'.join(cards) + '</div><script>' + js + '</script></body></html>'
    out = os.path.join(ROOT, '待标-39条-20261221.html')
    open(out, 'w', encoding='utf-8').write(html)
    print(out, len(items), 'cases', round(os.path.getsize(out) / 1e6, 1), 'MB')


if __name__ == '__main__':
    main()