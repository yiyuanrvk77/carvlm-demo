# -*- coding: utf-8 -*-
import io, os, re
targets = []
for name in os.listdir('.'):
    if not name.endswith('.md'):
        continue
    s = io.open(name, encoding='utf-8', errors='ignore').read()
    if '类型一致率' in s and ('1/2' in s or '50.0%' in s):
        targets.append(name)
print('files:', targets)
old_pat = re.compile(r'类型一致率 [^。；\n]*')
for name in targets:
    s = io.open(name, encoding='utf-8').read()
    before = old_pat.findall(s)
    s2 = old_pat.sub('类型一致率 2/2=100.0%（2026-12-23 b5-93 人工复核改判「压线」后由 1/2 升为 2/2）', s)
    if s2 != s:
        io.open(name, 'w', encoding='utf-8').write(s2)
        print('patched', name, '| before:', before[:2])
