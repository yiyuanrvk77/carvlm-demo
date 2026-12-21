# -*- coding: utf-8 -*-
"""平台知识图谱的两个用途：主体消解（含黑称/梗）和官方违规分类。

都是免费只读接口，带本地缓存，跑批时不会拖慢。
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request

BASE = 'https://maas.zhiruicx.com/api/v1/projects/maas-catalog/tools/call'
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'kg-cache.json')


def _key():
    return os.environ.get('MAAS_AK', '')


def _call(tool, args, timeout=20):
    key = _key()
    if not key:
        return None
    body = json.dumps({'tool': tool, 'arguments': args}).encode()
    req = urllib.request.Request(BASE, data=body, headers={
        'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            d = json.loads(r.read().decode())
        return (d.get('data') or {}).get('structured_content')
    except Exception:
        return None


def _cache():
    if os.path.exists(CACHE):
        try:
            return json.load(open(CACHE, encoding='utf-8'))
        except Exception:
            pass
    return {'resolve': {}, 'scenes': None}


def _save(c):
    try:
        json.dump(c, open(CACHE, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    except Exception:
        pass


def resolve(text, scope='all'):
    """文本 → 主体。返回 {'name': '理想汽车', 'confidence': 0.85, 'alias_type': 'common'} 或 None。"""
    if not text:
        return None
    c = _cache()
    hit = c['resolve'].get(text)
    if hit is not None:
        return hit or None
    d = _call('kg_resolve', {'text': text, 'project_scope': scope})
    subj = None
    if d and d.get('subjects'):
        s = max(d['subjects'], key=lambda x: x.get('confidence', 0))
        subj = {'name': s.get('name'), 'confidence': s.get('confidence'),
                'alias_type': s.get('alias_type'), 'matched': s.get('matched_alias')}
    c['resolve'][text] = subj
    _save(c)
    return subj


def scenes(scope='lixiang'):
    """官方违规场景清单（缓存在本地，避免每次拉）。"""
    c = _cache()
    if c.get('scenes'):
        return c['scenes']
    d = _call('kg_search', {'node_type': 'violation_scene', 'project_scope': scope, 'size': 50})
    items = (d or {}).get('items') or []
    names = [i.get('name') for i in items if i.get('name')]
    c['scenes'] = names
    _save(c)
    return names


# 与「车 + 停车/行驶」直接相关的官方场景；其余属于内容治理，不进画面事实层
DRIVING_SCENES = [
    '跨线斜停', '占用双车位', '堵出入口', '占充电位', '压盲道',
    '停人行道或黄线区', '单行道或地库违停', '加塞或别车', '逆行', '压实线',
]

def products(scope='lixiang'):
    """项目下的产品（车型）清单。"""
    c = _cache()
    key = 'products:' + scope
    if c.get(key):
        return c[key]
    d = _call('kg_search', {'node_type': 'product', 'project_scope': scope, 'size': 100})
    names = [i.get('name') for i in (d or {}).get('items') or [] if i.get('name')]
    c[key] = names
    _save(c)
    return names


def brand_tree(scopes=('lixiang', 'audi', 'rongwei')):
    """品牌 → 车型 的族谱。用于把"L9/YU7"这类车型映射回品牌。"""
    c = _cache()
    if c.get('tree'):
        return c['tree']
    tree = {}
    for s in scopes:
        for name in products(s):
            brand = None
            for b in ('理想', '问界', '小米', '蔚来', '小鹏', '极氪', '坦克', '领克',
                      '荣威', '比亚迪', '特斯拉', '宝马', '奥迪', '大众', '丰田'):
                if name.startswith(b):
                    brand = b
                    break
            if brand:
                tree.setdefault(brand, []).append(name)
    c['tree'] = tree
    _save(c)
    return tree
