# -*- coding: utf-8 -*-
"""5 组冲突的仲裁页：两边帧并排，人工给最终判定。"""
import base64, io, json, os, re, sys
import openpyxl
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
THUMB_W = 300

PAIRS = [
    ("c30-11", "all-034"),
    ("c30-20", "all-048"),
    ("c30-09", "all-019"),
    ("c30-21", "all-050"),
]
SRC = {
    'car30': ('car30_final', r'C:\Users\jinxi\Downloads\car30金标-实时配置12帧-20261220-全填.xlsx'),
    'h30': ('heldout', r'C:\Users\jinxi\Downloads\留出集-30条-金标-20261220-全填.xlsx'),
    'h40a': ('heldout2', r'C:\Users\jinxi\Downloads\留出集2-40条-金标-20261220-全填.xlsx'),
    'h40b': ('heldout3', r'C:\Users\jinxi\Downloads\留出集3-40条-金标-20261221-全填.xlsx'),
    'h32': ('heldout4_merged', r'C:\Users\jinxi\Downloads\留出集4-32条-金标-20261221-全填.xlsx'),
}
WHERE = {'c30-': 'car30', 'all-034': 'h32', 'all-048': 'h32', 'all-019': 'h32', 'all-050': 'h40b', 'all-203': 'h40a', 'all-007': 'h40b'}


def thumb(path):
    im = Image.open(path).convert('RGB')
    if im.width > THUMB_W:
        im = im.resize((THUMB_W, int(im.height * THUMB_W / im.width)), Image.LANCZOS)
    buf = io.BytesIO(); im.save(buf, format='JPEG', quality=72)
    return base64.b64encode(buf.getvalue()).decode()


def frames(run, cid):
    root = os.path.join(HERE, 'results', run, 'frames', cid)
    out = []
    if not os.path.isdir(root):
        return out
    for r, _, fs in os.walk(root):
        out += [os.path.join(r, f) for f in sorted(fs) if f.lower().endswith(('.jpg', '.png'))]
    return sorted(out)


def labels():
    got = {}
    for key, (run, x) in SRC.items():
        ws = openpyxl.load_workbook(x, data_only=True)['金标回填']
        d = list(ws.iter_rows(values_only=True)); head = [str(h) for h in d[0]]; idx = {h: i for i, h in enumerate(head)}
        for r in d[1:]:
            got[str(r[idx['用例']])] = {'has': str(r[idx['人工·是否有违规(有/无/看不清)']]),
                                        'type': str(r[idx['人工·违规类型']]),
                                        'note': str(r[idx['人工·备注']] or ''),
                                        'title': str(r[idx['标题']] or '')}
    return got


def maas_link(cid):
    p = os.path.join(HERE, 'results', 'car30_final', 'car30.json')
    for r in json.load(open(p, encoding='utf-8')):
        if r.get('id') == cid and r.get('maas'):
            return r['maas']
    p = os.path.join(HERE, 'cases-all.json')
    for c in json.load(open(p, encoding='utf-8'))['cases']:
        if c.get('id') == cid and c.get('maas_task'):
            return c['maas_task']
    return ''


def side(cid, lab):
    key = WHERE.get(cid) or 'car30'
    run = SRC.get(key, SRC['car30'])[0]
    imgs = frames(run, cid)
    return {'cid': cid, 'run': run, 'label': lab.get(cid, {}), 'imgs': imgs, 'maas': maas_link(cid)}


