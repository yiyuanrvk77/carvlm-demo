# -*- coding: utf-8 -*-
"""标注进度与证据精度报告：每批标完跑一次，出「证据精度」而不是只有覆盖率。

口径：
  · 金标以你的裁决为准（decision=label 改金标，decision=unclear 排除，decision=gold 用原金标）
  · 行为召回 = 人工判「有行为」里，模型 facts 非空的比例
  · 车标：只统计「画面能认定品牌」的，区分模型认对/认错；看不清的算合理弃权

用法：
  python eval/label_progress.py
"""
from __future__ import annotations

import collections
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import metrics as M  # noqa: E402
import replay_rules as RR  # noqa: E402  （别用 R：main 里 R 是召回率）
import violations as VIO  # noqa: E402
import eval_policy as EP  # noqa: E402

TOTAL = os.path.join(ROOT, '证据召回-标注-总表-20261221.json')
SPLIT = os.path.join(ROOT, '回归集-20261221.json')


def load_gold():
    gold = {}
    for p in [os.path.expanduser('~/Downloads/第五批-21条-金标-20261221-全填.xlsx'),
              os.path.join(ROOT, '第五批-新增13条-金标-20261221.xlsx')]:
        try:
            for k, v in M.load_gold(p).items():
                t = M._norm(v.get('title'))
                if t:
                    gold.setdefault(t, v)
        except Exception:
            continue
    return gold


