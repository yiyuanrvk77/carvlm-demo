# -*- coding: utf-8 -*-
"""型号字 → 品牌车系 确定性映射（P0 品牌证据链第一层）。

设计原则：
  1. 只认确定性的型号字/中文字号，不做模糊猜测；
  2. 命中即定品牌，可解释、可回归；
  3. VLM 只在无字时兜底（不在本模块内）。

用法：
  from modelname_map import match_brand, match_all
  match_brand("黑色理想L系列SUV")     -> ("理想", "L系列", "理想L系列")
  match_brand("白色五菱宏光MINI EV")   -> ("五菱", "宏光MINI EV", "五菱宏光MINI EV")
"""
from __future__ import annotations

import re

# brand -> [(型号字, 车系/别名), ...]
# 只用“车型代号/中文正式名”，不用“理想车主”之类泛称。
BRAND_MODELS = {
    "理想": [
        ("理想MEGA", "MEGA"), ("MEGA", "MEGA"),
        ("理想L9", "L9"), ("理想L8", "L8"), ("理想L7", "L7"), ("理想L6", "L6"),
        ("理想L系列", "L系列"), ("L系列", "L系列"),
        ("理想i8", "i8"), ("理想i6", "i6"),
        ("理想ONE", "ONE"),
    ],
    "五菱": [("五菱宏光MINI EV", "宏光MINI EV"), ("宏光MINI", "宏光MINI EV"),
             ("五菱缤果", "缤果"), ("五菱星光", "星光"), ("五菱", "五菱")],
    "比亚迪": [("比亚迪汉", "汉"), ("汉EV", "汉"), ("汉DM", "汉"), ("唐DM", "唐"),
               ("比亚迪唐", "唐"), ("比亚迪宋", "宋"), ("宋PLUS", "宋"), ("秦PLUS", "秦"),
               ("比亚迪秦", "秦"), ("海豹", "海豹"), ("海豚", "海豚"), ("比亚迪", "比亚迪")],
    "特斯拉": [("Model Y", "Model Y"), ("Model 3", "Model 3"), ("特斯拉", "特斯拉")],
    "小米": [("小米SU7", "SU7"), ("SU7", "SU7"), ("小米YU7", "YU7"), ("YU7", "YU7"), ("小米", "小米")],
    "问界": [("问界M9", "M9"), ("问界M8", "M8"), ("问界M7", "M7"), ("问界M5", "M5"), ("问界", "问界")],
    "华为": [("华为智界", "智界"), ("智界R7", "R7"), ("智界S7", "S7"), ("华为", "华为"), ("智界", "智界")],
    "岚图": [("岚图梦想家", "梦想家"), ("岚图FREE", "FREE"), ("岚图", "岚图")],
    "阿维塔": [("阿维塔12", "12"), ("阿维塔11", "11"), ("阿维塔", "阿维塔")],
    "智己": [("智己LS7", "LS7"), ("智己LS6", "LS6"), ("智己L6", "L6"), ("智己", "智己")],
    "蔚来": [("蔚来ES8", "ES8"), ("ES8", "ES8"), ("蔚来ES6", "ES6"), ("ES6", "ES6"),
             ("蔚来ET7", "ET7"), ("ET7", "ET7"), ("蔚来", "蔚来")],
    "小鹏": [("小鹏G9", "G9"), ("小鹏G6", "G6"), ("小鹏P7", "P7"), ("小鹏X9", "X9"), ("小鹏", "小鹏")],
    "极氪": [("极氪001", "001"), ("极氪009", "009"), ("极氪7X", "7X"), ("极氪", "极氪")],
    "丰田": [("丰田", "丰田"), ("卡罗拉", "卡罗拉"), ("凯美瑞", "凯美瑞"), ("汉兰达", "汉兰达"),
             ("轩逸", "轩逸")],
    "本田": [("本田", "本田"), ("雅阁", "雅阁"), ("思域", "思域"), ("CR-V", "CR-V")],
    "大众": [("大众", "大众"), ("速腾", "速腾"), ("迈腾", "迈腾"), ("帕萨特", "帕萨特"), ("途观", "途观")],
    "奔驰": [("奔驰", "奔驰"), ("宝马", "奔驰")],
    "宝马": [("宝马", "宝马")],
    "奥迪": [("奥迪", "奥迪")],
    "凯迪拉克": [("凯迪拉克", "凯迪拉克")],
    "日产": [("日产", "日产")],
    "路虎": [("路虎", "路虎")],
    "吉利": [("吉利", "吉利"), ("星越", "星越"), ("银河", "银河")],
    "长安": [("长安", "长安"), ("深蓝", "深蓝")],
    "埃安": [("埃安", "埃安"), ("AION", "AION")],
    "零跑": [("零跑", "零跑")],
    "哪吒": [("哪吒", "哪吒")],
}

