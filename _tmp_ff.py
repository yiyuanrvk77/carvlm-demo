# -*- coding: utf-8 -*-
import html, json, sys
sys.path.insert(0,'eval'); sys.stdout.reconfigure(encoding='utf-8')
import metrics as M, replay_rules as RR
def esc(s): return html.escape(str(s or ''))
down = set(json.load(open('下架清单-20261221.json', encoding='utf-8')).get('ids') or [])
cache = json.load(open('eval/maas-detail-cache.json', encoding='utf-8'))
rows = {}
for run in ('b5run_all','b5xrun','b3run','importrun','import123'):
    for r in RR.load_run(run): rows.setdefault(str(r['id']), r)
active = [cid for cid in sorted(rows) if cid not in down]
out = ['<h2>12. 原分析结构化要素（旧）vs 现行 facts（新）</h2>',
       '<p>卢老师要的「对比前后的 AI 摘要和结构化要素提取结果」：旧 = 平台 MaaS 任务的 facts（max 3 条）；新 = 现行模型输出的 facts quote（max 3 条，带帧号）。</p>',
       '<table border="1" cellspacing="0" cellpadding="3">',
       '<tr><th>用例</th><th>原分析 facts（旧，平台）</th><th>现行 facts（新，带帧号）</th></tr>']
for cid in active:
    dt = cache.get(cid) or {}
    r = rows[cid]
    ans = M.parse_answer(r.get('answer') or '')
    of = [str(x)[:70] for x in (dt.get('facts') or [])[:3]]
    nf = ['%s（帧%s）' % (str(f.get('quote') or '')[:50], f.get('frames')) for f in (ans.get('facts') or [])[:3] if isinstance(f, dict)]
    out.append('<tr><td>%s</td><td>%s</td><td>%s</td></tr>' % (esc(cid), esc('；'.join(of) or '（无）'), esc('；'.join(nf) or '（无）')))
out.append('</table>')
open('_feishu_facts.html','w',encoding='utf-8').write(''.join(out))
print('facts table chars', sum(len(x) for x in out), 'rows', len(active))