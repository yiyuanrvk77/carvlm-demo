# -*- coding: utf-8 -*-
"""内容类型前置分流：先判这条内容该不该做违规分析。

背景：28 条标注里约 6 条是“提车/玩梗/宣传片”，模型却在里面找压线——不是看错，是根本不该看。
只在标题上判，一次调用约 200 tokens。
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from model import call  # noqa: E402

TYPES = ['违规曝光', '提车玩梗', '宣传广告', '日常吐槽', '其他']

SYSTEM = '你是内容分类器。只根据标题判断内容类型，不做任何内容评价。'

USER = '''标题：{title}

类别定义：
- 违规曝光：作者在曝光一辆具体车辆的违规行为（违停、别车、闯红灯、占位等），画面是证据
- 提车玩梗：提车、晒车、玩梗、配乐、段子，不针对具体违规
- 宣传广告：品牌宣传片、口碑稿、营销内容
- 日常吐槽：吐槽车主群体或某类现象，但没有具体车辆的违规画面
- 其他

只输出 JSON：{{"type": "类别名", "confidence": 0.0, "reason": "最多15字"}}'''


def classify(title, image_path=None, model='doubao-seed-2-1-lite', api_key='', base_url='https://maas.zhiruicx.com/token/v1'):
    if not (title or '').strip():
        return {'type': '其他', 'confidence': 0.0, 'reason': 'no_title'}
    content = USER.format(title=title[:200])
    if image_path:
        from model import data_url
        content = [{'type': 'text', 'text': content},
                   {'type': 'image_url', 'image_url': {'url': data_url(image_path)}}]
    msgs = [{'role': 'system', 'content': SYSTEM},
            {'role': 'user', 'content': content}]
    try:
        r = call(msgs, model=model, api_key=api_key or os.environ.get('ARK_API_KEY', ''),
                 base_url=base_url or os.environ.get('ARK_BASE_URL', 'https://maas.zhiruicx.com/token/v1'))
        t = r.get('text') or ''
        j = json.loads(t[t.index('{'):t.rindex('}') + 1])
        if j.get('type') not in TYPES:
            j['type'] = '其他'
        j['tokens'] = r.get('total_tokens')
        return j
    except Exception as e:
        return {'type': '其他', 'confidence': 0.0, 'reason': 'error:%s' % str(e)[:30]}


def main():
    import json as J
    meta = J.load(open(os.path.join(os.path.dirname(__file__), 'results', 'review30.json'), encoding='utf-8'))
    out = []
    for m in meta:
        r = classify(m['title'], m.get('img') or None)
        out.append({'id': m['id'], 'title': m['title'][:40], 'type': r.get('type'),
                    'conf': r.get('confidence'), 'reason': r.get('reason'), 'tokens': r.get('tokens')})
        print('%-9s %-6s %.2f  %s' % (m['id'], r.get('type'), r.get('confidence') or 0, (r.get('reason') or '')[:20]))
    J.dump(out, open(os.path.join(os.path.dirname(__file__), 'results', 'review30', 'types.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()