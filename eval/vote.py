# -*- coding: utf-8 -*-
"""多跑多数票：对“是否有违规”与“违规类型”做多数（不是对 wheel_line 的精确 key 投票）。

背景：同提示词、同数据三跑会有 6/10 翻转（召回 40%–80%），单跑指标不可信。
多数票只解决“稳定性指标怎么报”，不解决“模型本身不确定”。
"""
from __future__ import annotations

from collections import Counter


def merge(answers):
    """answers: 每次跑解析后的 answer dict。

    返回 (first, stat)：first 是并集后最稳的一份（几何按票数补进去），
    stat 记录每次的判定，便于复核。
    """
    n = len(answers)
    need = n // 2 + 1
    per = []
    for a in answers:
        rt = (a or {}).get("_violation_types") or []
        per.append(list(rt))

    cnt = Counter()
    for ts in per:
        for t in set(ts):
            cnt[t] += 1
    keep = [t for t, c in cnt.items() if c >= need]

    any_votes = sum(1 for ts in per if ts)
    has_violation = yes = any_votes >= need

    # 以并列最多证据的那次为底本（类型命中 keep 最多 → 同票时取证据帧多的）
    best = max(range(n), key=lambda i: (len([t for t in per[i] if t in keep]),
                                         len((answers[i].get('geometry') or {}).get('wheel_line') or [])))
    first = dict(answers[best])
    first["_violation_types"] = keep if keep else ([] if yes else [])

    stat = {"runs": n, "need": need, "types_per_run": per,
            "type_votes": {t: cnt[t] for t in sorted(cnt)},
            "any_votes": any_votes, "has_violation": has_violation,
            "majority_types": keep, "base_run": best + 1}
    return first, stat


def apply(answers, extracted):
    """extracted: 每次跑 VIO.extract(answer) 的结果列表。

    返回 (majority_types, stat)。
    """
    n = len(extracted)
    need = n // 2 + 1
    per = [[x["type"] for x in e] for e in extracted]
    cnt = Counter()
    for ts in per:
        for t in set(ts):
            cnt[t] += 1
    keep = [t for t, c in cnt.items() if c >= need]
    yes = sum(1 for ts in per if ts) >= need
    return keep, {"runs": n, "need": need, "types_per_run": per,
                  "type_votes": {t: cnt[t] for t in sorted(cnt)},
                  "any_votes": sum(1 for ts in per if ts), "has_violation": yes,
                  "majority_types": keep}