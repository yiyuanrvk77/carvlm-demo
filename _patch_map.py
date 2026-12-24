# -*- coding: utf-8 -*-
import io, re
p = r'eval/modelname_map.py'
s = io.open(p, encoding='utf-8').read()
if '_GENERIC_SUFFIX' not in s:
    old = '_GENERIC = ("理想车主", "理想车", "理想汽车", "理想品牌", "理想SUV", "理想L系列SUV")'
    new = ('_GENERIC = ("理想车主", "理想车", "理想汽车", "理想品牌", "理想SUV", "理想L系列SUV")\n'
           '# 裸品牌名后面跟这些词时只是群体/品牌讨论，不当作画面里的车\n'
           '_GENERIC_SUFFIX = ("车主", "车友", "汽车", "品牌", "进行曲", "粉丝", "官方",\n'
           '                   "发布会", "车系", "车型", "用户", "车主群", "梗")')
    assert old in s
    s = s.replace(old, new)
    anchor = '            if not any(s < end and start < e for s, e in taken):'
    repl = ('            _is_bare = (series is None)\n'
            '            _tail = text[end:end + 3]\n'
            '            if _is_bare and any(_tail.startswith(suf) for suf in _GENERIC_SUFFIX):\n'
            '                start = text.find(alias, start + 1)\n'
            '                continue\n'
            + anchor)
    assert anchor in s
    s = s.replace(anchor, repl)
    io.open(p, 'w', encoding='utf-8').write(s)
    print('patched')
else:
    print('already')
