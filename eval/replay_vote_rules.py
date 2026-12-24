# -*- coding: utf-8 -*-
"""用存量 answer 离线重放规则层，比「改规则前 / 改规则后」。"""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'eval'))
import violations as VIO, vote as VOTE

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(tag):
    p = os.path.join(ROOT, 'eval', tag, 'results.jsonl')
    if not os.path.exists(p):
        return []
    return [json.loads(l) for l in open(p, encoding='utf-8') if l.strip()]


def replay(row, strict):
    answers = row.get("run_answers_all") or []
    if not answers:
        return row.get("violation_types") or []
    ex = [VIO.extract(a, strict_segments=strict) for a in answers]
    keep, vstat = VOTE.apply(answers, ex)
    return keep if keep else ([] if vstat.get("has_violation") else [])


def main():
    gold = {r['id']: r for r in json.load(open(os.path.join(ROOT, '_merged37_v2.json'), encoding='utf-8'))}
    tags = ['results_ab15_vote_even', 'results_ab15_vote_adaptive',
            'results_fp_neg_even', 'results_fp_neg_adaptive',
            'results_vote_even', 'results_vote_adaptive',
            'results_ab15_even', 'results_ab15_adaptive',
            'results_v3_33_vote_even', 'results_v3_33_vote_adaptive',
            'results_quality14']
    report = {}
    for tag in tags:
        rows = load(tag)
        if not rows:
            continue
        stat = {"n": len(rows), "before_tp": 0, "after_tp": 0, "before_fp": 0, "after_fp": 0,
                "pos": 0, "neg": 0, "changed": []}
        for r in rows:
            g = gold.get(r["id"]) or {}
            act = str(g.get("人工行为类型") or "").strip()
            is_pos = act.startswith("有·")
            exp = act.split("·")[1] if is_pos else None
            before = r.get("violation_types") or []
            after = replay(r, bool((r.get("two_pass") or {}).get("groups") and len((r.get("two_pass") or {}).get("groups")) > 1))
            if is_pos:
                stat["pos"] += 1
                if exp in before: stat["before_tp"] += 1
                if exp in after: stat["after_tp"] += 1
            if act == "无":
                stat["neg"] += 1
                if before: stat["before_fp"] += 1
                if after: stat["after_fp"] += 1
            if sorted(before) != sorted(after):
                stat["changed"].append({"id": r["id"], "human": act, "before": before, "after": after})
        report[tag] = stat
    print(json.dumps(report, ensure_ascii=False, indent=1))
    out = os.path.join(ROOT, "_rule_replay_block_gate.json")
    json.dump(report, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("written", out)


if __name__ == '__main__':
    main()