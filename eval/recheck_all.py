# -*- coding: utf-8 -*-
"""全量重放体检：用当前规则把之前所有跑过的数据集重跑一遍，看有没有问题。

关心三件事：
  1. 判定数量有没有暴涨（误报风险）；
  2. 有没有「有→无」的丢失（召回风险）；
  3. 有金标的数据集 P/R 有没有变化。
"""
import glob, json, os, sys
sys.path.insert(0, 'eval'); sys.stdout.reconfigure(encoding='utf-8')
import metrics as M, replay_rules as RR, violations as VIO

def load_any(path):
    if os.path.isdir(path):
        p = os.path.join(path, 'results.jsonl')
        if not os.path.exists(p):
            for f in sorted(os.listdir(path)):
                if f.endswith('.json'):
                    try:
                        d = json.load(open(os.path.join(path, f), encoding='utf-8'))
                    except Exception:
                        continue
                    if isinstance(d, list) and any(isinstance(x, dict) and 'answer' in x for x in d[:5]):
                        return {str(x['id']): x for x in M.ok_rows(d)}
            return {}
        path = p
    return {str(r['id']): r for r in M.ok_rows(M.load_rows(path))}

def gold_from(*paths):
    g = {}
    for p in paths:
        try:
            for k, v in M.load_gold(p).items():
                t = M._norm(v.get('title'))
                if t: g.setdefault(t, v)
        except Exception: pass
    return g

GOLD_5 = [os.path.expanduser('~/Downloads/car30金标-实时配置12帧-20261220-全填.xlsx'),
          os.path.expanduser('~/Downloads/留出集-30条-金标-20261220-全填.xlsx'),
          os.path.expanduser('~/Downloads/留出集2-40条-金标-20261220-全填.xlsx'),
          os.path.expanduser('~/Downloads/留出集3-40条-金标-20261221-全填.xlsx'),
          os.path.expanduser('~/Downloads/留出集4-32条-金标-20261221-全填.xlsx'),
          os.path.expanduser('~/Downloads/第五批-21条-金标-20261221-全填.xlsx')]

def score_gold(rows, gold, fixes=None):
    tp=fp=fn=tn=0
    for cid, r in rows.items():
        g = gold.get(M._norm(r.get('title'))) or {}
        has = str(g.get('has') or '').strip()
        if fixes and cid in fixes:
            f = fixes[cid]
            has = f.get('has') or ''
        if has not in ('有','无'): continue
        types = VIO.types(M.parse_answer(r.get('answer') or ''))
        if has == '有':
            if types: tp += 1
            else: fn += 1
        else:
            if types: fp += 1
            else: tn += 1
    P = round(100.0*tp/(tp+fp),1) if tp+fp else None
    R = round(100.0*tp/(tp+fn),1) if tp+fn else None
    return tp, fp, fn, tn, P, R

