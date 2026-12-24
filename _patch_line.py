# -*- coding: utf-8 -*-
import io
p = "eval/violations.py"
s = io.open(p, encoding="utf-8").read()
old = 'LINE = ("实线", "导流线", "车道线", "标线", "停止线", "黄线", "白线", "边线", "车位线")'
new = ('LINE = ("实线", "导流线", "车道线", "标线", "停止线", "黄线", "白线", "边线", "车位线",\n'
       '        "车位分隔线", "车位分界线", "车位边线")')
if "车位分隔线" not in s.split("LINE = (")[1].split(")")[0]:
    assert old in s
    s = s.replace(old, new, 1)
    io.open(p, "w", encoding="utf-8").write(s)
    print("patched LINE")
else:
    print("already")

t = "eval/test_rules_regression.py"
ts = io.open(t, encoding="utf-8").read()
ts = ts.replace('check("单车轮压车位线", types_of("理想SUV右侧车轮压在车位分隔线上"), ["压线"])',
                'check("单车轮压车位分隔线", types_of("理想SUV右侧车轮压在车位分隔线上"), ["压线"])')
io.open(t, "w", encoding="utf-8").write(ts)