# 只写品牌名（没有型号字）也算「品牌提及」，但证据强度低于型号字：',
# 用于「模型说这是理想SUV」这类描述；仍排除「理想车主」等泛称。',
'_BARE_BRANDS = tuple(BRAND_MODELS.keys())',
'',
# 只写品牌名（没有型号字）也算「品牌提及」，但证据强度低于型号字：
# 用于「模型说这是理想SUV」这类描述；仍排除「理想车主」等泛称。
_BARE_BRANDS = tuple(BRAND_MODELS.keys())

# 反向索引：长词优先，避免 "L6" 抢先匹配 "理想L6"
_INDEX = []
for _brand, _items in BRAND_MODELS.items():
    for _alias, _series in _items:
        _INDEX.append((_alias, _brand, _series))
for _b in _BARE_BRANDS:
    _INDEX.append((_b, _b, None))
_INDEX.sort(key=lambda x: -len(x[0]))

# 这些词出现在“谁的车”语境里才算型号字命中；避免“理想车主”泛称直接定品牌
_GENERIC = ("理想车主", "理想车", "理想汽车", "理想品牌", "理想SUV", "理想L系列SUV")
# 裸品牌名后面跟这些词时只是群体/品牌讨论，不当作画面里的车
_GENERIC_SUFFIX = ("车主", "车友", "汽车", "品牌", "进行曲", "粉丝", "官方",
                   "发布会", "车系", "车型", "用户", "车主群", "梗")


def match_all(text: str) -> list[dict]:
    """返回所有命中，长词优先且互不重叠。"""
    if not text:
        return []
    taken = []
    out = []
    for alias, brand, series in _INDEX:
        start = text.find(alias)
        while start >= 0:
            end = start + len(alias)
            _is_bare = (series is None)
            _tail = text[end:end + 3]
            if _is_bare and any(_tail.startswith(suf) for suf in _GENERIC_SUFFIX):
                start = text.find(alias, start + 1)
                continue
            if not any(s < end and start < e for s, e in taken):
                taken.append((start, end))
                out.append({"alias": alias, "brand": brand, "series": series,
                            "kind": "model" if series else "brand_name",
                            "span": [start, end]})
                break
            start = text.find(alias, start + 1)
    out.sort(key=lambda x: x["span"][0])
    return out


def match_brand(text: str):
    """单主体场景：返回 (brand, series, alias)；无命中返回 (None, None, None)。"""
    hits = match_all(text)
    if not hits:
        return None, None, None
    h = hits[0]
    return h["brand"], h["series"], h["alias"]


def brands_of(text: str) -> list[str]:
    """去重后的品牌列表，保持出现顺序。"""
    seen, out = set(), []
    for h in match_all(text):
        if h["brand"] not in seen:
            seen.add(h["brand"])
            out.append(h["brand"])
    return out


if __name__ == "__main__":
    import json, sys
    samples = [
        "黑色理想L系列SUV斜向停放碾压车位入口白色实线",
        "白色五菱宏光MINI EV车身骑跨相邻两个充电车位的白色分界线",
        "画面中的银色丰田新能源轿车依据车头丰田品牌标识可识别",
        "理想车主将车停在充电位",
        "小米SU7与问界M9并排停放",
        "Model Y 与 Model 3 同框",
    ]
    for s in samples:
        print(json.dumps({"text": s, "brands": brands_of(s), "hits": match_all(s)},
                         ensure_ascii=False))
