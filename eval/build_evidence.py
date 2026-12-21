# -*- coding: utf-8 -*-
"""证据召回标注页：车标 / 违规行为 / 可引用性，三列。图片走相对路径，不内嵌。"""
import json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

def parse(s):
    try: return json.loads(s)
    except Exception:
        m = re.search(r'\{.*\}', s or '', re.S)
        try: return json.loads(m.group(0)) if m else {}
        except Exception: return {}

def frames_rel(run, cid):
    """run 可以是单个批名，也可以是批名列表（多批合并成一页时按顺序找第一份有帧的）。"""
    for one in ([run] if isinstance(run, str) else run):
        if not one: continue
        root = os.path.join(HERE, 'results', one, 'frames', cid)
        out = []
        if not os.path.isdir(root): continue
        for r, _, fs in os.walk(root):
            for f in sorted(fs):
                if f.lower().endswith(('.jpg','.png')):
                    p = os.path.join(r, f)
                    out.append(os.path.relpath(p, ROOT).replace('\\','/'))
        if out: return sorted(out)
    return []

def esc(s):
    return str(s or '').replace('&','&amp;').replace('<','&lt;').replace('>','&gt;').replace('"','&quot;')


def evidence_rank(r):
    """同一用例在多个批里跑过时，留证据更全的那条（标注时看得更清楚）。"""
    a = parse(r.get('answer') or '')
    n = 0
    n += 1 if str((a.get('subject') or {}).get('brand') or '').lower() not in ('', 'unknown') else 0
    n += 1 if (a.get('facts') or []) else 0
    n += 1 if ((a.get('geometry') or {}).get('wheel_line') or []) else 0
    return n


def load_ok(runs):
    out = []
    for run in runs:
        p = os.path.join(HERE, 'results', run, 'results.jsonl')
        if not os.path.exists(p): continue
        for line in open(p, encoding='utf-8'):
            if not line.strip(): continue
            r = json.loads(line)
            if r.get('status') != 'ok': continue
            r['_run'] = run
            out.append(r)
    return out


def dedupe(rows):
    """按用例 id 去重（跨批重复跑的同一案只留一张卡）。"""
    best, order = {}, []
    for r in rows:
        k = r['id']
        if k not in best:
            best[k] = r; order.append(k)
        elif evidence_rank(r) > evidence_rank(best[k]):
            best[k] = r
    return [best[k] for k in order]
def _norm_title(s):
    return "".join(str(s or "").split()).lower()


def load_gold():
    """金标（按标题）：卡片上直接显示「金标怎么标」，冲突时当场裁决。"""
    import glob
    files = sorted(glob.glob(os.path.join(os.path.expanduser("~/Downloads"), "*金标*全填*.xlsx")))
    try:
        files += [os.path.join(ROOT, f) for f in os.listdir(ROOT)
                  if f.endswith(".xlsx") and "金标" in f]
    except Exception:
        pass
    gold = {}
    try:
        import openpyxl
    except Exception:
        return gold
    for path in dict.fromkeys(files):
        try:
            wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
            ws = wb.worksheets[0]
            rows_g = list(ws.iter_rows(values_only=True))
            wb.close()
        except Exception:
            continue
        if not rows_g:
            continue
        head = [str(x or "").strip() for x in rows_g[0]]
        col = {}
        for i, h in enumerate(head):
            if "是否有违规" in h:
                col["has"] = i
            elif "违规类型" in h and "人工" in h:
                col["type"] = i
            elif h == "标题":
                col["title"] = i
        if "has" not in col or "title" not in col:
            continue
        for row in rows_g[1:]:
            try:
                t = _norm_title(row[col["title"]])
                if not t:
                    continue
                has = str(row[col["has"]] or "").strip()
                typ = str(row[col["type"]] or "").strip() if "type" in col else ""
                gold.setdefault(t, {"has": has, "type": typ})
            except Exception:
                continue
    return gold


