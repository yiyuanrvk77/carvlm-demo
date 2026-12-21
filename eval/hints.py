# -*- coding: utf-8 -*-
"""主体指向（subject_hint）。

只从标题里抽品牌/车型名词，绝不抽结论。这是「看哪辆车」的线索，不是「有没有违规」的答案。
白名单之外的词一律不吐，防止标题整句漏进提示词。
"""
from __future__ import annotations

import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

BRANDS = [
    '理想', '问界', '捷途', '比亚迪', '小米', '特斯拉', '蔚来', '小鹏', '极氪', '坦克',
    '领克', '荣威', '零跑', '哪吒', '大众', '丰田', '本田', '奔驰', '奥迪', '吉利',
    '长安', '五菱', '沃尔沃', '宝马', '埃安', '深蓝', '方程豹', '仰望', '智界', '享界',
]
MODELS = ['MEGA', 'L9', 'L8', 'L7', 'L6', 'M9', 'M8', 'M7', 'SU7', 'YU7']


# 车型 → 品牌：优先读平台 KG 生成的族谱（eval/brand-tree.json），读不到再用内置兜底
_TREE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'brand-tree.json')
_FALLBACK = {'MEGA': '理想', 'L9': '理想', 'L8': '理想', 'L7': '理想', 'L6': '理想',
             'M9': '问界', 'M8': '问界', 'M7': '问界', 'SU7': '小米', 'YU7': '小米'}


def _model_map():
    try:
        tree = json.load(open(_TREE_PATH, encoding='utf-8'))
    except Exception:
        return dict(_FALLBACK)
    out = dict(_FALLBACK)
    for brand, products in tree.items():
        for name in products:
            alias = name[len(brand):].strip() if name.startswith(brand) else name
            if alias:
                out.setdefault(alias.upper(), brand)
    return out


def extract(title: str) -> str:
    """返回 '理想 L9' 这样的短线索；抽不到或指代不明返回空串。

    标题里同时出现多个品牌（如"小米被追尾，理想车主…"）时不猜，直接返回空，
    让模型按画面显著性选，并在输出里标 subject_from=salient。
    """
    if not title:
        return ''

    brands = sorted({b for b in BRANDS if b in title})
    mmap = _model_map()
    hit_models = [(m, mmap[m]) for m in mmap if m and m.lower() in title.lower()]

    # 车型能把品牌定死时，以车型为准（族谱来自平台 KG）
    if hit_models:
        mb = {b for _, b in hit_models} - {None}
        if len(mb) == 1:
            brand = mb.pop()
            model = next((m for m, b in hit_models if b == brand), '')
            return (' '.join(x for x in (brand, model) if x)).strip()
        return ''  # 多个品牌的车型同时出现，不猜

    if len(brands) > 1:
        return ''
    if not brands:
        # 白名单没命中时问平台 KG，能消解"奶爸车/棺材车"这类黑称
        try:
            import kg as KG
            r = KG.resolve(title)
            if r and r.get('name') and (r.get('confidence') or 0) >= 0.5:
                return r['name'].replace('汽车', '').replace('有限公司', '')
        except Exception:
            pass
        return ''
    brand = brands[0]
    model = next((m for m, b in hit_models if b == brand), '')
    return (' '.join(x for x in (brand, model) if x)).strip()


def is_safe(hint: str) -> bool:
    """只允许白名单词，且不含任何结论词。"""
    if not hint:
        return True
    tokens = hint.split()
    ok = all(t in BRANDS or t in MODELS for t in tokens)
    bad = any(w in hint for w in ('违规', '乱停', '跨', '压线', '占位', '可处置'))
    return ok and not bad