def main():
    fixes = {}
    try:
        fixes = json.load(open('金标修正-20261221.json', encoding='utf-8')).get('cases') or {}
    except Exception: pass
    gold5 = gold_from(*GOLD_5, '第五批-新增13条-金标-20261221.xlsx')
    sets = [
        ('car30（20 条）', 'car30_final'),
        ('留出集1（30 条）', 'heldout'),
        ('留出集2（40 条）', 'heldout2'),
        ('留出集3（40 条）', 'heldout3'),
        ('留出集4（32 条）', 'heldout4_merged'),
        ('第五批抖音21', 'b5run_all'),
        ('第五批新增13', 'b5xrun'),
        ('34 条真实内容（real42）', 'real42'),
    ]
    L = ['# 全量重放体检（当前规则 vs 当时落盘）', '',
         '> 用现在的规则层重抽所有存量答案，看判定数量、沉默、金标 P/R 有没有异常变化。', '',
         '| 数据集 | 条数 | 判有(旧→新) | 沉默(旧→新) | 新增判定 | 丢失判定 | 金标 P(旧→新) | 金标 R(旧→新) |',
         '|---|---|---|---|---|---|---|---|']
    issues = []
    detail = []
    for name, run in sets:
        rows = load_any(os.path.join('eval', 'results', run)) if not os.path.isdir(run) else load_any(run)
        if not rows and os.path.isdir(run):
            rows = load_any(run)
        if not rows:
            issues.append('%s：没读到结果（跳过）' % name)
            continue
        old_j = new_j = 0
        old_s = new_s = 0
        added = lost = 0
        changes = []
        for cid, r in rows.items():
            ans = M.parse_answer(r.get('answer') or '')
            ot = r.get('violation_types') or []
            nt = VIO.types(ans)
            old_j += 1 if ot else 0
            new_j += 1 if nt else 0
            facts = ans.get('facts') or []
            wl = (ans.get('geometry') or {}).get('wheel_line') or []
            s = not facts and not wl
            old_s += 1 if s else 0
            new_s += 1 if s else 0
            if not ot and nt: added += 1
            if ot and not nt: lost += 1
            if sorted(ot) != sorted(nt):
                g = gold5.get(M._norm(r.get('title'))) or {}
                changes.append((cid, str(g.get('has') or '-'), '/'.join(ot) or '无', '/'.join(nt) or '无'))
        tp_old = fp_old = fn_old = 0
        tpA = fpA = fnA = 0
        # 旧口径 P/R（用落盘类型）
        def pr(use_new):
            tp=fp=fn=0
            for cid, r in rows.items():
                g = gold5.get(M._norm(r.get('title'))) or {}
                has = str(g.get('has') or '').strip()
                if cid in fixes:
                    has = fixes[cid].get('has') or ''
                if has not in ('有','无'): continue
                types = VIO.types(M.parse_answer(r.get('answer') or '')) if use_new else (r.get('violation_types') or [])
                if has == '有':
                    if types: tp += 1
                    else: fn += 1
                else:
                    if types: fp += 1
            P = round(100.0*tp/(tp+fp),1) if tp+fp else None
            R = round(100.0*tp/(tp+fn),1) if tp+fn else None
            return P, R
        P0, R0 = pr(False)
        P1, R1 = pr(True)
        L.append('| %s | %d | %d → %d | %d → %d | %d | %d | %s → %s | %s → %s |' % (
            name, len(rows), old_j, new_j, old_s, new_s, added, lost, P0, P1, R0, R1))
        if added > max(2, 0.1 * len(rows)):
            issues.append('%s：新增判定 %d 条（占 %.0f%%），要看是否误报' % (name, added, 100.0*added/len(rows)))
        if lost > 0:
            issues.append('%s：丢失判定 %d 条，要确认是不是把对的判没了' % (name, lost))
        if P0 and P1 and P1 < P0 - 10:
            issues.append('%s：精确率掉了 %.1f 个点' % (name, P0 - P1))
        detail.append((name, changes))
    # 证据集（无金标，只看判定/沉默）
    rows = {}
    for run in ('b5run_all','b5xrun','b3run','importrun','import123'):
        for cid, r in load_any(os.path.join('eval','results',run)).items():
            rows.setdefault(cid, r)
    old_j = sum(1 for r in rows.values() if r.get('violation_types'))
    new_j = 0
    for r in rows.values():
        if VIO.types(M.parse_answer(r.get('answer') or '')): new_j += 1
    L.append('| 证据集 205 行（无金标） | %d | %d → %d | - | - | - | - | - |' % (len(rows), old_j, new_j))
    L += ['', '## 判定发生变化的用例（按数据集）', '']
    for name, changes in detail:
        if not changes:
            continue
        L.append('**%s**（%d 条变化）' % (name, len(changes)))
        L.append('')
        L.append('| 用例 | 金标 | 旧判定 | 新判定 |')
        L.append('|---|---|---|---|')
        for cid, gh, o, nn in changes[:12]:
            L.append('| %s | %s | %s | %s |' % (cid, gh, o, nn))
        L.append('')
    L += ['## 发现的问题', '']
    if issues:
        for x in issues: L.append('- ' + x)
    else:
        L.append('- 无异常')
    md = chr(10).join(L)
    print(md)
    open('全量重放体检-20261221.md','w',encoding='utf-8').write(md + chr(10))
    print(chr(10) + '已写 全量重放体检-20261221.md')
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())