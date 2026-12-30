# -*- coding: utf-8 -*-
"""对 jetour 案做独立视觉观测：逐台车输出位置/车位号/压线关系，不做违规定性。"""
from __future__ import annotations

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from model import call, data_url  # noqa: E402

KEY = os.environ.get('ARK_API_KEY', '')
FRAMES = os.path.join(HERE, 'results', 'jetour', 'frames', 'jetour-01')

PROMPT = '''你是视觉观察员，不是审核员。只描述给定帧里肉眼可见的内容，不做违规判定。

这是同一段地下停车场视频的 3 帧（页面顺序，时间都标 0.0s）。画面里可能同时有多台黑色 SUV。
请**逐台**描述，不要合并；不确定写 unknown，不要用常识补全。

对每台车输出：
- appearance：外观（方盒子/溜背/贯穿尾灯等）
- position：相对位置（画面左/中/右、靠近哪根立柱、近镜头/远处、相邻哪个车位）
- slot_no：能读到的车位编号（如 13 / 208 / 209），没有写 unknown
- slot_relation：车身与白色车位线关系（inside=完整在单个车位内；on_line=压在线上；crossing=跨占两个车位；unknown）
- wheel_relation：能看到几个车轮？轮子与线的关系（线上/线内/线外/unknown）
- badge：车标/尾标文字（能读就写，例如 JETOUR；没有写 unknown）
- plate：车牌是否可见/可读（visible_readable / visible_masked / unknown）
- frames：依据的帧号（1-3）
- evidence：一句可见依据，不写结论

输出 JSON：{"subjects": [ ... ]}，只输出 JSON。'''


def main():
    if not KEY:
        print('缺少 ARK_API_KEY', file=sys.stderr)
        return 2
    frames = []
    for i in range(3):
        p = os.path.join(FRAMES, 'm_%02d.jpg' % i)
        if os.path.exists(p):
            frames.append((i + 1, 0.0, data_url(p, 0)))
    content = [{'type': 'text', 'text': PROMPT}]
    for _, _, url in frames:
        content.append({'type': 'image_url', 'image_url': {'url': url}})
    r = call([{'role': 'user', 'content': content}], model='doubao-seed-2-1-lite', api_key=KEY,
             base_url='https://maas.zhiruicx.com/token/v1', max_tokens=2000, thinking_disabled=True)
    text = (r.get('text') or '').strip()
    out = os.path.join(ROOT, '捷途案-独立观测-20261230.json')
    obj = {}
    start = text.find('{')
    if start >= 0:
        try:
            obj, _ = json.JSONDecoder().raw_decode(text[start:])
        except Exception:
            obj = {}
    json.dump({'model': 'doubao-seed-2-1-lite', 'raw': text, 'parsed': obj, 'tokens': r.get('total_tokens')},
              open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    for s in obj.get('subjects') or []:
        print(json.dumps(s, ensure_ascii=False))
    print('--- tokens', r.get('total_tokens'), 'out', out)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())