def main():
    argv = sys.argv[1:]
    opts = {"exclude": [], "batch_no": 0, "batch_size": 0, "dedupe": False, "uncskip": "on"}
    args = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--dedupe":
            opts["dedupe"] = True
            i += 1
        elif a == "--exclude" and i + 1 < len(argv):
            opts["exclude"].append(argv[i + 1])
            i += 2
        elif a == "--batch-no" and i + 1 < len(argv):
            opts["batch_no"] = int(argv[i + 1])
            i += 2
        elif a == "--batch-size" and i + 1 < len(argv):
            opts["batch_size"] = int(argv[i + 1])
            i += 2
        elif a == "--uncskip-default" and i + 1 < len(argv):
            opts["uncskip"] = argv[i + 1]
            i += 2
        else:
            args.append(a)
            i += 1
    if len(args) < 2:
        print('用法: build_evidence.py <run1[,run2,...]> <out.html> [标题] [--dedupe] '
              '[--exclude 已标.json ...] [--batch-no N --batch-size M]')
        return 2
    runs = [x for x in args[0].split(',') if x]
    out_name = args[1]
    title = args[2] if len(args) > 2 else '证据召回标注'
    maas = {}
    srcs = {}
    for fn in ('heldout-cases.json','import-done.json','import-all.json','b5-all-cases.json','b5x-cases.json','batch3-new.json','cases-all.json'):
        p = os.path.join(HERE, fn)
        if not os.path.exists(p): continue
        for c in json.load(open(p, encoding='utf-8')).get('cases', []):
            if c.get('maas_task'): maas.setdefault(c['id'], c['maas_task'])
    for fn in ('b5-all-cases.json','b5x-cases.json','p0-cases.json'):
        p = os.path.join(HERE, fn)
        if not os.path.exists(p): continue
        for c in json.load(open(p, encoding='utf-8')).get('cases', []):
            if c.get('url'): srcs.setdefault(c['id'], c['url'])
    rows = load_ok(runs)
    # 平台已下架/取不到内容的用例不再进标注页
    _dp = os.path.join(ROOT, "下架清单-20261221.json")
    if os.path.exists(_dp):
        try:
            _down = set((json.load(open(_dp, encoding="utf-8")) or {}).get("ids") or [])
        except Exception:
            _down = set()
        if _down:
            rows = [r for r in rows if str(r.get("id")) not in _down]
    if opts["dedupe"]:
        rows = dedupe(rows)

    gold = load_gold()
    title_of = {str(r.get("id")): r.get("title") for r in rows}

    # 排除已经标过的（任何一列非空即视为已标）；但「看不清」和「与金标冲突」的重新放回本批待裁决
    labeled = {}
    for path in opts["exclude"]:
        try:
            d = json.load(open(path, encoding="utf-8"))
        except Exception:
            continue
        for cid, v in d.items():
            if any(str(v.get(k) or "").strip() for k in
                   ("brand_truth", "brand_ok", "act", "cite", "note", "act_type", "evidence")):
                labeled[str(cid)] = v

    def _needs_decision(cid, v):
        # 已经裁决过的不再回批
        if str(v.get("decision") or "").strip() in ("label", "gold", "unclear"):
            return False
        act = str(v.get("act") or "").strip()
        if act == "看不清":
            return True
        gh = str((gold.get(_norm_title(title_of.get(cid))) or {}).get("has") or "").strip()
        if act == "有" and gh == "无":
            return True
        if act == "无" and gh == "有":
            return True
        return False

    need = [r for r in rows if str(r.get("id")) in labeled and _needs_decision(str(r.get("id")), labeled[str(r.get("id"))])]
    fresh = [r for r in rows if str(r.get("id")) not in labeled]
    remain = len(fresh)
    if opts["batch_no"] and opts["batch_size"]:
        start = (opts["batch_no"] - 1) * opts["batch_size"]
        rows = need + fresh[start:start + opts["batch_size"]]
        title = "%s（第 %d 批 · 新标 %d 条 + 待裁决 %d 条 · 未标共 %d 条）" % (
            title, opts["batch_no"], min(opts["batch_size"], len(fresh) - start), len(need), remain)
    else:
        rows = need + fresh
    print("已标 %d 条，未标 %d 条，本批新标 %d 条 + 待裁决 %d 条" % (len(labeled), remain, len(rows) - len(need), len(need)))
    cards = []
    n_maas = n_src = 0
    for i, r in enumerate(rows, 1):
        a = parse(r.get('answer') or '')
        brand = (a.get('subject') or {}).get('brand') or 'unknown'
        facts = a.get('facts') or []
        wl = (a.get('geometry') or {}).get('wheel_line') or []
        qs = '；'.join(str(f.get('quote'))[:30] for f in facts[:3] if isinstance(f, dict)) or '（无）'
        wls = '；'.join('%s/%s/%s/帧%s' % (w.get('wheel'), w.get('line'), w.get('side'), w.get('frame')) for w in wl[:4]) or '（无）'
        imgs = ''.join('<img class="f" data-i="%d" loading="lazy" src="%s">' % (j, p)
                       for j, p in enumerate(frames_rel([r.get('_run')] + runs, r['id'])[:12]))
        if maas.get(r['id']):
            link = '<a class="maas" href="%s" target="_blank" title="MaaS 任务详情">MaaS</a>' % esc(maas[r['id']])
            n_maas += 1
        elif srcs.get(r['id']):
            link = ('<a class="src" href="%s" target="_blank" title="原视频链接（这批没导进 MaaS）">原链接</a>'
                    '<span class="nom" title="没有 MaaS 任务，只能看原链接">无MaaS</span>') % esc(srcs[r['id']])
            n_src += 1
        else:
            link = ''
        need_tag = '<span class="nom">待裁决</span>' if str(r.get("id")) in labeled else ""
        g = gold.get(_norm_title(r.get("title"))) or {}
        gtxt = (g.get("has") or "未标") + (("·" + g["type"]) if g.get("type") else "")
        cards.append(f'''<section class="card" data-id="{r['id']}">
  <header><span class="idx">{i}</span><b>{r['id']}</b>{link}{need_tag}<span class="t">{esc(r.get('title'))}</span></header>
  <div class="sys"><span class="tag">系统违规：{esc('/'.join(r.get('violation_types') or []) or '无')}</span>
    <span class="tag gl">金标：{esc(gtxt)}</span>
    <span>品牌：{esc(brand)}</span><span>facts：{esc(qs)}</span><span>wheel_line：{esc(wls)}</span></div>
  <div class="imgs">{imgs}</div>
  <div class="form">
    <div class="row"><label>车标</label>
      <button class="opt" data-f="brand_truth" data-v="理想">理想</button>
      <button class="opt" data-f="brand_truth" data-v="他牌">他牌</button>
      <button class="opt" data-f="brand_truth" data-v="看不清">看不清</button>
      <button class="opt" data-f="brand_truth" data-v="遮挡或糊">遮挡/太糊</button>
      <span class="sep">模型认对？</span>
      <button class="opt" data-f="brand_ok" data-v="对">对</button>
      <button class="opt" data-f="brand_ok" data-v="错">错</button></div>
    <div class="row"><label>行为</label>
      <button class="opt" data-f="act" data-v="有">有</button>
      <button class="opt" data-f="act" data-v="无">无</button>
      <button class="opt" data-f="act" data-v="看不清">看不清</button>
      <select data-f="act_type"><option value="">类型</option><option>压线</option><option>占两个车位</option><option>堵通道</option><option>停人行道或黄线区</option><option>逆行</option><option>闯红灯</option><option>停禁停区</option><option>变道加塞</option><option>事故/碰撞</option></select></div>
    <div class="row"><label>可引用性</label>
      <button class="opt" data-f="cite" data-v="对">对</button>
      <button class="opt" data-f="cite" data-v="部分">部分</button>
      <button class="opt" data-f="cite" data-v="错">错</button>
      <input data-f="note" placeholder="备注"></div>
    <div class="row"><label>处置判断</label>
      <button class="opt" data-f="dispose" data-v="该处置">该处置</button>
      <button class="opt" data-f="dispose" data-v="不该处置">不该处置</button>
      <button class="opt" data-f="dispose" data-v="不确定">不确定</button>
      <span class="sep">研判层：只影响要不要处置，不计入「违规事实召回」</span></div>
    <div class="row"><label>与金标</label>
      <button class="opt" data-f="decision" data-v="gold">按金标</button>
      <button class="opt" data-f="decision" data-v="label">按我标的</button>
      <button class="opt" data-f="decision" data-v="unclear">记为不可判</button>
      <span class="sep">不一致时才要选；一致可以不管</span></div>
  </div>
</section>''')
    css = '''
*{box-sizing:border-box}body{margin:0;background:#f5f6f8;font:13px/1.6 -apple-system,"Microsoft YaHei",sans-serif;color:#1d2129}
.top{position:sticky;top:0;background:#fff;border-bottom:1px solid #e5e6eb;padding:10px 18px;display:flex;gap:14px;align-items:center;z-index:9}
.top h1{font-size:16px;margin:0}.sp{flex:1}.top button{padding:6px 14px;border:0;background:#165dff;color:#fff;border-radius:4px;cursor:pointer}
.ck{color:#4e5969;font-size:12px;display:flex;align-items:center;gap:4px}
.lnk{color:#86909c;font-size:12px}
.wrap{max-width:1150px;margin:0 auto;padding:14px}
.card{background:#fff;border:1px solid #e5e6eb;border-radius:6px;margin:12px 0;padding:10px 12px}
.card header{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.idx{background:#1f4e79;color:#fff;border-radius:3px;padding:0 6px;font-size:12px}
a.maas{background:#165dff;color:#fff;border-radius:3px;padding:0 6px;font-size:12px;text-decoration:none}
a.src{background:#00b42a;color:#fff;border-radius:3px;padding:0 6px;font-size:12px;text-decoration:none}
.nom{background:#fff1f0;border:1px solid #ffccc7;color:#cb2634;border-radius:3px;padding:0 5px;font-size:12px;margin-left:4px}
.t{color:#4e5969;flex:1;min-width:200px}
.sys{display:flex;gap:12px;flex-wrap:wrap;color:#4e5969;font-size:12px;margin:6px 0}
.tag{background:#fff7e8;border:1px solid #ffd591;color:#d25f00;border-radius:3px;padding:0 5px}
.imgs{display:flex;gap:6px;overflow-x:auto;padding:4px 0}
.f{height:120px;border:2px solid transparent;border-radius:3px;cursor:pointer}
.f.sel{border-color:#165dff}
.form{display:grid;gap:6px;margin-top:4px}
.row{display:flex;gap:6px;align-items:center;flex-wrap:wrap}
.row label{width:66px;color:#4e5969}
.opt{padding:2px 10px;border:1px solid #c9cdd4;background:#fff;border-radius:3px;cursor:pointer;font-size:12px}
.opt.on{background:#165dff;color:#fff;border-color:#165dff}
.sep{color:#86909c;font-size:12px;margin-left:6px}
select,input{padding:3px 6px;border:1px solid #c9cdd4;border-radius:3px;font-size:12px}
'''
    js = '''
const KEY='cite_'+document.title;const store=JSON.parse(localStorage.getItem(KEY)||'{}');
function save(){localStorage.setItem(KEY,JSON.stringify(store));pg()}
function pg(){let n=0;document.querySelectorAll('.card').forEach(c=>{const d=store[c.dataset.id]||{};if(d.brand_ok&&d.act&&d.cite)n++;});
const only=document.getElementById('unfilled').checked;
document.querySelectorAll('.card').forEach(c=>{const d=store[c.dataset.id]||{};const done=!!(d.brand_ok&&d.act&&d.cite);c.style.display=(only&&done)?'none':'';});
document.getElementById('pg').textContent=`已填 ${n}/${document.querySelectorAll('.card').length}`}
document.querySelectorAll('.card').forEach(c=>{const id=c.dataset.id;const d=store[id]||(store[id]={brand_truth:'',brand_ok:'',act:'',act_type:'',cite:'',note:'',evidence:[]});
c.querySelectorAll('.opt').forEach(b=>{const f=b.dataset.f;if(d[f]===b.dataset.v)b.classList.add('on');
 b.onclick=()=>{d[f]=b.dataset.v;c.querySelectorAll('.opt[data-f="'+f+'"]').forEach(x=>x.classList.toggle('on',x===b));save()};});
c.querySelectorAll('select').forEach(s=>{const f=s.dataset.f;s.value=d[f]||'';s.onchange=()=>{d[f]=s.value;save()};});
const n=c.querySelector('input[data-f="note"]');n.value=d.note||'';n.oninput=()=>{d.note=n.value;};
c.querySelectorAll('.f').forEach(im=>{const i=+im.dataset.i;if((d.evidence||[]).includes(i))im.classList.add('sel');
 im.onclick=()=>{im.classList.toggle('sel');d.evidence=[...c.querySelectorAll('.f.sel')].map(x=>+x.dataset.i);save()};});
});pg();
document.getElementById('exp').onclick=()=>{const b=new Blob([JSON.stringify(store,null,1)],{type:'application/json'});
const a=document.createElement('a');a.href=URL.createObjectURL(b);a.download='cite-'+document.title+'.json';a.click()};
document.getElementById('unfilled').onchange=pg;
const UNC=document.getElementById('uncskip');
if(store.__config&&store.__config.uncskip===false)UNC.checked=false;
UNC.onchange=()=>{store.__config={uncskip:UNC.checked};save();};
'''
    html = '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>%s</title><style>%s</style></head><body>' % (title, css)
    html += '<div class="top"><h1>%s</h1><span id="pg"></span><span class="sp"></span><button id="exp">导出 JSON</button></div>' % title
    unc_attr = " checked" if opts["uncskip"] != "off" else ""
    top_extra = ('<span class="lnk">链接：MaaS %d / 原链接 %d</span>'
                 '<label class="ck"><input type="checkbox" id="unfilled"> 只看未填</label>'
                 '<label class="ck"><input type="checkbox" id="uncskip"%s> 看不清=不计入统计</label>'
                 '<span class="sp"></span>') % (n_maas, n_src, unc_attr)
    html = html.replace('<span class="sp"></span>', top_extra)
    html += '<div class="wrap"><p style="color:#4e5969">三列：车标（画面里是什么/模型对错）、行为（有没有/什么类型/点选证据帧）、可引用性（模型给的证据能不能支撑结论）。<br><b>行为列只判"画面里有没有这个违规事实"，不要掺"该不该处置/内容正负面"——那是下面「处置判断」列的事。</b><br>车标列：先选画面真实情况（理想/他牌/看不清/遮挡），再判模型对错；<b>遮挡或太糊</b>时模型写 unknown 记“对”（合理弃权），写具体品牌记“错”。</p>' + '\n'.join(cards) + '</div><script>' + js + '</script></body></html>'
    out = os.path.join(ROOT, out_name)
    open(out,'w',encoding='utf-8').write(html)
    print(out, len(rows), 'cases', round(os.path.getsize(out)/1024), 'KB')

if __name__ == '__main__': main()
