# -*- coding: utf-8 -*-
import io
p = "eval/violations.py"
s = io.open(p, encoding="utf-8").read()
if "_TWO_CARS" not in s:
    guard = """# 两辆车各停在一个车位里 不是 一辆车占两个车位（b5-165 误判）
# 出现 两辆/两台 + 相邻/并排 + 车位 时，SLOT 关键词不算跨位
_TWO_CARS = ("两辆", "两台", "两车", "2辆", "2台")
_ADJACENT = ("相邻", "并排", "挨着", "旁边", "毗邻")


def _two_cars_two_spaces(q: str) -> bool:
    return (any(k in q for k in _TWO_CARS)
            and any(k in q for k in _ADJACENT)
            and "车位" in q)


def _block_evidence(q: str) -> bool:"""
    s = s.replace("def _block_evidence(q: str) -> bool:", guard, 1)
    old = ('    if any(k in q for k in SLOT):\n'
           '        return "占两个车位"\n'
           '    if "车位" in q and any(k in q for k in SLOT_SPAN):\n'
           '        return "占两个车位"')
    new = ('    if not _two_cars_two_spaces(q):\n'
           '        if any(k in q for k in SLOT):\n'
           '            return "占两个车位"\n'
           '        if "车位" in q and any(k in q for k in SLOT_SPAN):\n'
           '            return "占两个车位"')
    assert old in s, "anchor not found"
    s = s.replace(old, new, 1)
    io.open(p, "w", encoding="utf-8").write(s)
    print("patched")
else:
    print("already")