import re, sys
sys.stdout.reconfigure(encoding='utf-8')
t = open('_report3.html', encoding='utf-8').read()
i = t.find('3.1 37 条前后对比表')
seg = t[i:i+4000]
print(seg[:3000])
print('...')
j = t.find('<h2>4.')
print('section3 end at', j, 'len', j-i)