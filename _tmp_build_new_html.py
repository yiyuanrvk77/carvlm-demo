# -*- coding: utf-8 -*-
import json, base64, html as H
from pathlib import Path
from lxml import html as LH
ROOT=Path(r'C:/Users/jinxi/Documents/deepseek-harness/default-workspace/carvlm-demo')
labels=json.loads((ROOT/'证据召回-标注-总表-20261221.json').read_text(encoding='utf-8'))
exp={}
for line in (ROOT/'_exp_v3_all.jsonl').read_text(encoding='utf-8').splitlines():
    if line.strip():
        r=json.loads(line); exp[r['id']]=r
doc=LH.fromstring((ROOT/'_feishu_table.html').read_text(encoding='utf-8'))
tab={}
for tr in doc.xpath('//tr[td]'):
    cells=tr.xpath('./td')
    if len(cells)<9: continue
    cid=cells[0].text_content().strip()
    link=''
    aa=cells[7].xpath('.//a/@href')
    if aa: link=aa[0]
    tab[cid]={'old':cells[4].text_content().strip(),'new':cells[5].text_content().strip(),'reason':cells[6].text_content().strip(),'link':link,'manual':cells[8].text_content().strip(),'result':cells[9].text_content().strip() if len(cells)>9 else ''}
def esc(x): return H.escape(str(x or ''), quote=False)
def p(x,cls=''): return f'<p>{x}</p>' if not cls else f'<p class="{cls}">{x}</p>'
def ul(items): return '<ul>'+''.join(f'<li>{x}</li>' for x in items)+'</ul>'
def h2(x): return f'<h2>{x}</h2>'
def h3(x): return f'<h3>{x}</h3>'
parts=[]
parts.append(h2('12/22 16:10 新版（详细版）：流程图 + 摘要主出口 + 判定三跑 + 37 条人工核对'))
parts.append(p('<b>口径：</b>v3 摘要主出口 + 品牌门；判定对外只认三跑多数票。26 条可算样本仅作阶段诊断，信息要素召回待人工标注，140 条标完后重报正式版。旧 P91.7%/R57.9% 与单次重放 P100%/R26.3% 都已降级为历史诊断。'))
parts.append(h2('0. 详细流程图（放在最上面先看）'))
img=base64.b64encode((ROOT/'assets'/'flowchart-20261222.png').read_bytes()).decode('ascii')
parts.append(f'<p><img src="data:image/png;base64,{img}" alt="carvlm v3 详细流程图"></p>')
parts.append(p('<b>图后逐节点说明：</b>'))
parts.append(ul([
  '<b>0.1 入口与分流：</b>作品内容先经过同帧前置门。同一条内容帧全相同 → single_image_summary，1 张图也产出四槽；跨条重复/搬运 → reuse_summary，标 duplicate_of，不重复调用；其余 → video_multimodal。这里只决定摘要路径，不是“能不能摘要”的门。',
  '<b>0.2 摘要主出口：</b>摘要侧单独取 12–16 帧全程低密度（按镜头 1–2 帧）；汇总 visual / OCR / audio / title_metadata 四路来源；每条事实带 source + frame/time；统一进入 what_happened、brands_models、location、disposition 四槽；同时输出 machine_facts 与 human_summary。判不判得出违规、证据足不足、是否进复核，摘要都必须产出。',
  '<b>0.3 判定支路：</b>判定侧单独取均匀 6 帧原生，长视频事件窗 7–8 帧。先过帧数<2 硬门和标题/标签泄露审计，再由视觉模型只出 facts / wheel_line / brand；规则层冻结，固定走三条闸门 + 他牌门 + 品牌门（brand≠理想 → 不下违规结论）。证据充分才自动处置，否则进复核队列。',
  '<b>0.4 评测与开工门：</b>判定 P/R 每案跑 3 次取 presence 多数票；信息要素召回由人工标 covered/wrong，分开报覆盖率与写错率；视频/静态图/重复条三个分母不混算。金标必须等于人工裁决，测试池/开发池/规则/下架清单分别指纹，三跑缺失或摘要结构不合规直接 exit 2。'
]))
parts.append(p('<b>一句话：</b>描述做宽（摘要无条件、全品牌、全场景）｜判定收窄（品牌门 + 规则层冻结 + 证据不足挂起）｜指标分开报（判定 P/R、信息要素召回、可引用性）。'))
parts.append(h2('1. 目标与口径'))
parts.append(ul([
  '<b>主目标：</b>提升分析准确率，不是研判；读摘要应获得与直接看视频基本一致的重要信息。',
  '<b>摘要必须回答：</b>①发生了什么；②涉及哪些品牌/车型/产品；③在哪里；④是否需要投诉处置。',
  '<b>考察指标：</b>判定精确率 P + 违规事实召回率 R；新增并列指标“信息要素召回”；误报一条都不能涨。',
  '<b>品牌口径：</b>非理想主体（他牌 + unknown）不下违规结论，但摘要仍要描述是谁的车、做了什么事，不能因为是 unknown 就留白。',
  '<b>样本口径：</b>149 条活跃样本（182−下架 33）；已标 37/149，可算 P/R 26 条；26 条只说明方向，不能当交付结论。',
  '<b>判定口径：</b>对外只认三跑 presence 多数票；单跑、单次 answer 规则重放只作诊断。测试池只作防回退，不作对外指标。'
]))
parts.append(h2('2. 数据与口径'))
parts.append(ul([
  '182 条采集 → 平台下架 33 条剔除 → <b>149 条活跃</b>。',
  '人工已标 <b>37/149</b>：裁决 label 16、unclear 10，其余沿用旧金标；可算 P/R 的 26 条（unclear 排除）。',
  '旧金标 37 条里错 6 条，已按人工裁决修正；空壳金标 bug 已修（33→36 条修正）。',
  '回归集 v2：开发池 161 条、测试池 33 条；测试池曾被调参污染（b5-19、b5-46），只作 backstop。',
  '分母拆分：video_multimodal / single_image_summary / reuse_summary；三类不混算。'
]))
parts.append(h2('3. 本次 v3 实测（26 条可算样本，阶段诊断）'))
parts.append(h3('3.1 判定层（三跑多数票）'))
parts.append('<table border="1" cellspacing="0" cellpadding="5"><tr><th>指标</th><th>v3 三跑（对外口径）</th><th>旧单次重放（诊断，已降级）</th></tr><tr><td>精确率 P</td><td><b>100.0%</b></td><td>100.0%</td></tr><tr><td>召回率 R</td><td><b>21.1%</b></td><td>26.3%</td></tr><tr><td>TP / FP / FN / TN</td><td><b>4 / 0 / 15 / 7</b></td><td>5 / 0 / 14 / 7</td></tr><tr><td>三跑 presence 一致</td><td>23/26</td><td>—</td></tr></table>')
parts.append(p('<b>15 条漏判：</b>b5-16、b5-19、b5-35、b5-38、b5-41、b5-46、b5-47、b5-48、b5-49、b5-72、b5-36、b5-134、b3-010、b3-018、b3-035。误报 0。'))
parts.append(p('三跑 presence 票型：0/3 跑 20 案、1/3 跑 2 案、2/3 跑 1 案、3/3 跑 3 案；3 条存在翻转，证明单跑不能对外。'))
parts.append(h3('3.2 摘要出口'))
parts.append('<table border="1" cellspacing="0" cellpadding="5"><tr><th>指标</th><th>数值</th><th>说明</th></tr><tr><td>有摘要</td><td><b>26/26</b></td><td>判定 insufficient / noise / 复核也保留摘要</td></tr><tr><td>四槽/来源/人读去帧号校验</td><td><b>26/26</b></td><td>结构合规，不等于语义正确</td></tr><tr><td>摘要 tokens p50</td><td><b>17.2k</b></td><td>12 帧或复用判定帧</td></tr><tr><td>信息要素召回</td><td>待人工标</td><td>需 covered/wrong，不拿结构通过冒充</td></tr></table>')
parts.append(h3('3.3 证据层与处置'))
parts.append('<table border="1" cellspacing="0" cellpadding="5"><tr><th>指标</th><th>数值</th><th>说明</th></tr><tr><td>车标：能认定时认对</td><td>74%（新跑）/ 50.0%（存量）</td><td>标题提示 74% vs 无提示 53%</td></tr><tr><td>车标：看不清时合理弃权</td><td>88.9%</td><td>误报底线</td></tr><tr><td>行为召回</td><td>81.8%</td><td>人工判有行为时，模型写出了 facts 的比例</td></tr><tr><td>可引用性</td><td>对8 / 部分17 / 错11 → 21.6%</td><td>单列指标</td></tr><tr><td>挂起率 / 自动处置率</td><td>18.1%（27/149） / 81.9%（122/149）</td><td>证据不足/结构冲突 → 人工</td></tr><tr><td>facts 信息量</td><td>0.67 → 6.7 条/案</td><td>平台原分析 4.9 条</td></tr></table>')
parts.append(h3('3.4 成本与速度'))
parts.append('<table border="1" cellspacing="0" cellpadding="5"><tr><th>场景</th><th>tokens p50</th><th>时延 p50</th></tr><tr><td>单跑（均匀 6 帧原生）</td><td>9.7k</td><td>6.8s</td></tr><tr><td>单跑（事件窗 8 帧 @768）</td><td>12.3k</td><td>7.9s</td></tr><tr><td>研判模式（两遍调用）</td><td>18.5k</td><td>14.3s</td></tr><tr><td>三跑多数票</td><td>~9.7k</td><td>25–27s</td></tr></table>')
parts.append(h2('4. 前后对比与 37 条人工核对表'))
parts.append(p('本节给出 37 条已人工标注用例的逐条核对。原判定=旧落盘；新判定=品牌门后的规则重抽诊断；v3 三跑=26 条可算样本的 presence 多数票；摘要校验=机器结构/来源/人读去帧号校验。更完整的 149 条前后对照表在文末入口。'))
parts.append('<table border="1" cellspacing="0" cellpadding="4"><tr><th>用例</th><th>人工品牌</th><th>人工行为/类型</th><th>人工备注</th><th>可引用性</th><th>裁决</th><th>原判定</th><th>新判定（诊断）</th><th>v3 三跑</th><th>摘要校验</th><th>MaaS</th></tr>')
for cid,v in labels.items():
    t=tab.get(cid,{})
    e=exp.get(cid)
    if e:
        wv=e.get('whole_vote') or {}
        v3=('有·'+'、'.join(wv.get('majority_types') or [])) if wv.get('has_violation') else '无'
        sv='通过' if not (e.get('summary') or {}).get('validation_errors') else '不通过'
    else:
        v3='未计入P/R'; sv='—'
    brand=str(v.get('brand_truth') or '—')
    if v.get('brand_ok'): brand += ' / 认'+str(v.get('brand_ok'))
    act=str(v.get('act') or '—'); atyp=str(v.get('act_type') or '')
    acthtml=esc(act + ('·'+atyp if atyp else ''))
    dec={'label':'人工改标','gold':'沿用旧金标','unclear':'不可判/排除'}.get(str(v.get('decision') or ''),'—')
    link=t.get('link','')
    maas=f'<a href="{esc(link)}">MaaS</a>' if link else '—'
    parts.append('<tr>'+''.join([
      f'<td><b>{esc(cid)}</b></td>',f'<td>{esc(brand)}</td>',f'<td>{acthtml}</td>',f'<td>{esc(v.get("note") or "—")}</td>',f'<td>{esc(v.get("cite") or "—")}</td>',f'<td>{esc(dec)}</td>',f'<td>{esc(t.get("old") or "—")}</td>',f'<td>{esc(t.get("new") or "—")}</td>',f'<td>{esc(v3)}</td>',f'<td>{esc(sv)}</td>',f'<td>{maas}</td>'
    ])+'</tr>')
