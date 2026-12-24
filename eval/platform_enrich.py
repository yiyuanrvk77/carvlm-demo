# -*- coding: utf-8 -*-
"""平台白给原料的接入层：scenes 分段 / ASR 带时间戳 / event_timeline / violations.subject。

设计原则（避免泄露）：
  · ASR 是音频转录，和 OCR 同级，可以进判定提示词（标 source=asr）；
  · scenes.frame_range 只用来**切镜头选帧**，不把 scenes 的文字描述喂给模型；
  · analysis.violations / facts 是平台自己的结论，**绝不进提示词**，否则等于把答案抄给模型；
  · violations.subject 只用于事后事件绑定（schema v2），不参与判定。
"""
from __future__ import annotations

import json, os, urllib.request

MAAS = 'https://maas.zhiruicx.com'
UA = {'User-Agent': 'Mozilla/5.0'}


def _result(task_url: str, ak: str) -> dict:
    tid = task_url.rstrip('/').split('/')[-1]
    req = urllib.request.Request(MAAS + '/api/v1/tasks/' + tid,
                                 headers={'Authorization': 'Bearer ' + ak, **UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())['data']['result']


def _analysis(res: dict) -> dict:
    a = res.get('analysis')
    if isinstance(a, str):
        try:
            return json.loads(a)
        except Exception:
            return {}
    return a or {}


def evidence(task_url: str, ak: str) -> dict:
    """只取可以安全进提示词的部分：ASR 文本 + 镜头分段。"""
    res = _result(task_url, ak)
    an = _analysis(res)
    segs = res.get('asr_segments') or []
    asr_lines = []
    for s in segs:
        if not isinstance(s, dict):
            continue
        t = str(s.get('text') or '').strip()
        if not t:
            continue
        asr_lines.append('[%.1fs] %s' % (float(s.get('start_ms') or 0) / 1000.0, t))
    asr_text = '\n'.join(asr_lines) or (res.get('asr_full_text') or '').strip()
    shots = []
    for sc in (an.get('scenes') or []):
        if not isinstance(sc, dict):
            continue
        fr = sc.get('frame_range')
        if isinstance(fr, list) and len(fr) >= 1:
            shots.append({'start_ms': sc.get('start_ms'), 'end_ms': sc.get('end_ms'),
                          'frame_range': fr, 'title': None})
    return {'unit_type': res.get('unit_type'),
            'asr_text': asr_text,
            'asr_segments': len(segs),
            'shots': shots,
            'n_frames_platform': len(res.get('frames') or [])}


def judge_anchors(task_url: str, ak: str) -> dict:
    """只做事后绑定用：violations 的 subject 与时间点，绝不进提示词。"""
    res = _result(task_url, ak)
    an = _analysis(res)
    out = []
    for v in (an.get('violations') or []):
        if not isinstance(v, dict):
            continue
        out.append({'subject': v.get('subject'), 'type': v.get('type'),
                    'time_ms': v.get('time_ms'), 'frame_index': v.get('frame_index')})
    return {'violations': out, 'timeline': len(an.get('event_timeline') or [])}


if __name__ == '__main__':
    import sys
    ak = os.environ.get('MAAS_API_KEY', '')
    for cid in sys.argv[1:] or ['b5-93']:
        cache = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                           'eval', 'maas-detail-cache.json'), encoding='utf-8'))
        t = 'https://maas.zhiruicx.com/analyse-admin/tasks/' + cache[cid]['task_id']
        ev = evidence(t, ak)
        print(cid, json.dumps({k: (v if k != 'asr_text' else v[:120]) for k, v in ev.items()},
                              ensure_ascii=False))

def pick_shot_frames(shots, n_frames, budget, per_shot=2):
    """按平台 scenes.frame_range 选帧：每镜最多 per_shot 帧，总预算 budget。

    frame_range 是平台 frames 数组的 0-based 下标；返回升序去重下标列表。
    """
    if not shots or n_frames <= 0 or budget <= 0:
        return []
    ranges = []
    for sc in shots:
        fr = sc.get('frame_range') if isinstance(sc, dict) else None
        if not isinstance(fr, list) or not fr:
            continue
        try:
            lo = max(0, int(fr[0]))
            hi = min(n_frames - 1, int(fr[-1]))
        except Exception:
            continue
        if hi < lo:
            lo, hi = hi, lo
        ranges.append((lo, hi))
    if not ranges:
        return []
    picked = []
    for rng in ranges:
        if len(picked) >= budget:
            break
        picked.append(rng[0] + (rng[1] - rng[0]) // 2)
    if len(picked) < budget and per_shot > 1:
        for idx, rng in enumerate(ranges):
            if len(picked) >= budget:
                break
            extra = rng[0] if (idx % 2 == 0) else rng[1]
            if extra not in picked:
                picked.append(extra)
    return sorted(set(x for x in picked if 0 <= x < n_frames))[:budget]

