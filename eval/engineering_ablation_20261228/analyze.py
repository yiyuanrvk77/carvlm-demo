# -*- coding: utf-8 -*-
"""工程调优消融：实验1（选帧开/关）与实验4（规则守卫重放）。

只读现有结果，不调用模型。实验1使用同一15条、同一模型/温度/prompt、
同一12帧预算的 uniform 与 shot-aware 两套已缓存结果。类型命中是“类型证据”
词面代理，不是最终判定准确率；实验4只对照现有类型金标，不伪称人工已复核。
"""
from __future__ import annotations

import csv, json, os, re, statistics, sys

HERE = os.path.dirname(os.path.abspath(__file__))
EVAL = os.path.dirname(HERE)
ROOT = os.path.dirname(EVAL)
sys.path.insert(0, EVAL)
import refresh_summaries as R  # noqa: E402

UNIFORM = os.path.join(EVAL, "results_sum45_v11_smoke15", "results.jsonl")
SHOT = os.path.join(EVAL, "results_sum45_v11_eng15", "results.jsonl")
GOLD = os.path.join(ROOT, "_merged37_v2.json")
DEFAULTS = os.path.join(ROOT, "label-45-page-defaults-20261227.json")
GUARD = os.path.join(ROOT, "_rule_replay_block_gate.json")

TYPE_PATTERNS = {
    "压线": [r"(?:车轮|车身|车尾|车头)?[^。；]{0,25}(?:压|跨压|跨越|越过)[^。；]{0,18}(?:实线|黄线|白线|标线|斑马线|分隔线|车位线)", r"(?:位于|进入|处于)[^。；]{0,20}(?:中心线|黄色中心线|双黄实线)[^。；]{0,18}(?:左侧|对向车道)"],
    "堵通道": [r"(?:占用|占据|阻挡|堵住|堵死|堵塞|封堵)[^。；]{0,22}(?:通道|通行空间|右转|出口|驶出)", r"(?:通道|通行空间|右转|驶出通道)[^。；]{0,25}(?:占用|阻挡|堵|完全封堵)"],
    "占两个车位": [r"(?:跨压|跨越|占用)[^。；]{0,22}(?:两个|相邻)[^。；]{0,12}(?:车位|停车位)", r"(?:两个车位|两个停车位|跨位)"],
    "变道加塞": [r"(?:向|进入)[^。；]{0,18}(?:拍摄车|本车)[^。；]{0,12}车道[^。；]{0,15}(?:挤入|并线|变道)", r"(?:加塞|强行并线|强行挤入)", r"(?:从右侧|从左侧)[^。；]{0,18}车道[^。；]{0,15}(?:挤入|驶入|并线)"],
    "停禁停区": [r"(?:停|停放|静止停放)[^。；]{0,30}(?:对向车道|机动车道|禁停区|通行车道)", r"(?:车头|车身)[^。；]{0,20}(?:压|占)[^。；]{0,15}(?:通道|禁停)"],
    "停人行道或黄线区": [r"(?:停|停放|静止停放)[^。；]{0,30}(?:路肩|人行道|黄线区|绿化带|花坛)", r"(?:车身|车轮|车头|车尾)[^。；]{0,20}(?:压在|进入|停上|位于)[^。；]{0,20}(?:路肩|人行道|黄线|绿化带|花坛)"],
}
NEG = ["无法确认", "不足以确认", "不能确认", "未发现", "未见", "未提供", "无直接视觉证据", "无法验证", "不能据此认定", "无法判定", "未经确认", "未出现"]


def read_jsonl(path):
    return [json.loads(x) for x in open(path, encoding="utf-8") if x.strip()]


def as_map(rows):
    return {x["id"]: x for x in rows}


def selected_indices(row):
    s = row.get("summary") or {}
    n = int(s.get("frames") or len(row.get("frame_files") or []))
    fs = s.get("frame_selection") or {}
    idx = fs.get("picked_indices") or (fs.get("selection_meta") or {}).get("picked_indices")
    if idx:
        return sorted({int(x) for x in idx})
    total = int(row.get("all_frame_count") or n)
    return sorted(R.evenly_pick(list(range(total)), n))