def esc(s):
    return (str(s or '').replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;'))


def main():
    lab = labels()
    cards = []
    for i, (a, b) in enumerate(PAIRS, 1):
        sa, sb = side(a, lab), side(b, lab)
        blocks = []
        for tag, s in (('左', sa), ('右', sb)):
            imgs = ''.join('<img src="data:image/jpeg;base64,%s">' % thumb(p) for p in s['imgs'][:10])
            L = s['label']
            blocks.append(f'''<div class="side"><h3>{tag} · {s['cid']} <span class="src">{s['run']} · {len(s['imgs'])} 帧 · <a href="{s['maas']}" target="_blank">MaaS</a></span></h3>
  <div class="imgs">{imgs}</div>
  <p class="lab"><b>{esc(L.get('has'))}</b> {esc(L.get('type'))}<br><span>{esc(L.get('note'))}</span></p></div>''')
        title = sa['label'].get('title') or sb['label'].get('title')
        cards.append(f'''<section class="pair" data-key="{a}|{b}">
  <header><span class="idx">{i}</span><b>{esc(title)}</b></header>
  <div class="cols">{''.join(blocks)}</div>
  <div class="form">
    <div class="row"><label>最终判定</label>
      <button class="opt" data-f="has" data-v="有">有</button>
      <button class="opt" data-f="has" data-v="无">无</button>
      <button class="opt" data-f="has" data-v="看不清">看不清</button></div>
    <div class="row"><label>类型</label><select data-f="type"><option value="">（选）</option>
      <option>压线</option><option>占两个车位</option><option>堵通道</option><option>停人行道或黄线区</option>
      <option>无违规</option><option>看不清</option></select></div>
    <div class="row"><label>依据</label><select data-f="side"><option value="">（选）</option>
      <option>左</option><option>右</option><option>都不</option></select></div>
    <div class="row"><label>备注</label><input data-f="note" placeholder="为什么这么定"></div>
  </div>
</section>''')
    css = open(os.path.join(HERE, 'review_page.css'), encoding='utf-8').read() + '''
.pair{background:#fff;border:1px solid #e5e6eb;border-radius:6px;margin:16px 0;padding:12px 14px}
.pair header{display:flex;gap:10px;align-items:baseline}.pair .idx{background:#1f4e79;color:#fff;border-radius:3px;padding:0 7px;font-size:12px}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin:10px 0}
.side h3{font-size:13px;margin:4px 0}.side .src{color:#86909c;font-weight:400;font-size:12px}
.side .imgs{display:flex;gap:6px;overflow-x:auto;padding-bottom:6px}
.side .imgs img{height:150px;border-radius:3px;flex:0 0 auto}
.side .lab{font-size:12px;color:#4e5969;margin:4px 0 0}
.side .lab span{color:#86909c}
'''
    js = '''
const KEY='arbitration_v1';
const store=JSON.parse(localStorage.getItem(KEY)||'{}');
function save(){localStorage.setItem(KEY,JSON.stringify(store));pg()}
function pg(){let n=0;document.querySelectorAll('.pair').forEach(p=>{const d=store[p.dataset.key]||{};if(d.has)n++;});document.getElementById('pg').textContent=`已仲裁 ${n}/5`}
document.querySelectorAll('.pair').forEach(p=>{
  const k=p.dataset.key;const d=store[k]||(store[k]={has:'',type:'',side:'',note:''});
  p.querySelectorAll('.opt').forEach(b=>{if(d.has===b.dataset.v)b.classList.add('on');
    b.onclick=()=>{d.has=b.dataset.v;p.querySelectorAll('.opt').forEach(x=>x.classList.toggle('on',x===b));save()};});
  p.querySelectorAll('select').forEach(s=>{const f=s.dataset.f;s.value=d[f]||'';s.onchange=()=>{d[f]=s.value;save()};});
  const n=p.querySelector('input[data-f="note"]');n.value=d.note||'';n.oninput=()=>{d.note=n.value;save()};
});
pg();
document.getElementById('exp').onclick=()=>{const b=new Blob([JSON.stringify(store,null,1)],{type:'application/json'});const a=document.createElement('a');a.href=URL.createObjectURL(b);a.download='arbitration.json';a.click()};
'''
    html = '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>冲突仲裁（5 组）</title><style>%s</style></head><body>' % css
    html += '<div class="top"><h1>冲突仲裁 · 4 组同视频</h1><span id="pg"></span><span class="sp"></span><button id="exp">导出 JSON</button></div>'
    html += '<div class="wrap"><p style="color:#4e5969">左右是同一视频的两次抽帧。以证据更完整的一侧为准；两边都不足就选“看不清”。</p>' + '\n'.join(cards) + '</div><script>' + js + '</script></body></html>'
    out = os.path.join(ROOT, '冲突仲裁-4组-20261221.html')
    open(out, 'w', encoding='utf-8').write(html)
    print(out, 'size', round(os.path.getsize(out) / 1e6, 1), 'MB')


if __name__ == '__main__':
    main()