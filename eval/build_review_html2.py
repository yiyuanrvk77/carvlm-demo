# -*- coding: utf-8 -*-
"""通用金标页生成器：读 results.jsonl + frames，生成单文件 HTML。"""
import base64, io, json, os, re, sys
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import violations as V, review as RV

THUMB_W = 360
VIO = ["压线", "占两个车位", "堵通道", "停人行道或黄线区", "逆行", "闯红灯", "停禁停区", "其他"]


def parse(s):
    try:
        return json.loads(s)
    except Exception:
        m = re.search(r'\{.*\}', s or '', re.S)
        try:
            return json.loads(m.group(0)) if m else {}
        except Exception:
            return {}


def thumb(path):
    im = Image.open(path).convert('RGB')
    if im.width > THUMB_W:
        im = im.resize((THUMB_W, int(im.height * THUMB_W / im.width)), Image.LANCZOS)
    buf = io.BytesIO(); im.save(buf, format='JPEG', quality=72)
    return base64.b64encode(buf.getvalue()).decode()


def frames_of(d, cid):
    root = os.path.join(d, 'frames', cid)
    out = []
    if not os.path.isdir(root):
        return out
    for sub in sorted(os.listdir(root)):
        p = os.path.join(root, sub)
        if os.path.isdir(p):
            for f in sorted(os.listdir(p)):
                if f.lower().endswith(('.jpg', '.jpeg', '.png')):
                    out.append(os.path.join(p, f))
        elif p.lower().endswith(('.jpg', '.jpeg', '.png')):
            out.append(p)
    return out


def esc(s):
    return (str(s or '').replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;'))


def main():
    run = sys.argv[1]
    out_name = sys.argv[2]
    title = sys.argv[3] if len(sys.argv) > 3 else '留出集金标'
    slice_from = int(sys.argv[4]) if len(sys.argv) > 4 else 0
    slice_to = int(sys.argv[5]) if len(sys.argv) > 5 else 10**9
    d = os.path.join(HERE, 'results', run)
    recs = [json.loads(l) for l in open(os.path.join(d, 'results.jsonl'), encoding='utf-8') if l.strip()]
    maas = {}
    for cf in ('heldout-cases.json', 'import-done.json', 'import-all.json', 'cases-all.json'):
        p = os.path.join(HERE, cf)
        if os.path.exists(p):
            for c in json.load(open(p, encoding='utf-8')).get('cases', []):
                if c.get('maas_task'):
                    maas.setdefault(c['id'], c['maas_task'])
    cards = []
    idx = 0
    seen_ok = 0
    for r in recs:
        if r.get('status') != 'ok':
            continue
        if not (slice_from <= seen_ok < slice_to):
            seen_ok += 1
            continue
        seen_ok += 1
        idx += 1
        a = parse(r.get('answer') or '')
        ts = r.get('violation_types') or [v['type'] for v in V.extract(a)]
        rv = RV.assess(a)
        wl = (a.get('geometry') or {}).get('wheel_line') or []
        wl_txt = '; '.join('%s/%s/%s/帧%s' % (w.get('wheel'), w.get('line'), w.get('side'), w.get('frame')) for w in wl[:6]) or '-'
        facts = a.get('facts') or []
        f_txt = '<br>'.join('· ' + esc((f.get('quote') or '')) for f in facts[:4] if isinstance(f, dict)) or '（无）'
        imgs = []
        for j, p in enumerate(frames_of(d, r['id'])):
            imgs.append('<div class="im" data-i="%d"><img src="data:image/jpeg;base64,%s"><span>%d</span></div>' % (j, thumb(p), j))
        opts = ''.join('<option>%s</option>' % v for v in VIO)
        cards.append('''<section class="card" data-id="{cid}">
  <header><span class="idx">{i}</span><b>{cid}</b><span class="t">{title}</span>
    <a href="{maas}" target="_blank">Maas</a></header>
  <div class="sys"><span class="tag">系统判：{vio}</span><span>wheel_line：{wl}</span>
    <span>复核：{rv}</span></div>
  <div class="facts">{facts}</div>
  <div class="imgs">{imgs}</div>
  <div class="form">
    <div class="row"><label>有违规？</label>
      <button class="opt" data-f="has" data-v="有">有</button>
      <button class="opt" data-f="has" data-v="无">无</button>
      <button class="opt" data-f="has" data-v="看不清">看不清</button></div>
    <div class="row"><label>违规类型</label><select data-f="type"><option value="">（选）</option>{opts}</select></div>
    <div class="row"><label>系统是否正确</label><select data-f="correct"><option value="">（选）</option><option>对</option><option>错</option><option>部分</option></select></div>
    <div class="row"><label>备注</label><input data-f="note" placeholder="说偏/漏了什么"></div>
    <div class="hint">点图片可选为“证据帧”（可多选）</div>
  </div>
</section>'''.format(cid=r['id'], i=idx, title=esc(r.get('title')), maas=esc(maas.get(r['id'], '')),
                     vio=esc('/'.join(ts) or '无'), wl=esc(wl_txt),
                     rv=esc('/'.join(rv.get('reasons') or []) or '-'), facts=f_txt, imgs=''.join(imgs), opts=opts))
    css = open(os.path.join(HERE, 'review_page.css'), encoding='utf-8').read() if os.path.exists(os.path.join(HERE, 'review_page.css')) else ''
    js = open(os.path.join(HERE, 'review_page.js'), encoding='utf-8').read() if os.path.exists(os.path.join(HERE, 'review_page.js')) else ''
    html = '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>%s</title><style>%s</style></head><body>' % (title, css)
    html += '<div class="top"><h1>%s</h1><span id="pg"></span><span class="sp"></span><button id="exp">导出 JSON</button><button id="clr" class="ghost">清空</button></div>' % title
    html += '<div class="wrap"><p style="color:#4e5969">只看画面：画面里没有的，不能因为标题写了就标“有”；拿不准选“看不清”。点图片可选证据帧。证据源：MaaS 已抽帧（2–17 帧）。</p>'
    html += '\n'.join(cards) + '</div><script>' + js + '</script></body></html>'
    out = os.path.join(ROOT, out_name)
    open(out, 'w', encoding='utf-8').write(html)
    print(out, 'cases=', idx, 'size=', round(os.path.getsize(out) / 1e6, 1), 'MB')


if __name__ == '__main__':
    main()