def evidence_text(row):
    s = row.get("summary") or {}
    return "。".join([str(s.get("human_summary") or "")] + [str(x.get("text") or "") for x in (s.get("machine_facts") or [])])


def type_evidence_hit(text, typ):
    for clause in re.split(r"(?<=[。；])", str(text or "")):
        clause = re.split(r"(?:，|,)?(?:但|然而|不过|无法|不足以|缺少|未提供|需结合|需补充|需人工)", clause)[0]
        if any(n in clause for n in NEG):
            continue
        if any(re.search(p, clause) for p in TYPE_PATTERNS.get(typ, [])):
            return True
    return False


def locatable(row):
    s = row.get("summary") or {}
    sel = set(selected_indices(row))
    facts = s.get("machine_facts") or []
    with_frame = valid = 0
    for f in facts:
        if f.get("frame") is None:
            continue
        with_frame += 1
        try:
            fr = int(f.get("frame"))
        except Exception:
            continue
        if fr in sel:
            valid += 1
    return {"facts": len(facts), "with_frame": with_frame, "valid_selected_frame": valid, "selected_n": len(sel), "rate_pct": round(100.0 * valid / max(1, len(facts)), 1)}


def load_labels():
    out = {}
    for x in json.load(open(GOLD, encoding="utf-8")):
        out[x["id"]] = {"type": x.get("人工行为类型") or "", "source": "merged37"}
    for x in json.load(open(DEFAULTS, encoding="utf-8")):
        out.setdefault(x["id"], {"type": x.get("type") or "", "source": "defaults"})
    return out


