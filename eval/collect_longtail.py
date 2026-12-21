# -*- coding: utf-8 -*-
"""按 longtail-set.json 下载候选视频（仅抖音直取；小红书/头条跳过）。"""
from __future__ import annotations

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import fetch as FETCH


def slug(it):
    s = re.sub(r'[^0-9A-Za-z_-]', '', str(it['id']))
    return (it['category'] + '-' + s)[:40]


def main():
    data = json.load(open(os.path.join(HERE, 'longtail-set.json'), encoding='utf-8'))
    out = os.path.join(HERE, 'videos', 'longtail')
    os.makedirs(out, exist_ok=True)
    for it in data['items']:
        url = it.get('url') or ''
        dst = os.path.join(out, slug(it) + '.mp4')
        if os.path.exists(dst) and os.path.getsize(dst) > 100 * 1024:
            it['local'] = dst
            it['download'] = 'cached'
            continue
        if 'douyin' in url:
            ok = FETCH.from_douyin(url, dst)
        elif url.endswith(('.mp4', '.mov')):
            ok = FETCH._download(url, dst)
        else:
            ok = False
        if ok:
            it['download'] = 'ok'
            it['local'] = dst
        else:
            it['download'] = 'fail' if 'douyin' in url else 'skip_platform'
    json.dump(data, open(os.path.join(HERE, 'longtail-set.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    ok = sum(1 for it in data['items'] if it.get('local'))
    print(json.dumps({'total': len(data['items']), 'downloaded': ok}, ensure_ascii=False))


if __name__ == '__main__':
    main()