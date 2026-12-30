# -*- coding: utf-8 -*-
"""捷途案（all-114 / jetour-01）三方差：MaaS 原分析 vs v1.8 摘要 vs v1.9 摘要。

证据 = 3 帧 + OCR + 平台逐帧卡（从任务页截图转录）；两个 v11 版本用同一份证据、同一个模型，只换提示词。
输出：捷途案-1.8-1.9-MaaS对比-20261230.md
"""
from __future__ import annotations

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import claim_gate as CG  # noqa: E402
import prompts_v18_snapshot as P18  # noqa: E402
import prompts as P19  # noqa: E402
import summary_postprocess as SP  # noqa: E402
from model import call as model_call, data_url  # noqa: E402

KEY = os.environ.get('ARK_API_KEY', '')
FRAMES_DIR = os.path.join(HERE, 'results', 'jetour', 'frames', 'jetour-01')

MAAS_A = ('疑似理想 L 系列 SUV 在 208、209 相邻车位斜向停放，跨压两个车位……右侧相容的黑色捷途（JETOUR）SUV 斜向跨压车位白色分割标线，未完全停入单个泊位。')

PACK = '''【帧清单】
- 帧1（0.00s）
- 帧2（0.00s）
- 帧3（0.00s）

【v11 时序证据包】
统计：3 帧；carocr 3 条；平台逐帧卡 4 条。

时间线事实：
- 帧1（0.00s）[平台线索]：室内地下停车场，环氧地坪，地面施划白色停车标线与导向箭头，无黄色中心隔离线，场内多根防撞警示条混凝土立柱，天花板布消防管道与照明灯管；画面右侧停放一辆黑色 JETOUR 方盒子造型 SUV，车身停在单个车位标线范围内，车头下方车牌被蓝色遮挡物覆盖、号码不可辨识。
- 帧2（0.00s）[平台线索]：停车场 13 号车位分区；画面中央黑色捷途 SUV 横跨两个相邻车位，左侧车位部分区域与右侧车位全部区域均被其占据，车头下方车牌被模糊遮挡；画面右侧相邻车位内停放白色 SUV，完整停在车位标线范围内。
- 帧2（0.00s）[平台线索]：画面左侧有黑色理想品牌 SUV，斜停并占用两个相邻车位，车身跨在两个白色边界线上；右侧黑色捷途 SUV 车身压在车位白色边界线。
- 帧3（0.00s）[平台线索]：前挡近镜头处黑色理想 SUV 车头朝向画面左前方，车身倾斜停放，左半部分位于地面喷涂编号 209 的车位区域，右半部分超出车位标线、侵入相邻空置车位空间；相邻车位另停一辆黑色 SUV，完整停靠在标注 208 的车位内。
- 帧3（0.00s）[平台线索]：画面中三辆车的绿色新能源车牌均被遮挡，均未按车位标线规范停放；立柱遮挡半段车身。
- OCR [帧1]：13 JETOUR / JETOUR 13 / 208（像素 OCR，可能有错字）。

平台线索（只能写成“平台线索称”，不得当结论）：
- 平台逐帧卡把上述行为标为“道路交通类/公共文明与失德类｜违规｜高”，并写“黑色理想品牌 SUV”“黑色捷途 SUV”。
- 平台未提供结构化轮位-标线关系，禁止自动给出违停/合规结论。

证据缺口：车位编号仅 OCR 部分可读（13/208/209）；两辆黑色 SUV 的车位归属需靠车位号与立柱位置绑定。'''.strip()

PACK_DICT = {
    'timeline': [
        {'frame': 1, 'time_s': 0.0, 'source': 'platform_scene', 'text': '室内地下停车场，黑色 JETOUR SUV 停在单个车位内，车牌被遮挡' },
        {'frame': 2, 'time_s': 0.0, 'source': 'platform_scene', 'text': '黑色捷途 SUV 横跨两个相邻车位；黑色理想 SUV 斜停占用两个相邻车位' },
        {'frame': 3, 'time_s': 0.0, 'source': 'platform_scene', 'text': '黑色理想 SUV 左半在 209 号车位、右半越出车位线；另一辆黑色 SUV 停在 208 号车位；三辆绿牌被遮挡' },
        {'frame': 1, 'time_s': 0.0, 'source': 'carocr', 'text': '13 JETOUR 208' },
    ],
    'engineering': {'frame_refs': [{'frame_index': i, 'time_s': 0.0} for i in (1, 2, 3)]},
    'brand_candidates': [
        {'brands': ['JETOUR'], 'status': 'suspected', 'evidence': 'OCR 帧1' },
        {'brands': ['理想'], 'status': 'suspected', 'evidence': '平台线索' },
    ],
    'required_terms': ['停车场', '车位线', '车牌', '理想', 'JETOUR'],
}


