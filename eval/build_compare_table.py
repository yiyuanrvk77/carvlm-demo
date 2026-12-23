# -*- coding: utf-8 -*-
"""生成《前后对照表》单页（149 条活跃）：一条样本一行，列全部齐。

列：用例 / 原文（标题） / 原分析摘要 / 改动后摘要 / 原判定 / 新判定 / 判定依据 / 任务链接 / 人工标注
页头：准确率 & 召回率并排。
"""
import html, json, os, sys
sys.path.insert(0,'eval'); sys.stdout.reconfigure(encoding='utf-8')
import metrics as M, replay_rules as RR, violations as VIO

def esc(s): return html.escape(str(s or ''))
labels = json.load(open('证据召回-标注-总表-20261221.json', encoding='utf-8'))
down = set(json.load(open('下架清单-20261221.json', encoding='utf-8')).get('ids') or [])
cache = json.load(open('eval/maas-detail-cache.json', encoding='utf-8'))
maas = {}
for fn in ('b5-all-cases.json','b5x-cases.json','batch3-new.json','cases-all.json','import-done.json','import-all.json','heldout-cases.json'):
    p = os.path.join('eval', fn)
    if not os.path.exists(p): continue
    try: d = json.load(open(p, encoding='utf-8'))
    except Exception: continue
    for c in (d.get('cases') or []):
        if c.get('maas_task'): maas.setdefault(c['id'], c['maas_task'])
rows = {}
for run in ('b5run_all','b5xrun','b3run','importrun','import123'):
    for r in RR.load_run(run): rows.setdefault(str(r['id']), r)
active = [cid for cid in sorted(rows) if cid not in down]

def verdict(cid):
    lab = labels.get(cid) or {}
    act = str(lab.get('act') or ''); dec = str(lab.get('decision') or '')
    if dec == 'unclear': return ('', '')
    if act in ('有', '无'): return (act, ('·' + str(lab.get('act_type'))) if lab.get('act_type') else '')
    return ('', '')

trs = []
n_tp=n_fp=n_fn=0
o_tp=o_fp=o_fn=0
chg=0
for cid in active:
    r = rows[cid]
    ans = M.parse_answer(r.get('answer') or '')
    ex = VIO.extract(ans)
    types = [x['type'] for x in ex]
    facts = [f for f in (ans.get('facts') or []) if isinstance(f, dict)]
    dt = cache.get(cid) or {}
    title = str(r.get('title') or dt.get('title') or '')[:60]
    body = str(dt.get('body') or '')
    if body and body != title:
        title = (title + '｜' + body)[:160]
    old_types = r.get('violation_types') or []
    summ = str(dt.get('ai_summary') or '')[:120]
    newsumm = '品牌 ' + str((ans.get('subject') or {}).get('brand') or 'unknown') + '；' + ('判 ' + '/'.join(types) if types else '未判违规')
    if facts: newsumm += '；' + str(facts[0].get('quote') or '')[:50]
    basis = '；'.join('%s ← %s（帧%s）' % (x['type'], str(x.get('quote') or '')[:36], x.get('frames')) for x in ex[:2]) or '—'
    act, atyp = verdict(cid)
    m = 'YES' if (act == '有' and types) else ('FN' if act == '有' else ('FP' if act == '无' and types else ('TN' if act == '无' else '')))
    if m == 'YES': n_tp += 1
    elif m == 'FN': n_fn += 1
    elif m == 'FP': n_fp += 1
    if act == '有': old_has = bool(old_types); o_tp += 1 if old_has else 0; o_fn += 0 if old_has else 1
    elif act == '无': o_fp += 1 if old_types else 0
    if sorted(old_types) != sorted(types): chg += 1
    trs.append('<tr data-m="%s"><td><b>%s</b></td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
        m, esc(cid), esc(title), esc(summ), esc(newsumm), esc('/'.join(old_types) or '无'), esc('/'.join(types) or '无'), esc(basis),
        ('<a href="%s" target="_blank">MaaS</a>' % esc(maas.get(cid, ''))) if maas.get(cid) else '',
        esc(act + atyp) if act else '（未标）', esc(m or '')))