def experiment_selection():
    u, s = as_map(read_jsonl(UNIFORM)), as_map(read_jsonl(SHOT))
    labels = load_labels()
    assert sorted(u) == sorted(s), "case sets differ"
    rows = []
    for cid in sorted(u):
        gold = str((labels.get(cid) or {}).get("type") or "")
        expected = gold.split("·", 1)[1] if gold.startswith("有·") else ""
        rec = {"id": cid, "gold_type": gold, "expected_type": expected}
        for name, row in (("uniform", u[cid]), ("shot_aware", s[cid])):
            sm = row.get("summary") or {}
            loc = locatable(row)
            rec[name] = {
                "chars": len(sm.get("human_summary") or ""),
                "tokens": int(row.get("total_tokens") or 0),
                "frames": int(sm.get("frames") or 0),
                "frame_strategy": ((sm.get("frame_selection") or {}).get("selection_meta") or {}).get("strategy") or sm.get("frame_source"),
                "selected_indices": selected_indices(row),
                "locatable": loc,
                "type_evidence_hit": type_evidence_hit(evidence_text(row), expected) if expected else None,
            }
        rows.append(rec)
    positive = [r for r in rows if r["expected_type"]]
    negative = [r for r in rows if r["gold_type"] == "无"]
    def hit_count(name):
        return sum(1 for r in positive if r[name]["type_evidence_hit"])
    def loc_sum(name, key):
        return sum(r[name]["locatable"][key] for r in rows)
    def pct(a, b):
        return round(100.0 * a / b, 1) if b else None
    extra = {
        "uniform": {
            "type_hits": hit_count("uniform"), "type_n": len(positive),
            "type_rate_pct": pct(hit_count("uniform"), len(positive)),
            "loc_facts": loc_sum("uniform", "facts"), "loc_valid": loc_sum("uniform", "valid_selected_frame"),
            "loc_rate_pct": pct(loc_sum("uniform", "valid_selected_frame"), loc_sum("uniform", "facts")),
            "chars_p50": statistics.median([r["uniform"]["chars"] for r in rows]),
            "tokens_p50": statistics.median([r["uniform"]["tokens"] for r in rows]),
            "tokens_sum": sum(r["uniform"]["tokens"] for r in rows),
        },
        "shot_aware": {
            "type_hits": hit_count("shot_aware"), "type_n": len(positive),
            "type_rate_pct": pct(hit_count("shot_aware"), len(positive)),
            "loc_facts": loc_sum("shot_aware", "facts"), "loc_valid": loc_sum("shot_aware", "valid_selected_frame"),
            "loc_rate_pct": pct(loc_sum("shot_aware", "valid_selected_frame"), loc_sum("shot_aware", "facts")),
            "chars_p50": statistics.median([r["shot_aware"]["chars"] for r in rows]),
            "tokens_p50": statistics.median([r["shot_aware"]["tokens"] for r in rows]),
            "tokens_sum": sum(r["shot_aware"]["tokens"] for r in rows),
        },
        "win_loss": {
            "shot_only": [r["id"] for r in positive if r["shot_aware"]["type_evidence_hit"] and not r["uniform"]["type_evidence_hit"]],
            "uniform_only": [r["id"] for r in positive if r["uniform"]["type_evidence_hit"] and not r["shot_aware"]["type_evidence_hit"]],
            "both": [r["id"] for r in positive if r["uniform"]["type_evidence_hit"] and r["shot_aware"]["type_evidence_hit"]],
            "neither": [r["id"] for r in positive if not r["uniform"]["type_evidence_hit"] and not r["shot_aware"]["type_evidence_hit"]],
        },
        "negative_lexical_hits": {
            name: [r["id"] for r in negative if any(type_evidence_hit(evidence_text(row), k) for k in TYPE_PATTERNS)]
            for name, row in (("uniform", u), ("shot_aware", s))
        },
        "same_frame_budget": sum(1 for r in rows if r["uniform"]["frames"] == r["shot_aware"]["frames"]),
        "n": len(rows),
    }
    result = {"purpose": "engineering ablation 1: uniform frames vs shot-aware frames", "source": {"uniform": UNIFORM, "shot_aware": SHOT}, "evaluable": {"positive": len(positive), "negative": len(negative), "excluded_unclear": len(rows) - len(positive) - len(negative)}, "summary": extra, "rows": rows}
    json.dump(result, open(os.path.join(HERE, "selection_ab15.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    md = ["# 实验1：选帧开/关（15条 pilot）", "", "- 对照：uniform vs shot-aware；同模型、温度、prompt、帧预算。", f"- 帧数一致的用例：{extra["same_frame_budget"]}/{len(rows)}。", f"- 可对照人工类型：{len(positive)} 正例 + {len(negative)} 负例；3 条“看不清”不计类型命中。", "", "| 指标 | uniform | shot-aware |", "|---|---:|---:|", f"| 类型证据命中 | {extra["uniform"]["type_hits"]}/{len(positive)} ({extra["uniform"]["type_rate_pct"]}%) | {extra["shot_aware"]["type_hits"]}/{len(positive)} ({extra["shot_aware"]["type_rate_pct"]}%) |", f"| machine_facts 帧可定位 | {extra["uniform"]["loc_valid"]}/{extra["uniform"]["loc_facts"]} ({extra["uniform"]["loc_rate_pct"]}%) | {extra["shot_aware"]["loc_valid"]}/{extra["shot_aware"]["loc_facts"]} ({extra["shot_aware"]["loc_rate_pct"]}%) |", f"| 摘要长度 p50 | {extra["uniform"]["chars_p50"]} | {extra["shot_aware"]["chars_p50"]} |", f"| tokens p50 | {extra["uniform"]["tokens_p50"]} | {extra["shot_aware"]["tokens_p50"]} |", "", f"- shot-aware 独有命中：{extra["win_loss"]["shot_only"] or "无"}", f"- uniform 独有命中：{extra["win_loss"]["uniform_only"] or "无"}", f"- 负例词面误触：uniform={extra["negative_lexical_hits"]["uniform"] or "无"}；shot-aware={extra["negative_lexical_hits"]["shot_aware"] or "无"}", "", "## 判读", "", "这组 15 条 pilot 不支持“选帧提升已证实”。类型证据命中只差 1 条，且有增有减，属于单轮噪声；帧可定位率略高，但 tokens p50 也更高。要下“提升”结论，必须 45 条固定集、每开关两轮、方向一致。"]
    open(os.path.join(HERE, "selection_ab15.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    return result


def experiment_guard():
    replay = json.load(open(GUARD, encoding="utf-8"))
    gold = {x["id"]: x for x in json.load(open(GOLD, encoding="utf-8"))}
    rows = []
    for run, stat in replay.items():
        for c in stat.get("changed") or []:
            human = str(c.get("human") or "")
            before = list(c.get("before") or [])
            after = list(c.get("after") or [])
            expected = human.split("·", 1)[1] if human.startswith("有·") else ""
            kind = "unchanged"
            assess = ""
            if len(after) < len(before):
                kind = "removed"
                if human == "无":
                    assess = "拦对：金标为无"
                elif expected and expected in before:
                    assess = "拦错：删掉正确类型"
                elif expected and expected not in after:
                    assess = "拦掉错型：但真类型仍缺失（仍 FN）"
            elif len(after) > len(before):
                kind = "added"
                assess = "新增错型" if expected and expected not in after else "新增类型"
            rows.append({"run_set": run, "id": c.get("id"), "human_gold": human, "expected_type": expected, "before": "/".join(before) or "-", "after": "/".join(after) or "-", "change_kind": kind, "assessment": assess, "review_status": "对照既有金标，待业务签字"})
    blocked = [r for r in rows if r["change_kind"] == "removed"]
    direct_negative = [r for r in blocked if r["human_gold"] == "无"]
    wrong_type_removed = [r for r in blocked if r["human_gold"].startswith("有·") and r["assessment"].startswith("拦掉错型")]
    wrong_removed = [r for r in blocked if r["assessment"].startswith("拦错")]
    added_wrong = [r for r in rows if r["assessment"] == "新增错型"]
    result = {"purpose": "engineering ablation 4: rule guard replay", "scopes": list(replay), "changed_n": len(rows), "blocked_n": len(blocked), "direct_negative_blocks_n": len(direct_negative), "wrong_type_removed_but_still_fn_n": len(wrong_type_removed), "correct_type_removed_n": len(wrong_removed), "added_wrong_type_n": len(added_wrong), "rows": rows}
    json.dump(result, open(os.path.join(HERE, "rule_guard_review.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    with open(os.path.join(HERE, "rule_guard_review.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["run_set", "id", "human_gold", "expected_type", "before", "after", "change_kind", "assessment", "review_status"])
        w.writeheader(); w.writerows(rows)
    md = ["# 实验4：规则守卫逐条复核", "", f"- 重放结果集：{len(replay)} 个；有变化记录：{len(rows)} 条。", f"- 拦截删除：{len(blocked)} 条；其中直接对应“金标为无”的误报：{len(direct_negative)} 条。", f"- 拦掉的是错型但真类型仍未补回：{len(wrong_type_removed)} 条。", f"- 拦掉正确类型：{len(wrong_removed)} 条。", f"- 新增错误类型：{len(added_wrong)} 条。", "", "| 结果集 | 用例 | 金标 | before | after | 判读 |", "|---|---|---|---|---|---|"]
    for r in rows:
        md.append(f"| {r["run_set"]} | {r["id"]} | {r["human_gold"]} | {r["before"]} | {r["after"]} | {r["assessment"]} |")
    md += ["", "## 判读", "", "这组重放能说明守卫压掉了已知错型：没有删掉正确类型，2 条直接压掉人标为“无”的误报；但它没有补回 b5-165 的正确类型，另有一条新增错型（b5-93）。因此只能记“守卫生效方向”，不能记“规则层整体提升”。需要业务按 CSV 逐条签字后再定。"]
    open(os.path.join(HERE, "rule_guard_review.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    return result


def main():
    sel = experiment_selection()
    guard = experiment_guard()
    print(json.dumps({"selection": sel["summary"], "guard": {k: v for k, v in guard.items() if k != "rows"}}, ensure_ascii=False, indent=2))
    print("written", HERE)


if __name__ == "__main__":
    main()