def frames():
    out = []
    for i in (0, 1, 2):
        p = os.path.join(FRAMES_DIR, 'm_%02d.jpg' % i)
        if os.path.exists(p):
            out.append((i + 1, 0.0, data_url(p, 0)))
    return out


def parse(text):
    raw = (text or '').strip()
    if raw.startswith('```'):
        raw = raw.strip('`')
        if raw.lower().startswith('json'):
            raw = raw[4:].lstrip()
    i = raw.find('{')
    if i < 0:
        return {}
    try:
        obj, _ = json.JSONDecoder().raw_decode(raw[i:])
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def run(prompts_mod, label):
    msgs = prompts_mod.build_v11_summary_messages(frames(), PACK, MAAS_A)
    r = model_call(msgs, model='doubao-seed-2-1-lite', api_key=KEY, base_url='https://maas.zhiruiricx.com/token/v1'.replace('zhiruiricx', 'zhiruicx'), thinking_disabled=True, max_tokens=5000)
    ans = parse(r.get('text') or '')
    text = str(ans.get('human_summary') or '').strip()
    return {'label': label, 'text': text, 'tokens': r.get('total_tokens'), 'raw': ans}


def flags(text):
    t = str(text or '')
    jet_claim = bool(re.search(r'(捷途|JETOUR)[^。；]{0,30}(横跨|跨压|压在|占据|占用|跨过)', t))
    attributed = bool(re.search(r'(平台线索称|平台逐帧卡|平台线索)[^。；]{0,60}(捷途|JETOUR)[^。；]{0,30}(横跨|跨压|压在|占据|占用)', t))
    viol_sents = [x for x in re.split(r'[。；]', t) if '违规' in x]
    viol_unattributed = [x for x in viol_sents if not any(k in x for k in ('平台线索', '平台逐帧', '平台标注', '平台称'))]
    return {
        'chars': len(t),
        'refs': len(re.findall(r'帧\d+（\d+(?:\.\d+)?s）', t)),
        'jets': ('捷途' in t or 'JETOUR' in t),
        'jet_claim': jet_claim,
        'jet_attributed': attributed,
        'ideal': ('理想' in t),
        'slot_no': bool(re.search(r'(13|208|209)', t)),
        'negative': any(x in t for x in ('未超出', '未违规', '无违规', '不构成', '未占用')),
        'brand_hedge': ('理想' in t and any(x in t for x in ('未经确认', '未经视觉确认', '无法确认', '不可辨识', '疑似'))),
        'violation_word': ('违规' in t),
        'violation_unattributed': viol_unattributed,
    }