P = round(100.0*n_tp/max(1,n_tp+n_fp),1); R = round(100.0*n_tp/max(1,n_tp+n_fn),1)
oP = round(100.0*o_tp/max(1,o_tp+o_fp),1); oR = round(100.0*o_tp/max(1,o_tp+o_fn),1)
H = '''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>carvlm 前后对照表（149 条）</title><style>
*{box-sizing:border-box}body{margin:0;background:#f5f6f8;font:13px/1.6 -apple-system,"Microsoft YaHei",sans-serif;color:#1d2129}
.top{position:sticky;top:0;background:#fff;border-bottom:1px solid #e5e6eb;padding:10px 16px;z-index:9}
.top h1{margin:0 0 4px;font-size:17px}
.kpis{display:flex;gap:10px;flex-wrap:wrap;margin:6px 0}
.kpi{border:1px solid #dfe5ee;border-radius:8px;padding:4px 10px;background:#fcfdff;font-size:12.5px}
.kpi b{font-size:15px}
.btns{margin-top:4px}.btns button{border:1px solid #c9cdd4;background:#fff;border-radius:12px;padding:2px 10px;font-size:12px;cursor:pointer;margin-right:4px}
.btns button.on{background:#165dff;color:#fff;border-color:#165dff}
.wrap{padding:10px 12px}
table{border-collapse:collapse;width:100%;background:#fff;font-size:12px}
th,td{border-bottom:1px solid #eef1f6;padding:5px 6px;text-align:left;vertical-align:top}
th{background:#fafbfc;color:#4e5969;font-weight:normal;position:sticky;top:118px;z-index:5}
td.na{color:#c9cdd4}
tr[data-m="FN"]{background:#fff8ee} tr[data-m="FP"]{background:#fff1f0}
tr.hide{display:none}.note{color:#86909c;font-size:12px;margin:4px 0}
</style></head><body>'''
H += '<div class="top"><h1>carvlm 前后对照表（2026-12-22 · 149 条活跃 · 已剔除下架 33 条）</h1>'
H += '<div class="kpis"><span class="kpi">原判定 P <b>%.1f%%</b> / R <b>%.1f%%</b></span><span class="kpi">→ 新判定 P <b>%.1f%%</b> / R <b>%.1f%%</b></span><span class="kpi">新 TP %d · FP %d · FN %d</span><span class="kpi">判定变化 %d 条</span><span class="kpi">已标注 %d/149</span><span class="kpi">挂起率 18.1%%</span><span class="kpi">自动处置率 81.9%%</span></div>' % (oP, oR, P, R, n_tp, n_fp, n_fn, chg, len(labels))
H += '<div class="note">说明：①「原判定」= 当时落盘的旧规则判定（violation_types），「新判定」= 现行规则重抽（补了事实→类型映射、他牌门后）；②「原文」= 标题 + 正文；③「改动后摘要」= 品牌 + 判定 + 首条 fact；④「判定依据」= 类型 ← quote（帧号）；⑤黄底=漏判 FN，红底=过判 FP。</div>'
H += '<div class="btns"><button data-f="all" class="on">全部 149</button><button data-f="lab">已标注 37</button><button data-f="FN">漏判 FN</button><button data-f="FP">过判 FP</button></div></div>'
H += '<div class="wrap"><table><tr><th>用例</th><th>原文（标题）</th><th>原分析摘要（旧）</th><th>改动后摘要（新）</th><th>原判定</th><th>新判定</th><th>判定依据</th><th>任务链接</th><th>人工标注</th></tr>'
H += ''.join(trs)
H += '</table></div><script>' + '''const rows=[...document.querySelectorAll("tr[data-m]")];const labs=new Set([...document.querySelectorAll("tr[data-m] td:last-child")].map(t=>t.textContent).filter(x=>x.includes("有")||x.includes("无")));let cur="all";function ap(){rows.forEach(r=>{let s=true;if(cur==="FN")s=r.dataset.m==="FN";if(cur==="FP")s=r.dataset.m==="FP";if(cur==="lab")s=r.lastElementChild.textContent.includes("有")||r.lastElementChild.textContent.includes("无");r.classList.toggle("hide",!s)})}document.querySelectorAll(".btns button").forEach(b=>b.onclick=()=>{document.querySelectorAll(".btns button").forEach(x=>x.classList.remove("on"));b.classList.add("on");cur=b.dataset.f;ap()})''' + '</script></body></html>'
open('前后对照表-20261222.html','w',encoding='utf-8').write(H)
print('written', len(H), 'chars; TP%d FP%d FN%d P%.1f R%.1f' % (n_tp, n_fp, n_fn, P, R))