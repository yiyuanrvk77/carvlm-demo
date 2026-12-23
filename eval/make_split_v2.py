# -*- coding: utf-8 -*-
"""生成回归集 v2：把标注裁决修正叠进金标，并重算基线。

v1 保持不动（存档）；v2 才是今后评测口径。
"""
import hashlib, json, os, sys, time
sys.path.insert(0, 'eval'); sys.stdout.reconfigure(encoding='utf-8')
import metrics as M, replay_rules as RR, violations as VIO
v1 = json.load(open('回归集-20261221.json', encoding='utf-8'))
fixes = (json.load(open('金标修正-20261221.json', encoding='utf-8')) or {}).get('cases') or {}
down = set()
_dp = '下架清单-20261221.json'
if os.path.exists(_dp):
    down = set(json.load(open(_dp, encoding='utf-8')).get('ids') or [])
cases = [dict(c) for c in v1['cases'] if str(c['id']) not in down]
n = 0
for c in cases:
    f = fixes.get(str(c['id']))
    if f:
        c['gold_has'] = f.get('has') or ''
        c['gold_type'] = f.get('type') or ''
        c['gold_source'] = f.get('source')
        n += 1
rows = {}
for run in ('car30_final','heldout','heldout2','heldout3','heldout4_merged','b5run_all','b5xrun'):
    try:
        for r in RR.load_run(run): rows.setdefault(str(r['id']), r)
    except Exception: pass
def metrics_of(pool):
    sub = [c for c in cases if c['pool'] == pool]
    tp=fp=fn=tn=typed=ok=silent=judged=labeled=0
    for c in sub:
        r = rows.get(str(c['id']))
        ans = M.parse_answer((r or {}).get('answer') or '') if r else {}
        types = VIO.types(ans)
        judged += 1 if types else 0
        facts = ans.get('facts') or []; wl = (ans.get('geometry') or {}).get('wheel_line') or []
        silent += 1 if (not facts and not wl) else 0
        has = c['gold_has']
        if has not in ('有','无'): continue
        labeled += 1
        if has == '有':
            if types:
                tp += 1
                if c.get('gold_type'):
                    typed += 1; ok += 1 if M.type_hit(c['gold_type'], types, True) else 0
            else: fn += 1
        else:
            if types: fp += 1
            else: tn += 1
    pos, pred = tp+fn, tp+fp
    return {'n': len(sub), 'labeled': labeled, 'judged': judged, 'silent': silent,
            'tp': tp, 'fp': fp, 'fn': fn, 'tn': tn, 'type_ok': ok, 'typed': typed,
            'P': round(100.0*tp/pred,1) if pred else None, 'R': round(100.0*tp/pos,1) if pos else None,
            'type_acc': round(100.0*ok/typed,1) if typed else None}
v2 = {'created_at': time.strftime('%Y-%m-%d %H:%M:%S'),
      'note': 'v2：叠加标注裁决修正的金标（%d 条），剔除平台已下架 %d 条。v1 存档不动；以后评测用 v2。' % (n, len(down)),
      'pools': {p: metrics_of(p) for p in ('开发池','测试池')},
      'cases': cases, 'supersedes': v1.get('sha256'), 'gold_fix_count': n}
blob = json.dumps(v2, ensure_ascii=False, sort_keys=True).encode()
v2['sha256'] = hashlib.sha256(blob).hexdigest()[:16]
json.dump(v2, open('回归集-20261221-v2.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
L = ['# 跨批次回归集 v2（2026-12-21）', '',
     '> v1 存档不动；v2 把已标注裁决叠进金标（本版覆盖 %d 条），并重算基线。' % n,
     '> 指纹 `%s`，supersedes `%s`。' % (v2['sha256'], v1.get('sha256')), '',
     '| 池 | 条数 | 有标注 | 沉默 | TP | FP | FN | TN | P | R | 类型(严) |',
     '|---|---|---|---|---|---|---|---|---|---|---|']
for pool in ('开发池','测试池'):
    s = v2['pools'][pool]
    L.append('| %s | %d | %d | %d | %d | %d | %d | %d | %s | %s | %d/%d |' % (
        pool, s['n'], s['labeled'], s['silent'], s['tp'], s['fp'], s['fn'], s['tn'],
        '-' if s['P'] is None else '%.1f%%' % s['P'], '-' if s['R'] is None else '%.1f%%' % s['R'],
        s['type_ok'], s['typed']))
open('回归集-20261221-v2.md','w',encoding='utf-8').write(chr(10).join(L)+chr(10))
print('v2 已生成，叠加 %d 条' % n)
for pool in ('开发池','测试池'):
    s = v2['pools'][pool]
    print('  %s: %d 条/有标注 %d → TP%d FP%d FN%d P %s R %s' % (pool, s['n'], s['labeled'], s['tp'], s['fp'], s['fn'], s['P'], s['R']))