def main():
    labels = json.load(open(TOTAL, encoding='utf-8'))
    # 下架的不计入分母
    down = set()
    _dp = os.path.join(ROOT, '下架清单-20261221.json')
    if os.path.exists(_dp):
        try:
            down = set((json.load(open(_dp, encoding='utf-8')) or {}).get('ids') or [])
        except Exception:
            down = set()
    labels = {k: v for k, v in labels.items() if k not in down}
    split = json.load(open(SPLIT, encoding='utf-8'))
    title_of = {str(c['id']): c.get('title') or '' for c in split['cases']}
    gold = load_gold()
    rows = {}
    for run in ('b5run_all', 'b5xrun', 'b3run', 'importrun', 'import123'):
        try:
            for r in RR.load_run(run):
                rows.setdefault(str(r['id']), r)
        except Exception:
            continue
    tp = fp = fn = tn = 0
    brand_n = brand_ok = 0
    abstain_n = abstain_ok = 0
    act_pos = act_described = 0
    cite = collections.Counter()
    conflicts = 0
    decided = collections.Counter()
    fn_ids, fp_ids = [], []
    usable = 0
    metric_ids = []
    for cid in sorted(labels):
        v = labels[cid]
        g = gold.get(M._norm(title_of.get(cid, ''))) or {}
        gh = str(g.get('has') or '').strip()
        act = str(v.get('act') or '').strip()
        dec = str(v.get('decision') or '').strip()
        if dec:
            decided[dec] += 1
        if (act == '有' and gh == '无') or (act == '无' and gh == '有'):
            conflicts += 1
        r = rows.get(cid)
        ans = M.parse_answer((r or {}).get('answer') or '') if r else {}
        facts = [f for f in (ans.get('facts') or []) if isinstance(f, dict)]
        brand = str(((ans.get('subject') or {}).get('brand')) or 'unknown').strip().lower()
        truth = str(v.get('brand_truth') or '').strip()
        if truth in ('理想', '他牌'):
            brand_n += 1
            brand_ok += 1 if v.get('brand_ok') == '对' else 0
        elif truth in ('看不清', '遮挡或糊'):
            abstain_n += 1
            abstain_ok += 1 if v.get('brand_ok') == '对' else 0
        if act == '有':
            act_pos += 1
            act_described += 1 if facts else 0
        if v.get('cite'):
            cite[str(v['cite'])] += 1
        # 判定 P/R
        if dec == 'unclear':
            continue
        if dec == 'label' and act in ('有', '无'):
            has = act
        elif dec == 'gold':
            has = gh
        elif act in ('有', '无'):
            has = act
        else:
            continue
        if has not in ('有', '无'):
            continue
        usable += 1
        metric_ids.append(cid)
        types = VIO.types(ans) if ans else []
        sh = bool(types)
        if has == '有':
            if sh: tp += 1
            else: fn += 1; fn_ids.append(cid)
        else:
            if sh: fp += 1; fp_ids.append(cid)
            else: tn += 1
    # 10.3 断言：对外 P/R 不得拿单跑结果；当前规则重放也需要 3 跑记录作 provenance。
    vote_missing = EP.missing_vote_ids(rows, metric_ids)
    vote_ok = len(metric_ids) - len(vote_missing)
    try:
        EP.assert_three_run_majority(rows, metric_ids, context='判定 P/R')
    except EP.PolicyViolation as e:
        vote_error = str(e)
    else:
        vote_error = ''

    # 处置覆盖率：挂起率 / 自动处置率（分母=活跃用例，来自存量跑批）
    _all = {}
    for _run in ('b5run_all', 'b5xrun', 'b3run', 'importrun', 'import123'):
        try:
            for _r in RR.load_run(_run):
                _all.setdefault(str(_r['id']), _r)
        except Exception:
            continue
    _all = {k: v for k, v in _all.items() if k not in down}
    hold = 0
    reasons = collections.Counter()
    for _cid, _r in _all.items():
        _rv = _r.get('review') or {}
        _st = str(_r.get('status') or '')
        if _rv.get('uncertain') or _st in ('insufficient', 'not_applicable'):
            hold += 1
            for _x in (_rv.get('reasons') or ['status:' + _st]):
                reasons[_x] += 1
    n_all = len(_all) or 1
    n = len(labels)
    P = round(100.0 * tp / (tp + fp), 1) if tp + fp else None
    R = round(100.0 * tp / (tp + fn), 1) if tp + fn else None
    L = []
    L.append('# 标注进度与证据精度（2026-12-21）')
    L.append('')
    total_active = 182 - len(down) if down else 182
    L.append('- 已标 **%d/%d** 条（平台已下架 %d 条不计入）；其中可算 P/R 的 %d 条（看不清/记为不可判的已排除）' % (
        n, total_active, len(down), usable))
    L.append('- 与旧金标冲突 %d 条；裁决分布：%s' % (conflicts, '，'.join('%s %d' % kv for kv in decided.items())))
    L.append('- 模型跑次：%d/%d 条有 >=%d 跑多数票记录；缺失：%s' % (vote_ok, len(metric_ids), EP.MIN_RUNS, '，'.join(vote_missing) if vote_missing else '无'))
    if vote_error:
        L.append('- **口径阻断**：%s' % vote_error)
    L.append('')
    L.append('## 一、判定层（按你的裁决口径）')
    L.append('')
    L.append('| 指标 | 数值 |')
    L.append('|---|---|')
    L.append('| TP / FP / FN / TN | %d / %d / %d / %d |' % (tp, fp, fn, tn))
    L.append('| 精确率 | %s |' % ('-' if P is None else '%.1f%%' % P))
    L.append('| 召回率 | %s |' % ('-' if R is None else '%.1f%%' % R))
    if fn_ids:
        L.append('| 漏判 | %s |' % '，'.join(fn_ids))
    if fp_ids:
        L.append('| 过判 | %s |' % '，'.join(fp_ids))
    L.append('')
    L.append('## 二、处置覆盖率（上线口径要看的两个数）')
    L.append('')
    L.append('| 指标 | 数值 | 说明 |')
    L.append('|---|---|---|')
    L.append('| 挂起率 | %d/%d = %.1f%% | 证据不足/结构冲突 → 交人工 |' % (hold, n_all, 100.0 * hold / n_all))
    L.append('| 自动处置率 | %d/%d = %.1f%% | 不用人工就能出结论 |' % (n_all - hold, n_all, 100.0 * (n_all - hold) / n_all))
    if reasons:
        L.append('| 挂起原因 top | %s | |' % '，'.join('%s %d' % kv for kv in reasons.most_common(5)))
    L.append('')
    L.append('## 三、证据层（这才是有没有『有效信息』的答案）')
    L.append('')
    L.append('| 指标 | 数值 | 说明 |')
    L.append('|---|---|---|')
    if brand_n:
        L.append('| 车标：能认定时认对 | %d/%d = %.1f%% | 画面能看出品牌（理想/他牌）时模型认对的比例 |' % (brand_ok, brand_n, 100.0 * brand_ok / brand_n))
    if abstain_n:
        L.append('| 车标：看不清时合理弃权 | %d/%d = %.1f%% | 画面看不清/遮挡时模型写 unknown 的比例（越高越好）|' % (abstain_ok, abstain_n, 100.0 * abstain_ok / abstain_n))
    if act_pos:
        L.append('| 行为召回 | %d/%d = %.1f%% | 人工判「有行为」时，模型写出了 facts 的比例 |' % (act_described, act_pos, 100.0 * act_described / act_pos))
    if cite:
        L.append('| 可引用性 | %s | 对/部分/错分布 |' % '，'.join('%s %d' % (k, v) for k, v in sorted(cite.items())))
    L.append('')
    L.append('## 四、口径')
    L.append('')
    L.append('- 系统判定用现行规则层对存量答案重抽（不是当时的落盘类型）；P/R 当前属规则层诊断；对外发布须把同一冻结规则应用到三跑答案后再多数票；')
    L.append('- 单跑方差大（同配置两次跑判定差 12 条）：单跑结果不得当对外指标；')
    L.append('- 金标以裁决为准：label=改金标、gold=用旧金标、unclear=排除；')
    L.append('- 看不清默认算无违规（你上次的全局选择），逐条点「记为不可判」的优先排除。')
    md = chr(10).join(L)
    print(md)
    out = os.path.join(ROOT, '标注进度-20261221.md')
    open(out, 'w', encoding='utf-8').write(md + chr(10))
    print(chr(10) + '已写 ' + out)
    if vote_error:
        print('  ✗ ' + vote_error)
        return 2
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
