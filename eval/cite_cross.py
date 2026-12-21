# -*- coding: utf-8 -*-
"""跨模型复核引用：用另一个模型对同一批「帧 + 事实」再判一次，比对一致率。

复用 cite_check 已抽好的帧，不重新解码。
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import cite_check as C  # noqa: E402
from model import call as model_call  # noqa: E402

BASE = os.path.dirname(os.path.abspath(__file__))


def frames_of(cid):
    d = os.path.join(BASE, 'results', 'cite', cid, 'h')
    if not os.path.isdir(d):
        return {}
    files = sorted(f for f in os.listdir(d) if f.endswith('.jpg'))
    return {i + 1: os.path.join(d, f) for i, f in enumerate(files)}


def main():
    model = sys.argv[1] if len(sys.argv) > 1 else 'deepseek-v4-flash'
    tag = sys.argv[2] if len(sys.argv) > 2 else model
    base_rows = json.load(open(os.path.join(BASE, 'results', 'cite', 'result.json'), encoding='utf-8'))
    results = []
    for row in base_rows:
        cid = row['id']
        fb = frames_of(cid)
        if not fb:
            continue
        # 从 v0.7 结果里取事实，与基线一致
        src = None
        for l in open(os.path.join(BASE, 'results', 'video9', 'results.jsonl'), encoding='utf-8'):
            r = json.loads(l)
            if r['id'] == cid:
                src = r; break
        if not src:
            continue
        txt = src.get('answer') or ''
        try:
            j = json.loads(txt[txt.index('{'): txt.rindex('}') + 1])
        except Exception:
            continue
        facts = [f for f in (j.get('facts') or []) if (f.get('quote') or '').strip()]
        if not facts:
            continue
        msgs, used = C.build(fb, facts)
        verdicts = {}
        for attempt in range(2):
            try:
                res = model_call(msgs, model=model, api_key=os.environ.get('ARK_API_KEY', ''),
                                 base_url=os.environ.get('ARK_BASE_URL', 'https://maas.zhiruicx.com/token/v1'))
                t = res.get('text') or ''
                verdicts = json.loads(t[t.index('{'): t.rindex('}') + 1])
                break
            except Exception as e:
                # 有的模型会先讲一段话，追问一次只要 JSON
                msgs = msgs + [{'role': 'user', 'content': '只输出 JSON，不要任何解释，格式如 {"1":"support"}'}]
                if attempt == 1:
                    print('fail', cid, str(e)[:60])
        results.append({'id': cid, 'base': row.get('verdicts') or {}, 'new': verdicts, 'tokens': res.get('total_tokens') if verdicts else 0})
        print('%-8s base=%s  %s=%s' % (cid, row.get('verdicts'), model, verdicts))
    json.dump(results, open(os.path.join(BASE, 'results', 'cite', 'cross-%s.json' % tag), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    same = total = 0
    for r in results:
        for k, v in r['new'].items():
            total += 1
            if r['base'].get(k) == v:
                same += 1
    print('agreement %d/%d' % (same, total))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()