def main():
    if not KEY:
        print('缺少 ARK_API_KEY', file=sys.stderr)
        return 2
    v18 = run(P18, 'v1.8')
    v19 = P19
    v19r = run(v19, 'v1.9')
    post, notes = SP.apply_postprocess(v19r['text'], PACK_DICT)
    v19r['text_raw'] = v19r['text']
    v19r['text'] = post
    v19r['post'] = notes
    v18['text_raw'] = v18['text']
    v18['text'], v18['contract'] = CG.repair_contract(v18['text_raw'], PACK_DICT)
    v19r['contract'] = v19r.get('post') or {}
    rows = [('MaaS 原分析 A', MAAS_A), ('v1.8 摘要（含契约修补）', v18['text']), ('v1.9 摘要（含后处理+契约修补）', v19r['text'])]
    f18, f19 = flags(v18['text']), flags(v19r['text'])
    md = ['# 捷途案（all-114 / jetour-01）三方对比：MaaS vs v1.8 vs v1.9', '',
          '> 证据：3 帧 + OCR（13 JETOUR 208）+ 平台逐帧卡（任务页截图转录）。v1.8/v1.9 用同一份证据、同一模型（doubao-seed-2-1-lite），只换提示词；v1.9 额外跑生成后处理。平台逐帧卡不是金标，MaaS 原分析 A 来自 20261219 报告引用。', '',
          '## 三方原文', '', '| 版本 | 摘要 |', '|---|---|']
    for name, text in rows:
        md.append('| %s | %s |' % (name, text.replace('|', '/').replace('\n', ' ')))
    md += ['', '## 差异点（人工判断：理想跨 208/209 是真；捷途“跨线”是平台误报）', '',
           '| 维度 | MaaS A | v1.8 | v1.9 |', '|---|---|---|---|',
           '| 字数 | %d | %d | %d |' % (len(MAAS_A), f18['chars'], f19['chars']),
           '| 合法帧引用 | 0（平台卡无统一帧号） | %d | %d |' % (f18['refs'], f19['refs']),
           '| 写捷途 | 是（判跨线） | %s | %s |' % ('是' if f18['jets'] else '否', '是' if f19['jets'] else '否'),
           '| 把“捷途跨位”写成事实 | **是（误报）** | %s | %s |' % ('是' if f18['jet_claim'] else '否', '是' if f19['jet_claim'] else '否'),
           '| 该句是否归因为平台线索 | — | %s | %s |' % ('是' if f18['jet_attributed'] else '否（写成事实）', '是' if f19['jet_attributed'] else '否（写成事实）'),
           '| 写理想/208/209 | 是 | %s | %s |' % ('是' if (f18['ideal'] and f18['slot_no']) else '否', '是' if (f19['ideal'] and f19['slot_no']) else '否'),
           '| 否定式结论（未超出/未违规…） | 无 | %s | %s |' % ('有' if f18['negative'] else '无', '有' if f19['negative'] else '无'),
           '| 理想品牌是否带疑似/未经确认 | 未带（写成理想 L 系列） | %s | %s |' % ('是' if f18['brand_hedge'] else '否', '是' if f19['brand_hedge'] else '否'),
           '| 出现“违规”字面 | 有 | %s | %s |' % ('有' if f18['violation_word'] else '无', '有' if f19['violation_word'] else '无'),
           '| “违规”是否都归因平台 | — | %s | %s |' % ('是' if not f18['violation_unattributed'] else '否: ' + '；'.join(x[:20] for x in f18['violation_unattributed']), '是' if not f19['violation_unattributed'] else '否: ' + '；'.join(x[:20] for x in f19['violation_unattributed'])),
           '', '## 判读', '',
           '- **MaaS A 的硬伤是主体绑定**：把“捷途跨线”也判了违规，而人工判断捷途没有这个行为；但它对“理想跨 208/209”是对的。',
           '- **v1.8**：%s' % ('把平台“捷途跨位”写成事实，和 MaaS 同款误报' if f18['jet_claim'] else '没有把捷途跨位写成事实'),
           '- **v1.9**：%s' % ('同样把“捷途跨位”写成事实，v1.9 规则没兜住' if f19['jet_claim'] else '没有把捷途跨位写成事实'), '  '
           '  字数 %d、引用 %d；后处理记录：%s' % (f19['chars'], f19['refs'], json.dumps(notes, ensure_ascii=False)),
           '- 两版共同问题：%s' % ('仍有否定式结论（未超出/未违规），这是 20261219 复盘就点过的老毛病' if (f18['negative'] or f19['negative']) else '没有出现否定式结论'),
           '- 车位编号（13/208/209）是本案唯一能稳定绑定主体的锚点；谁写了编号，谁才有机会把理想和捷途分开。',
           '', '> 这是一次单案对照，不是统计结论；v1.8/v1.9 用的是重建证据包（3 帧+OCR+平台卡转录），不是 45 条正式链路。']
    out = os.path.join(ROOT, '捷途案-1.8-1.9-MaaS对比-20261230.md')
    open(out, 'w', encoding='utf-8').write('\n'.join(md) + '\n')
    json.dump({'maas_a': MAAS_A, 'v18': v18, 'v19': v19r, 'flags': {'v18': f18, 'v19': f19}}, open(os.path.join(ROOT, '捷途案-1.8-1.9-MaaS对比-20261230.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(json.dumps({'v18': f18, 'v19': f19, 'v18_tokens': v18['tokens'], 'v19_tokens': v19r['tokens'], 'post': notes, 'out': out}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())