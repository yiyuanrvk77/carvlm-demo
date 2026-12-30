# -*- coding: utf-8 -*-
"""输出契约：平台线索必须归因、主体冲突必须弃权、否定式结论禁止。

这是“根治”的硬门槛层：validate 判错，repair 做确定性修补。
"""
from __future__ import annotations

import re

import claim_ledger as CL

ABSTAIN_WORDS = ('无法区分', '无法确认', '需人工', '需复核', '不能区分')


def split_sentences(text):
    return [x for x in re.split(r'(?<=[。；!?！？])', str(text or '')) if x.strip()]


def _claim_hit(sentence, claim):
    subs = [s for s in claim.get('subjects') or [] if s]
    if any(s in sentence for s in subs):
        if claim.get('violation') and any(v in sentence for v in CL.VIOLATION_VERBS):
            return True
        if not claim.get('violation') and len(claim.get('text') or '') >= 8:
            frag = claim['text'][:12]
            return frag in sentence
    return False


def _attributed(sentence):
    return any(k in sentence for k in ('平台线索', '平台称', '平台标注', '平台逐帧'))


def _negative_hits(text):
    t = str(text or '')
    return [w for w in CL.NEGATIVE if w in t]


def validate_contract(text, pack):
    claims = CL.build_claims(pack)
    conflicts = CL.conflicts(claims)
    sent = split_sentences(text)
    errors, warnings = [], []
    clue_as_fact = 0
    for c in claims:
        if c['source_type'] != 'platform_clue' or c['grounded']:
            continue
        for s in sent:
            if _claim_hit(s, c) and not _attributed(s):
                clue_as_fact += 1
                break
    if clue_as_fact:
        errors.append('platform_clue_as_fact:%d' % clue_as_fact)
    neg = _negative_hits(text)
    if neg:
        errors.append('negative_conclusion:' + ','.join(neg[:4]))
    if conflicts and not any(w in str(text or '') for w in ABSTAIN_WORDS):
        errors.append('subject_conflict_unresolved:' + ','.join(sorted({c['type'] for c in conflicts})))
    unbound = 0
    for s in sent:
        if any(v in s for v in CL.VIOLATION_VERBS) and not re.search(r'帧\d+（|\d{1,3}\s*号车位|左侧|右侧|相邻|立柱', s):
            unbound += 1
    if unbound:
        warnings.append('subject_binding_missing:%d' % unbound)
    return {'errors': errors, 'warnings': warnings, 'claims': len(claims), 'conflicts': conflicts,
            'clue_as_fact': clue_as_fact, 'unbound': unbound}


def repair_contract(text, pack):
    notes = {}
    out = str(text or '')
    claims = CL.build_claims(pack)
    # 1) 未归因的平台线索句：整句加“平台线索称”
    fixed = 0
    parts = split_sentences(out)
    new_parts = []
    for s in parts:
        hit = None
        for c in claims:
            if c['source_type'] != 'platform_clue' or c['grounded']:
                continue
            if _claim_hit(s, c) or (len(c['text']) >= 10 and c['text'][:10] in s):
                hit = c
                break
        if hit and not _attributed(s):
            s = '平台线索称：' + s.lstrip()
            fixed += 1
        new_parts.append(s)
    if fixed:
        notes['clue_attributed'] = fixed
    out = ''.join(new_parts)
    # 2) 主体冲突：追加弃权句
    conflicts = CL.conflicts(claims)
    if conflicts and not any(w in out for w in ABSTAIN_WORDS):
        base = out.rstrip()
        if base and base[-1] not in '。！？；':
            base += '。'
        kinds = {c['type'] for c in conflicts}
        if 'inside_vs_crossing' in kinds:
            msg = '平台线索与画面观察对同一车辆的车位状态判断不一致（跨位/未跨位），无法确认，需人工看视频。'
        else:
            msg = '平台线索把同类违规指向多台车辆，且缺少车位号绑定，无法区分具体主体，需人工看视频。'
        out = base + msg
        notes['conflict_abstained'] = [c['type'] for c in conflicts]
    # 3) 否定式结论改写
    repl = 0
    for w in CL.NEGATIVE:
        if w in out:
            out = out.replace(w + '车位标线', '无法确认是否超出车位标线')
            out = out.replace(w, '未见可确认的事实')
            repl += 1
    if repl:
        notes['negative_rewritten'] = repl
    return out, notes