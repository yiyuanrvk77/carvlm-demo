import re, sys
sys.stdout.reconfigure(encoding='utf-8')
t = open('_report3.html', encoding='utf-8').read()
print('len', len(t))
print(t[:1200])
print('...HITS...')
for m in re.finditer('91\\.7|57\\.9|误报|8 条漏判|11 / 1 / 8 / 6|26 条', t):
    print(m.start(), repr(t[max(0,m.start()-80):m.start()+90]).replace('\\n',' ')[:330])