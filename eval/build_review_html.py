# -*- coding: utf-8 -*-
"""把 20 条实时跑批结果做成可点击的金标页（单文件 HTML，图片内嵌）。"""
from __future__ import annotations

import base64
import io
import json
import os
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
THUMB_W = 360

VIO = ["压线", "占两个车位", "堵通道", "停人行道或黄线区", "逆行", "闯红灯", "停禁停区", "其他"]


def thumb(path):
    im = Image.open(path).convert("RGB")
    if im.width > THUMB_W:
        im = im.resize((THUMB_W, int(im.height * THUMB_W / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=72)
    return base64.b64encode(buf.getvalue()).decode()


def frames_of(cid):
    d = os.path.join(HERE, "results", "car30_final", "frames", cid)
    out = []
    if not os.path.isdir(d):
        return out
    for sub in sorted(os.listdir(d)):
        p = os.path.join(d, sub)
        if not os.path.isdir(p):
            continue
        for f in sorted(os.listdir(p)):
            if f.lower().endswith((".jpg", ".jpeg", ".png")):
                out.append(os.path.join(p, f))
    return out


def esc(s):
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def card(i, r):
    cid = r["id"]
    wl = r.get("wheel_line") or []
    wl_txt = "; ".join("%s/%s/%s/帧%s" % (w.get("wheel"), w.get("line"), w.get("side"), w.get("frame")) for w in wl[:6]) or "-"
    facts = r.get("facts") or []
    f_txt = "<br>".join("· " + esc((f.get("quote") or "")) for f in facts[:4] if isinstance(f, dict)) or "（无）"
    vio = "/".join(r.get("violations") or []) or "无"
    reasons = "/".join((r.get("review") or {}).get("reasons") or []) or "-"
    imgs = []
    for j, p in enumerate(frames_of(cid)):
        imgs.append('<div class="im" data-i="%d"><img src="data:image/jpeg;base64,%s"><span>%d</span></div>'
                    % (j, thumb(p), j))
    opts = "".join("<option>%s</option>" % v for v in VIO)
    return f'''<section class="card" id="c-{cid}" data-id="{cid}">
  <header><span class="idx">{i}</span><b>{cid}</b><span class="t">{esc(r.get('title'))}</span>
    <a href="{esc(r.get('maas'))}" target="_blank">Maas</a></header>
  <div class="sys"><span class="tag">系统判：{esc(vio)}</span>
    <span>wheel_line：{esc(wl_txt)}</span>
    <span>复核：{esc(reasons)}</span></div>
  <div class="facts">{f_txt}</div>
  <div class="imgs">{''.join(imgs)}</div>
  <div class="form">
    <div class="row"><label>有违规？</label>
      <button class="opt" data-f="has" data-v="有">有</button>
      <button class="opt" data-f="has" data-v="无">无</button>
      <button class="opt" data-f="has" data-v="看不清">看不清</button></div>
    <div class="row"><label>违规类型</label><select data-f="type"><option value="">（选）</option>{opts}</select></div>
    <div class="row"><label>系统是否正确</label><select data-f="correct">
      <option value="">（选）</option><option>对</option><option>错</option><option>部分</option></select></div>
    <div class="row"><label>备注</label><input data-f="note" placeholder="说偏/漏了什么"></div>
    <div class="hint">点图片可选为“证据帧”（可多选）</div>
  </div>
</section>'''


CSS = '''
*{box-sizing:border-box}body{margin:0;background:#f5f6f8;font:14px/1.6 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif;color:#1d2129}
.top{position:sticky;top:0;z-index:9;background:#fff;border-bottom:1px solid #e5e6eb;padding:10px 18px;display:flex;gap:14px;align-items:center}
.top h1{font-size:16px;margin:0}.top .sp{flex:1}.top button{padding:6px 14px;border:1px solid #165dff;background:#165dff;color:#fff;border-radius:4px;cursor:pointer}
.top .ghost{background:#fff;color:#165dff}
.wrap{max-width:1080px;margin:0 auto;padding:16px}
.card{background:#fff;border:1px solid #e5e6eb;border-radius:6px;margin:14px 0;padding:12px 14px}
.card header{display:flex;gap:10px;align-items:baseline;flex-wrap:wrap}
.idx{background:#1f4e79;color:#fff;border-radius:3px;padding:0 7px;font-size:12px}
.card .t{color:#4e5969;flex:1;min-width:200px}
.card a{color:#165dff;text-decoration:none}
.sys{display:flex;gap:14px;flex-wrap:wrap;margin:8px 0;color:#4e5969;font-size:13px}
.tag{background:#fff7e8;color:#d25f00;border:1px solid #ffd591;border-radius:3px;padding:0 6px}
.facts{font-size:12px;color:#86909c;background:#fafafa;border-left:3px solid #e5e6eb;padding:6px 10px;margin-bottom:8px}
.imgs{display:flex;gap:8px;overflow-x:auto;padding-bottom:6px}
.im{position:relative;flex:0 0 auto;cursor:pointer;border:2px solid transparent;border-radius:4px}
.im img{display:block;height:210px;border-radius:3px}
.im span{position:absolute;left:4px;bottom:4px;background:rgba(0,0,0,.55);color:#fff;font-size:11px;padding:0 5px;border-radius:2px}
.im.sel{border-color:#165dff}.im.sel span{background:#165dff}
.form{display:grid;grid-template-columns:1fr 1fr;gap:8px 18px;margin-top:8px}
.row{display:flex;gap:8px;align-items:center}.row label{width:82px;color:#4e5969;flex:0 0 auto}
.row select,.row input{flex:1;padding:4px 6px;border:1px solid #c9cdd4;border-radius:3px;font-size:13px}
.opt{padding:3px 12px;border:1px solid #c9cdd4;background:#fff;border-radius:3px;cursor:pointer}
.opt.on{background:#165dff;color:#fff;border-color:#165dff}
.hint{grid-column:1/-1;color:#86909c;font-size:12px}
.done{box-shadow:inset 4px 0 0 #00b42a}
'''

JS = '''
const KEY='car30gold_v1';
const store=JSON.parse(localStorage.getItem(KEY)||'{}');
function save(){localStorage.setItem(KEY,JSON.stringify(store));updateProgress()}
function st(id){return store[id]||(store[id]={has:'',type:'',correct:'',note:'',ev:[]})}
function updateProgress(){
  let n=0;document.querySelectorAll('.card').forEach(c=>{
    const d=st(c.dataset.id);const ok=d.has&&d.correct;c.classList.toggle('done',!!ok);if(ok)n++;
  });
  document.getElementById('pg').textContent=`已填 ${n}/${document.querySelectorAll('.card').length}`;
}
document.querySelectorAll('.card').forEach(card=>{
  const id=card.dataset.id,d=st(id);
  card.querySelectorAll('.opt').forEach(b=>{
    if(d.has===b.dataset.v)b.classList.add('on');
    b.onclick=()=>{d.has=b.dataset.v;card.querySelectorAll('.opt').forEach(x=>x.classList.toggle('on',x===b));save()};
  });
  card.querySelectorAll('select').forEach(s=>{
    const f=s.dataset.f;s.value=d[f]||'';
    s.onchange=()=>{d[f]=s.value;save()};
  });
  const note=card.querySelector('input[data-f="note"]');
  note.value=d.note||'';note.oninput=()=>{d.note=note.value;save()};
  card.querySelectorAll('.im').forEach(im=>{
    const i=+im.dataset.i;if((d.ev||[]).includes(i))im.classList.add('sel');
    im.onclick=()=>{im.classList.toggle('sel');
      d.ev=[...card.querySelectorAll('.im.sel')].map(x=>+x.dataset.i);save()};
  });
});
updateProgress();
document.getElementById('exp').onclick=()=>{
  const blob=new Blob([JSON.stringify(store,null,1)],{type:'application/json'});
  const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='car30-gold.json';a.click();
};
document.getElementById('clr').onclick=()=>{if(confirm('清空全部标注？')){localStorage.removeItem(KEY);location.reload()}};
'''


def main():
    src = os.path.join(HERE, "results", sys.argv[1] if len(sys.argv) > 1 else "car30_final", "car30.json")
    rows = [r for r in json.load(open(src, encoding="utf-8")) if r.get("status") == "ok"]
    cards = "\n".join(card(i + 1, r) for i, r in enumerate(rows))
    html = f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>car30 金标（实时配置 12 帧）</title><style>{CSS}</style></head><body>
<div class="top"><h1>car30 金标 · 实时配置 12 帧</h1><span id="pg"></span><span class="sp"></span>
<button id="exp">导出 JSON</button><button id="clr" class="ghost">清空</button></div>
<div class="wrap"><p style="color:#4e5969">判定只看画面：画面里没有的，不能因为标题写了就标“有”；拿不准就选“看不清”。点图片可选证据帧。</p>
{cards}</div><script>{JS}</script></body></html>'''
    out = os.path.join(ROOT, "car30金标-20261220.html")
    open(out, "w", encoding="utf-8").write(html)
    print(out, "cases=", len(rows), "size=", round(os.path.getsize(out) / 1e6, 1), "MB")


if __name__ == "__main__":
    main()