parts.append('</table>')
parts.append(h2('5. 可引用性（单列）'))
parts.append(p('对 8 / 部分 17 / 错 11 → 对率 <b>21.6%</b>。结构合规很好：facts 带帧号 100%、帧号在范围内 100%、quote 均值 24 字（≤40 字 99%），但语义对不上仍算错。结论：不是格式问题，是描述与帧内容对齐问题。下一版继续单列追踪，目标对率提到 50%。'))
parts.append(h2('6. 帧数上限核查'))
parts.append(ul([
  '拉取端没有 12 帧限制：maas_frames() 会下载任务详情里的全部 frames。',
  '限制来自取帧预算：存量跑批只送事件窗 7–8 帧；报告页原先只展示 12 张（展示上限，已放开到 24）。',
  '平台实际：142 条有 frame_count 的任务，p50=9、最大 32、≥17 帧的 29 条；我们确实少喂了。',
  '下一步 A/B：平台全帧（最多 25）+ 均匀选 12，三项同报：召回 / 误报 / tokens。'
]))
parts.append(h2('7. 完善情况（已验证有效）'))
parts.append('<table border="1" cellspacing="0" cellpadding="5"><tr><th>改动</th><th>证据</th></tr><tr><td>均匀 6 帧原生</td><td>沉默 12→9/34、召回 27.3%→36.4%、P 100% 不变、tokens -20%</td></tr><tr><td>规则层事实→类型映射 + 他牌门</td><td>旧口径 P 80%→91.7%，零新增误报</td></tr><tr><td>品牌门</td><td>非理想主体不下违规结论 → v3 FP 0</td></tr><tr><td>v3 摘要主出口</td><td>摘要 26/26 可用；判定不再阻塞摘要</td></tr><tr><td>v3 三跑</td><td>P 100.0% / R 21.1%；presence 一致 23/26</td></tr><tr><td>两遍调用</td><td>信息量 1.2→6.7 条/案、100% 带帧、+90% tokens</td></tr><tr><td>标题提示</td><td>车标认对 74% vs 无提示 53%</td></tr></table>')
parts.append(h2('8. 走偏检查'))
parts.append(ul([
  '判定粒度：事实层“画面有没有违规”与处置判断“该不该处置”分列，不混在一起。',
  '误报硬线：新增规则必须过 170 重放 + 开发池 + 测试池，零新增误报才可接受。',
  '信息量不等于正确性：facts 6.7 条/案只说明写得多，信息要素召回必须人工标 covered/wrong。',
  '取帧结论不能串场：均匀 12 帧零增益只适用于判定 P/R，不能否定摘要侧 12–16 帧全程采样。',
  '摘要结构合规不能冒充语义正确；可引用性仍是 21.6%，单列。'
]))
parts.append(h2('9. 下一步优先级'))
parts.append('<table border="1" cellspacing="0" cellpadding="5"><tr><th>优先级</th><th>事项</th><th>验证/产出</th></tr><tr><td>P0</td><td>填 26 条信息要素标注（发生了什么 / 品牌型号 / 在哪 / 是否需处置 + covered/wrong）</td><td>出信息要素覆盖率与写错率</td></tr><tr><td>P0</td><td>摘要侧 12–16 帧 A/B：按镜头切分 vs 均匀</td><td>只评摘要覆盖，不用判定 P/R 替代</td></tr><tr><td>P0</td><td>继续人工标注 37/149 → 80+</td><td>让正式对外数字站得住</td></tr><tr><td>P1</td><td>MaaS OCR / 声纹接入摘要事实集</td><td>source=ocr/audio，规则层不碰</td></tr><tr><td>P1</td><td>可引用性独立追踪</td><td>21.6% → 50%</td></tr><tr><td>P2</td><td>瞬态违规样本 10–20 条</td><td>验证事件窗对逆行/闯红灯</td></tr></table>')
parts.append(h2('10. 复现'))
parts.append('<p><code>python eval/gate_check.py → python eval/build_v3_eval.py → python eval/info_element_progress.py</code><br>其余：label_progress / eval_split / build_compare_table / build_review_v2 / build_demo。</p>')
parts.append(h2('11. 全量入口与关键文件'))
parts.append(ul([
  '在线报告：https://zhiruicx.feishu.cn/wiki/IAMqwL2n7io2XdkTlf8cIruknJh',
  'GitHub：https://github.com/yiyuanrvk77/carvlm-demo',
  'Demo：https://yiyuanrvk77.github.io/carvlm-demo/evidence-v2.html',
  '本地：全量文档-20261222.md、评估-v3-三跑与摘要-20261222.md、前后对照表-20261222.html、_exp_v3_all.jsonl、信息要素标注-第1批-26条-20261222.html。',
  '开工门：eval/gate_check.py + eval/开工门-锁定.json；运行：eval/run.py、eval/violations.py。'
]))
body=''.join(parts)
full='<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>carvlm v3 detailed</title></head><body>'+body+'</body></html>'
(ROOT/'_feishu_new_detailed.html').write_text(full,encoding='utf-8')
(ROOT/'_feishu_new_detailed.txt').write_text(H.unescape(__import__('re').sub('<[^>]+>','',body)),encoding='utf-8')
print('rows',len(labels),'html_bytes',len(full.encode('utf-8')),'img_b64',len(img))