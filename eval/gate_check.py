# -*- coding: utf-8 -*-
"""开工门：把 10.3 的踩坑固化成断言（不靠人记）。

每次开跑 / 改策略前先跑：  python eval/gate_check.py
不通过 → exit 2（同 eval_split 的「测试池回退」信号）。

断言覆盖：
  1. 金标以人工裁决为准；unclear 必须清空；修复空壳金标漏网；
  2. 回归集 / 金标修正 / 下架清单 / 规则 / 测试池 分别有独立指纹；
  3. 下架 33 条不进分母；149 条活跃对照表完整且都有 MaaS 链接；
  4. 测试池只作防回退，污染样本和池指纹固定；
  5. 对外指标必须 >=3 跑多数票；
  6. 规则层冻结，召回只从证据层要；
  7. 摘要无条件输出，四槽位与人读/机读分离的策略在代码中存在；
  8. 同帧前置门区分「单图摘要」和「重复条复用摘要」。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import eval_policy as EP  # noqa: E402

LOCK = os.path.join(HERE, "开工门-锁定.json")
POLICY = os.path.join(HERE, "口径策略.json")
V2 = os.path.join(ROOT, "回归集-20261221-v2.json")
GOLD_FIX = os.path.join(ROOT, "金标修正-20261221.json")
DOWNS = os.path.join(ROOT, "下架清单-20261221.json")
TOTAL = os.path.join(ROOT, "证据召回-标注-总表-20261221.json")
COMPARE = os.path.join(ROOT, "前后对照表-20261222.html")
RULES = os.path.join(HERE, "violations.py")


def h(obj) -> str:
    if not isinstance(obj, str):
        obj = json.dumps(obj, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(obj.encode("utf-8")).hexdigest()[:16]


def load(p):
    return json.load(open(p, encoding="utf-8"))


def pool_snapshot(v2, name):
    rows = [c for c in v2["cases"] if c.get("pool") == name]
    return [[str(c.get("id")), str(c.get("gold_has") or ""), str(c.get("gold_type") or "")]
            for c in rows]


def current():
    v2 = load(V2)
    return {
        "v2_cases": h(v2["cases"]),
        "dev_pool": h(pool_snapshot(v2, "开发池")),
        "test_pool": h(pool_snapshot(v2, "测试池")),
        "gold_fix": h(load(GOLD_FIX)),
        "downs": h(load(DOWNS).get("ids") or []),
        "rules": h(open(RULES, encoding="utf-8").read()),
        "policy": h(load(POLICY)),
        "labeled": h(sorted(load(TOTAL).keys())),
        "n_labeled": len(load(TOTAL)),
    }


def compare_audit(bad):
    """检查 149 行全量对照表、唯一 id、每行 MaaS 链接。"""
    if not os.path.exists(COMPARE):
        bad.append("缺少 149 条前后对照表")
        return 0, 0
    text = open(COMPARE, encoding="utf-8").read()
    rows = re.findall(r"<tr\s+data-m=\"[^\"]*\">(.*?)</tr>", text, re.S)
    ids = []
    links = 0
    for row in rows:
        m = re.search(r"<td><b>([^<]+)</b></td>", row)
        if m:
            ids.append(m.group(1))
        if re.search(r"href=\"https://maas\.", row):
            links += 1
    if len(rows) != 149:
        bad.append("前后对照表应为 149 行，实际 %d 行" % len(rows))
    if len(set(ids)) != len(ids):
        bad.append("前后对照表存在重复用例 id")
    if links != len(rows):
        bad.append("MaaS 链接缺失：%d/%d 行有链接" % (links, len(rows)))
    down = set(load(DOWNS).get("ids") or [])
    leaked = sorted(set(ids) & down)
    if leaked:
        bad.append("下架用例仍在对照表：%s" % leaked[:5])
    return len(rows), links


def policy_audit(pol, bad):
    """把「不可再踩」的口径写成显式值；漂移即退出 2。"""
    need = {
        ("metrics", "min_runs"): 3,
        ("metrics", "aggregation"): "majority",
        ("metrics", "single_run_external_allowed"): False,
        ("regression", "test_pool_role"): "backstop_only",
        ("denominator", "collected"): 182,
        ("denominator", "down"): 33,
        ("denominator", "active"): 149,
        ("frames", "decision_mode"): "even",
        ("frames", "decision_frames"): 6,
        ("frames", "decision_forbid_mixed"): True,
        ("frames", "summary_frames_min"): 12,
        ("frames", "summary_frames_max"): 16,
        ("brand", "decision_rule"): "brand == target_brand and brand_evidence != unknown",
        ("brand", "non_ideal_decision"): "no_violation_conclusion",
        ("brand", "target_brand_configurable"): True,
        ("brand", "require_brand_evidence"): True,
        ("brand", "unknown_decision"): "no_violation_conclusion",
        ("brand", "target_brand_current"): "理想",
        ("brand", "target_brand_env"): "CARVLM_TARGET_BRAND",
        ("brand", "analysis_scope"): "all_brands",
        ("brand", "decision_scope"): "target_brand_configurable",
        ("brand", "summary_still_describes"): True,
        ("summary", "missing_text"): EP.SUMMARY_MISSING,
        ("summary", "unconditional_output"): True,
        ("same_frame", "static"): "single_image_summary",
        ("same_frame", "duplicate"): "reuse_summary",
        ("same_frame", "split_denominator"): True,
        ("rules", "frozen"): True,
        ("rules", "recall_channel"): "evidence_only",
    }
    for (sec, key), want in need.items():
        got = (pol.get(sec) or {}).get(key)
        if got != want:
            bad.append("策略漂移：%s.%s = %r，应为 %r" % (sec, key, got, want))
    slots = (pol.get("summary") or {}).get("required_slots") or []
    if slots != list(EP.SUMMARY_SLOTS):
        bad.append("摘要槽位漂移：%r != %r" % (slots, list(EP.SUMMARY_SLOTS)))


def main():
    init = "--init" in sys.argv
    cur = current()
    if init or not os.path.exists(LOCK):
        json.dump(cur, open(LOCK, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("已写入开工门锁定：" + json.dumps(cur, ensure_ascii=False))
        return 0
    lock = load(LOCK)
    pol = load(POLICY)
    bad = []
    for k, v in cur.items():
        if k == "n_labeled":
            continue
        if lock.get(k) != v:
            bad.append("%s 变了（锁定 %s → 当前 %s）" % (k, lock.get(k), v))

    # 1) 金标 == 人工裁决；空壳 has 不再漏
    v2 = load(V2)
    total = load(TOTAL)
    gf = load(GOLD_FIX).get("cases") or {}
    decisions = Counter(str(v.get("decision") or "").strip() for v in total.values())
    expected = pol["gold"]
    if len(total) != expected["expected_total_labeled"]:
        bad.append("已标数应为 %d，实际 %d" % (expected["expected_total_labeled"], len(total)))
    if decisions.get("label", 0) != expected["expected_manual_label"]:
        bad.append("人工改判数应为 %d，实际 %d" % (expected["expected_manual_label"], decisions.get("label", 0)))
    if decisions.get("unclear", 0) != expected["expected_unclear"]:
        bad.append("unclear 数应为 %d，实际 %d" % (expected["expected_unclear"], decisions.get("unclear", 0)))
    if len(gf) != expected["expected_fix_total"]:
        bad.append("金标修正应为 %d 条，实际 %d" % (expected["expected_fix_total"], len(gf)))
    for cid, lab in total.items():
        act = str(lab.get("act") or "").strip()
        typ = str(lab.get("act_type") or "").strip()
        dec = str(lab.get("decision") or "").strip()
        fix = gf.get(cid)
        if dec == "unclear":
            if not fix or str(fix.get("has") or "").strip():
                bad.append("%s：不可判但金标修正仍有 has=%r" % (cid, (fix or {}).get("has")))
        elif dec == "label" and act in ("有", "无"):
            if not fix:
                bad.append("%s：人工已裁决但金标修正缺失（空壳金标漏洞）" % cid)
            elif str(fix.get("has") or "").strip() != act:
                bad.append("%s：金标修正 has=%r ≠ 人工裁决 %r" % (cid, (fix or {}).get("has"), act))
            elif act == "有" and str(fix.get("type") or "").strip() != typ:
                bad.append("%s：金标类型 %r ≠ 人工裁决 %r" % (cid, (fix or {}).get("type"), typ))
    n_ok = 0
    for c in v2["cases"]:
        cid = str(c["id"])
        lab = total.get(cid) or {}
        if not lab:
            continue
        act = str(lab.get("act") or "").strip()
        dec = str(lab.get("decision") or "").strip()
        if dec == "unclear":
            if c.get("gold_has"):
                bad.append("%s：标了不可判但 v2 里还有金标 %r" % (cid, c.get("gold_has")))
            continue
        if act in ("有", "无") and c.get("gold_has") != act:
            bad.append("%s：v2 金标 %r ≠ 人工裁决 %r" % (cid, c.get("gold_has"), act))
        else:
            n_ok += 1

    # 2) 测试池/开发池分别冻结，测试池只作防回退
    role = (pol.get("regression") or {}).get("test_pool_role")
    test_cases = {str(c["id"]) for c in v2["cases"] if c.get("pool") == "测试池"}
    dev_cases = [c for c in v2["cases"] if c.get("pool") == "开发池"]
    if len(test_cases) != pol["regression"]["expected_test_n"]:
        bad.append("测试池应为 %d 条，实际 %d" % (pol["regression"]["expected_test_n"], len(test_cases)))
    if len(dev_cases) != pol["regression"]["expected_dev_n"]:
        bad.append("开发池应为 %d 条，实际 %d" % (pol["regression"]["expected_dev_n"], len(dev_cases)))
    if v2.get("gold_fix_count") != pol["regression"]["expected_v2_fix_count"]:
        bad.append("v2 金标覆盖应为 %d 条，实际 %r" % (pol["regression"]["expected_v2_fix_count"], v2.get("gold_fix_count")))
    missing_contam = sorted(set(pol["regression"]["contaminated_ids"]) - test_cases)
    if missing_contam:
        bad.append("污染样本不再位于测试池：%s" % missing_contam)
    if role != "backstop_only":
        bad.append("测试池角色必须仅为 backstop_only")

    # 3) 下架不在评测集；149 行对照表完整
    down = set(load(DOWNS).get("ids") or [])
    if len(down) != pol["denominator"]["down"]:
        bad.append("下架数应为 %d，实际 %d" % (pol["denominator"]["down"], len(down)))
    leaked = [c["id"] for c in v2["cases"] if str(c["id"]) in down]
    if leaked:
        bad.append("下架用例混进回归集：%s" % leaked[:5])
    n_rows, n_links = compare_audit(bad)

    # 4) 策略值、摘要槽位、同帧路由和三跑断言
    policy_audit(pol, bad)
    try:
        EP.self_test()
    except Exception as e:
        bad.append("eval_policy 自检失败：%s" % str(e)[:240])

    print("开工门：" + ("通过" if not bad else "不通过"))
    if bad:
        for x in bad:
            print("  ✗ " + x)
        print("  → 改口径/基线后跑 python eval/gate_check.py --init 重新锁定；不得绕过")
        return 2
    print("  · 金标==人工裁决 %d 条；修正 %d 条（入回归集 %d）；下架 %d 条" % (
        n_ok, len(gf), v2.get("gold_fix_count") or 0, len(down)))
    print("  · 活跃对照 %d 行 / %d 个 MaaS 链接；测试池 %d 条，仅作 backstop" % (
        n_rows, n_links, len(test_cases)))
    print("  · 对外指标 >=%d 跑多数票；规则层冻结（%s）" % (EP.MIN_RUNS, cur["rules"]))
    print("  · 摘要四槽、无条件输出、同帧分流、人读/机读分离断言通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
