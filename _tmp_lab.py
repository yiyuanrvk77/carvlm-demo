import json, sys
sys.stdout.reconfigure(encoding='utf-8')
L = json.load(open('证据召回-标注-总表-20261221.json', encoding='utf-8'))
print(len(L))
for k in ('b3-010','b3-018','b5-165'): print(k, json.dumps(L.get(k), ensure_ascii=False)[:400])
print(list(L.items())[0])