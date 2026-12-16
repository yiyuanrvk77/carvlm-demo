p='策略流程图.md'
s=open(p,encoding='utf-8').read()
marker='> 依据：`carvlm策略-20261213.md` + 规则口径 v21 + 知识图谱/人工裁决边界 + 当前 RAG-lite 实测结论。\n'
if '![carvlm 分析策略流程图](carvlm策略流程图.png)' not in s:
    s=s.replace(marker,marker+'\n![carvlm 分析策略流程图](carvlm策略流程图.png)\n',1)
open(p,'w',encoding='utf-8').write(s)
print('image linked')
