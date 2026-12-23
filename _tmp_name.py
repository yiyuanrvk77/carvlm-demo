import re, sys
sys.stdout.reconfigure(encoding='utf-8')
for f in ('_report3.html','_feishu_table.html','_feishu_facts_oss.html','_feishu_pitfalls.html'):
    t = open(f, encoding='utf-8').read()
    hits = [m.start() for m in re.finditer('卢', t)]
    print(f, '卢 出现', len(hits), [t[max(0,h-15):h+15] for h in hits[:5]])