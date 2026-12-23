# -*- coding: utf-8 -*-
import sys
sys.stdout.reconfigure(encoding='utf-8')
doc = open('_report3.html', encoding='utf-8').read() + open('_feishu_table.html', encoding='utf-8').read() + open('_feishu_facts_oss.html', encoding='utf-8').read()
terms = ['负结果','方差','污染','错 6 条','作废','误报','捷途','铁路','提示','混帧','12 帧','SAHI','ROI','主体大图','单跑','旧金标']
for t in terms: print('%-8s %s' % (t, '有' if t in doc else '—'))
i = doc.find('负结果')
print(doc[i-50:i+300] if i>0 else '')