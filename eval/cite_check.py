# -*- coding: utf-8 -*-
"""引用有效性核验。

分两层：
  结构层（免费、可机检）：帧号是否越界、违规类是否引用 ≥2 帧、quote 是否为空；
  语义层（一次模型调用）：把被引用的帧和对应的一句话事实一起送去，问「这段话能不能由这张图支撑」。

输出：结构有效率、支撑率（support/partial/none/unverifiable），写进报告。
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import frames as F  # noqa: E402
from model import call as model_call, data_url  # noqa: E402

SYSTEM = '你是证据核验员。只判断给定图片能否支撑给定说法，不补充任何图片里没有的信息。'

USER = '''下面是同一段视频的若干帧，以及 {k} 条「画面事实」。
每条事实都标了它引用的帧号。

请逐条判断：这条事实能不能由它引用的那些帧支撑？
只能选四档：
  support        —— 帧里能直接看到这个事实
  partial        —— 部分对，但有关键细节对不上（比如位置、数量、动作）
  none           —— 帧里看不到这个事实
  unverifiable   —— 帧太糊/被遮挡，无法判断

只输出 JSON：{{"1": "support", "2": "none"}}，键是条目序号。'''


def structural(facts, n_frames):
    issues = []
    for i, f in enumerate(facts, 1):
        fr = f.get('frames') or []
        if not fr:
            issues.append({'fact': i, 'issue': 'no_frames'})
            continue
        if any((not isinstance(x, int)) or x < 1 or x > n_frames for x in fr):
            issues.append({'fact': i, 'issue': 'frame_out_of_range', 'frames': fr})
        if f.get('type') not in (None, 'other') and len(fr) < 2:
            issues.append({'fact': i, 'issue': 'violation_needs_2_frames', 'frames': fr})
        if not (f.get('quote') or '').strip():
            issues.append({'fact': i, 'issue': 'empty_quote'})
    return issues


def build(frames_by_no, facts):
    used = []
    for f in facts:
        for n in f.get('frames') or []:
            if n in frames_by_no and n not in used:
                used.append(n)
    content = [{'type': 'text', 'text': USER.format(k=len(facts))}]
    listed = []
    for i, f in enumerate(facts, 1):
        included = [n for n in (f.get('frames') or []) if n in frames_by_no]
        listed.append('%d. （引用帧 %s）%s' % (i, ','.join(map(str, included)), f.get('quote', '')))
    content.append({'type': 'text', 'text': '事实清单：\n' + '\n'.join(listed)})
    for n in used:
        content.append({'type': 'text', 'text': '第 %d 帧：' % n})
        content.append({'type': 'image_url', 'image_url': {'url': data_url(frames_by_no[n])}})
    return [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': content}], used


def main():
    base = os.path.dirname(os.path.abspath(__file__))
    rows = [json.loads(l) for l in open(os.path.join(base, 'results', 'video9', 'results.jsonl'), encoding='utf-8')]
    cases = {c['id']: c for c in json.load(open(os.path.join(base, 'cases.json'), encoding='utf-8'))['cases']}
    out, tokens = [], 0
    for r in rows:
        if r.get('status') != 'ok':
            continue
        cid = r['id']
        txt = r.get('answer') or ''
        try:
            j = json.loads(txt[txt.index('{'): txt.rindex('}') + 1])
        except Exception:
            continue
        facts = [f for f in (j.get('facts') or []) if (f.get('quote') or '').strip()]
        vid = os.path.join(base, 'videos', cid + '.mp4')
        if not facts or not os.path.exists(vid):
            continue
        info = F.probe(vid)
        work = os.path.join(base, 'results', 'cite', cid)
        coarse = F.extract_coarse(vid, os.path.join(work, 'c'), 95, 1.0)
        picks = F.pick_peaks(coarse, F.frame_budget(info['duration_s']) or 8)
        hires = F.dedupe(F.extract_hires(vid, picks, os.path.join(work, 'h')), 0.8)
        frames_by_no = {i + 1: p for i, (t, p) in enumerate(hires)}
        issues = structural(facts, len(hires))
        msgs, used = build(frames_by_no, facts)
        try:
            res = model_call(msgs, api_key=os.environ.get('ARK_API_KEY', ''),
                             base_url=os.environ.get('ARK_BASE_URL', 'https://maas.zhiruicx.com/token/v1'))
            tokens += res.get('total_tokens') or 0
            t = res.get('text') or ''
            verdicts = json.loads(t[t.index('{'): t.rindex('}') + 1])
        except Exception as e:
            verdicts = {}
            print('verify fail', cid, str(e)[:60])
        out.append({'id': cid, 'facts': len(facts), 'issues': issues, 'verdicts': verdicts, 'tokens': res.get('total_tokens') if verdicts else 0})
        print('%-8s facts=%d structure_issues=%d verdicts=%s' % (cid, len(facts), len(issues), verdicts))
    json.dump(out, open(os.path.join(base, 'results', 'cite', 'result.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('total tokens', tokens)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()