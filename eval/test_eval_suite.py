# -*- coding: utf-8 -*-
"""P0 评测链路与证据契约离线测试。不联网、不调模型。"""
from __future__ import annotations

import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import eval_suite as ES  # noqa: E402
import eval_policy as EP  # noqa: E402
import evidence_contract as EC  # noqa: E402
import geometry_engine as GE  # noqa: E402
import frame_policy as FP  # noqa: E402

FAILED = []


def check(name, got, want):
    ok = got == want
    print(("  ok   " if ok else "  FAIL ") + name + "  got=%r want=%r" % (got, want))
    if not ok:
        FAILED.append(name)


def complete_labels():
    out = []
    for i in range(45):
        pos = i < 7
        out.append({
            "id": "c%02d" % i,
            "brand": "理想",
            "type": "有·压线" if pos else "无",
            "evidence": "有" if pos else "无",
            "disp": "可处置" if pos else "不可处置",
            "cause": "不适用",
            "human_easy": "能",
            "s_what": "说全了", "s_brand": "说全了",
            "s_loc": "说全了", "s_disp": "说全了",
        })
    return out


def test_labels():
    print("[标注校验/冻结]")
    rows = complete_labels()
    v = ES.validate_labels(rows, strict=True)
    check("45 条完整标注 strict 通过", v["ok"], True)
    check("正例数", v["counts"].get("positive"), 7)
    check("负例数", v["counts"].get("negative"), 38)
    a = ES.freeze_rows(rows)
    b = ES.freeze_rows(rows)
    check("冻结指纹稳定", a["fingerprint"], b["fingerprint"])
    bad = json.loads(json.dumps(rows))
    bad[0]["s_what"] = "未评"
    check("未评槽位 strict 拦截", ES.validate_labels(bad, strict=True)["ok"], False)
    bad2 = json.loads(json.dumps(rows))
    bad2[0]["evidence"] = "待定"
    check("证据待定 strict 拦截", ES.validate_labels(bad2, strict=True)["ok"], False)
    bad3 = json.loads(json.dumps(rows))
    bad3[0]["human_easy"] = "待定"
    check("人眼可判未评 strict 拦截", ES.validate_labels(bad3, strict=True)["ok"], False)


def write_run(root, name, rows):
    d = os.path.join(root, name)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "results.jsonl"), "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return d


def summary(prefix):
    return {"slots": {
        "what_happened": {"value": prefix + "发生事件"},
        "brands_models": {"value": "理想 L7"},
        "location": {"value": "地下车库"},
        "disposition": {"value": "需要处置"},
    }}


def predrow(cid, types, frames=None, decision=None, summ=True, audit=True, risky_pairs=0):
    r = {"id": cid, "status": "ok", "violation_types": list(types),
         "violations": [{"type": t, "frames": frames or [], "quote": str(t)} for t in types],
         "answer": {"subject": {"present": True, "brand": "理想", "brand_evidence": "1"},
                    "facts": [], "geometry": {"wheel_line": []}}}
    if audit:
        r["input_transport"] = {"safe": True, "transport": "independent_image_blocks",
                                "image_blocks": max(2, len(frames or [])),
                                "video_blocks": 0}
        r["input_integrity"] = {"ok": True, "frame_count": max(2, len(frames or [])),
                                "risky_pair_count": int(risky_pairs),
                                "exact_duplicate_pair_count": 0,
                                "transport": "independent_image_urls"}
    if decision:
        r["decision"] = decision
    if summ:
        r["summary"] = summary(cid)
        r["summary"]["input_integrity"] = {"ok": True, "frame_count": 4,
                                            "risky_pair_count": 0,
                                            "exact_duplicate_pair_count": 0}
    return r


def test_score():
    print("[多跑聚合/分层指标]")
    labels = [
        {"id": "a", "type": "有·压线", "evidence": "有", "disp": "可处置",
         "s_what": "说全了", "s_brand": "说全了", "s_loc": "说全了", "s_disp": "说全了"},
        {"id": "b", "type": "无", "evidence": "无", "disp": "不可处置",
         "s_what": "说全了", "s_brand": "说全了", "s_loc": "说全了", "s_disp": "说全了"},
        {"id": "c", "type": "有·堵通道", "evidence": "有", "disp": "可处置",
         "s_what": "说全了", "s_brand": "说全了", "s_loc": "说全了", "s_disp": "说全了"},
    ]
    with tempfile.TemporaryDirectory() as td:
        r1 = write_run(td, "r1", [predrow("a", ["压线"], [1, 2], "可处置"),
                                           predrow("b", [], [], "不可处置"),
                                           predrow("c", ["堵通道"], [3, 4], "可处置")])
        r2 = write_run(td, "r2", [predrow("a", ["压线"], [1, 2], "可处置"),
                                           predrow("b", [], [], "不可处置"),
                                           predrow("c", [], [], "不可处置")])
        r3 = write_run(td, "r3", [predrow("a", [], [], "不可处置"),
                                           predrow("b", [], [], "不可处置"),
                                           predrow("c", [], [], "不可处置")])
        preds, _sources = ES.load_predictions([r1, r2, r3])
        res, missing = ES.score(labels, preds, require_runs=3)
    check("missing", missing, [])
    check("TP/FP/FN/TN",
          [res["presence"]["tp"], res["presence"]["fp"], res["presence"]["fn"], res["presence"]["tn"]],
          [1, 0, 1, 1])
    check("严格类型命中", [res["type"]["strict_hit"], res["type"]["n"]], [1, 2])
    check("任跑命中", [res["type"]["any_run_hit"], res["type"]["n"]], [2, 2])
    check("证据有无帧", [res["evidence"]["prediction_has_any_frame"],
                         res["evidence"]["labeled_positive_with_evidence"]], [2, 2])
    check("处置可评估/正确", [res["disposition"]["evaluable_n"], res["disposition"]["correct"]],
          [3, 2])
    check("摘要槽填充率", res["summary"]["fill_rate"], 100.0)
    check("每例都是 3 跑", res["run_quality"]["single_run_cases"], [])


def test_input_integrity_gate():
    print("[输入完整性门]")
    labels = [
        {"id": "a", "type": "有·压线", "evidence": "有", "disp": "可处置",
         "s_what": "说全了", "s_brand": "说全了", "s_loc": "说全了", "s_disp": "说全了"},
        {"id": "b", "type": "无", "evidence": "无", "disp": "不可处置",
         "s_what": "说全了", "s_brand": "说全了", "s_loc": "说全了", "s_disp": "说全了"},
    ]
    with tempfile.TemporaryDirectory() as td:
        runs = []
        for k in range(3):
            runs.append(write_run(td, "ok%d" % k, [
                predrow("a", ["压线"], [1, 2], "可处置", risky_pairs=1),
                predrow("b", [], [], "不可处置"),
            ]))
        preds, _ = ES.load_predictions(runs)
        res, _ = ES.score(labels, preds, require_runs=3)
        check("合法输入门通过", res["input_integrity"]["gate_ok"], True)
        check("输入门通过数", res["input_integrity"]["valid_cases"], 2)
        check("高风险帧不误伤业务门", res["input_integrity"]["risky_pair_total"], 3)

        bad = predrow("a", ["压线"], [1, 2], "可处置")
        bad["input_transport"] = {"safe": False, "transport": "video_blocks_detected",
                                  "image_blocks": 0, "video_blocks": 1}
        runs_bad = []
        for k in range(3):
            rows = [bad, predrow("b", [], [], "不可处置")]
            runs_bad.append(write_run(td, "bad%d" % k, rows))
        preds_bad, _ = ES.load_predictions(runs_bad)
        res_bad, _ = ES.score(labels, preds_bad, require_runs=3)
        reason_sets = [set(x["reasons"]) for x in res_bad["input_integrity"]["invalid_cases"]]
        check("视频输入被拦", res_bad["input_integrity"]["gate_ok"], False)
        check("视频输入失败码", "transport_unsafe" in reason_sets[0], True)

        runs_legacy = []
        for k in range(3):
            runs_legacy.append(write_run(td, "legacy%d" % k, [
                predrow("a", ["压线"], [1, 2], "可处置", audit=False),
                predrow("b", [], [], "不可处置", audit=False),
            ]))
        preds_legacy, _ = ES.load_predictions(runs_legacy)
        strict_legacy, _ = ES.score(labels, preds_legacy, require_runs=3)
        legacy_ok, _ = ES.score(labels, preds_legacy, require_runs=3,
                                require_input_integrity=False)
        check("缺输入审计默认拦截", strict_legacy["input_integrity"]["gate_ok"], False)
        check("legacy 开关允许旧结果诊断", legacy_ok["input_integrity"]["gate_ok"], True)
        md = ES.render_markdown(res)
        check("报告含输入完整性节", "## 输入完整性" in md, True)
        check("报告注明高风险不判错", "高风险近似帧对只作诊断" in md, True)


def test_contract():
    print("[证据契约]")
    ans = {
        "subject": {"present": True, "brand": "理想", "brand_evidence": "1"},
        "facts": [{"type": "压线", "subject": "target", "frames": [1, 2],
                   "quote": "右后轮压在车位分隔线上"}],
        "geometry": {"wheel_line": [
            {"wheel": "右后", "line": "车位分隔线", "side": "线上", "frame": 1},
            {"wheel": "右后", "line": "车位分隔线", "side": "线上", "frame": 2},
        ]},
    }
    vio = [{"type": "压线", "frames": [1, 2], "quote": "右后轮压在车位分隔线上", "rule": "wheel_line"}]
    c = EC.validate_answer(ans, violations=vio, max_frames=6, target_brand="理想")
    check("几何违规可自动处置", c["decision_allowed"], True)
    ans2 = json.loads(json.dumps(ans))
    ans2["geometry"]["wheel_line"] = []
    c2 = EC.validate_answer(ans2, violations=vio, max_frames=6, target_brand="理想")
    check("缺几何证据被拦", c2["decision_allowed"], False)
    check("缺几何错误码", "violation_missing_geometry" in [x["code"] for x in c2["issues"]], True)
    ans3 = json.loads(json.dumps(ans))
    ans3["subject"]["brand_evidence"] = "unknown"
    c3 = EC.validate_answer(ans3, violations=vio, max_frames=6, target_brand="理想")
    check("缺品牌证据被拦", c3["decision_allowed"], False)
    ans4 = json.loads(json.dumps(ans))
    ans4["facts"][0]["frames"] = [9]
    c4 = EC.validate_answer(ans4, violations=[], max_frames=6, target_brand="理想")
    check("越界帧 schema 失败", c4["schema_ok"], False)
    check("越界帧有理由", bool(EC.review_reasons(c4)), True)


def test_frame_citation_contract():
    print("[人读摘要帧引用契约]")
    refs = [{"frame_index": 2, "time_s": 1.2}, {"frame_index": 3, "time_s": 2.0}]
    good = "车辆停在通道口。帧2（1.2s）车头朝向通道。帧3（2.0s）仍保持静止。"
    check("合法帧引用", EP.validate_frame_citations(good, refs, require=True), [])
    check("ASCII括号归一", EP.normalize_frame_citations("帧 2 (1.20 s)车辆出现"), "帧2（1.20s）车辆出现")
    check("第N帧归一", EP.normalize_frame_citations("第0帧（0.0s）车辆出现"), "帧0（0.0s）车辆出现")
    check("逗号帧归一", EP.normalize_frame_citations("（帧2，1.17s）车辆出现"), "帧2（1.17s）车辆出现")
    check("越界帧拦截", "frame_out_of_range:99" in EP.validate_frame_citations(good + "帧99（99s）可见。", refs, require=True), True)
    check("时间不一致拦截", any(x.startswith("frame_time_mismatch:2") for x in EP.validate_frame_citations(good.replace("帧2（1.2s）", "帧2（9.9s）"), refs, require=True)), True)
    check("裸帧号拦截", "invalid_frame_reference_format" in EP.validate_frame_citations(good + "第3帧可见。", refs, require=True), True)
    check("内部字段拦截", "invalid_frame_reference_format" in EP.validate_frame_citations(good + " quote=车辆", refs, require=True), True)
    check("缺引用拦截", "missing_frame_citation" in EP.validate_frame_citations("车辆停在通道口。", refs, require=True), True)


def test_summary_sanitizer_keeps_citations():
    """清洗不能误伤合法帧引用；多位数帧号曾被贪婪回溯截断。"""
    import refresh_summaries as R
    print("[摘要清洗与帧引用]")
    check("清洗保留多位数帧号", R.sanitize_human_summary("车辆停止帧10（10.67s）。"), "车辆停止帧10（10.67s）。")
    check("清洗保留单帧引用", R.sanitize_human_summary("车辆停止帧3（2.0s）。"), "车辆停止帧3（2.0s）。")
    check("第N帧归一后保留", R.sanitize_human_summary("车辆停止第10帧（10.67s）。"), "车辆停止帧10（10.67s）。")
    check("裸帧号仍被清理", R.sanitize_human_summary("车辆停止帧10（10.67s），第7帧可见。"),
          "车辆停止帧10（10.67s），部分画面可见。")
    check("内部字段仍被清理", R.sanitize_human_summary("frame_index=2 quote=车辆"),
          "可核验事实=2 可核验事实=车辆")


def test_summary_side_checks():
    """摘要侧检查：断句、ASR 引用、品牌可追溯、同时间两帧。"""
    import v11_page_metrics as PM
    print("[摘要侧检查]")
    check("句末闭合-句号", PM.end_complete("车辆停在通道口。"), True)
    check("句末闭合-无标点", PM.end_complete("车辆停在通道口"), False)
    check("句末闭合-逗号收尾", PM.end_complete("车辆停在通道口，"), False)
    asr = [{"text": "好的，我们一起来听萧擎萧 Music 的理想进行曲吧。", "time_s": 3.75}]
    check("ASR 原文命中", PM.asr_used("口播为「好的，我们一起来听萧擎萧 Music 的理想进行曲吧」。", asr), True)
    check("只有话题标签不算 ASR 引用", PM.asr_used("发布者标题标注#理想进行曲。", asr), False)
    pack = {"brand_candidates": [{"brands": ["华为"], "status": "suspected", "evidence": ""}],
            "timeline": [{"frame": 15, "time_s": 16.83, "source": "visual", "text": "疑似华为智界，车标不可辨识。"}]}
    trace = PM.brand_trace(pack, [])
    check("品牌能追到帧", bool(trace and trace[0]["basis"]), True)
    check("品牌依据带帧号", "帧15" in (trace[0]["basis"][0] if trace and trace[0]["basis"] else ""), True)
    pack2 = {"brand_candidates": [{"brands": ["蔚来"], "status": "suspected", "evidence": ""}],
             "timeline": [{"frame": None, "time_s": None, "source": "platform_scene", "text": "疑似蔚来ET7"}]}
    check("无帧事实不算可追溯", PM.brand_trace(pack2, [])[0]["basis"], [])
    dup_pack = {"engineering": {"frame_refs": [{"frame_index": 0, "time_s": 0.0}, {"frame_index": 1, "time_s": 0.0}]}}
    check("同时间两帧都能识别", PM.duplicated_time_citations("帧0（0.0s）、帧1（0.0s）", dup_pack) != {}, True)
    check("只引一帧不报", PM.duplicated_time_citations("帧0（0.0s）", dup_pack), {})
    fake_rows = {"x": {"event_pack": {"engineering": {"frame_contract": {"valid_returned_frames": [0, 1, 2]}}}}}
    note = PM.frame_contract_note({"cases": [{"id": "x"}]}, fake_rows)
    check("帧号口径带范围", "范围 0–2" in note, True)


def test_summary_postprocess_and_dedupe():
    """生成后处理：品牌降级、路名收窄、ASR 补采、句末闭合；同时间帧去重。"""
    import summary_postprocess as SP
    print("[摘要后处理与选帧去重]")
    pack = {"timeline": [
        {"frame": 2, "time_s": 1.2, "source": "visual", "text": "白车（疑似小鹏X9）"},
        {"frame": 3, "time_s": 2.0, "source": "carocr", "text": "顶部：乐华路"},
        {"frame": 3, "time_s": 2.0, "source": "carocr", "text": "顶部：善里路"},
        {"frame": 3, "time_s": 2.0, "source": "carocr", "text": "顶部：卓越路"},
        {"frame": 3, "time_s": 2.0, "source": "asr", "text": "好的，我们一起来听理想进行曲吧。"},
    ]}
    text = "灰车疑似华为智界，白车疑似小鹏X9，路名彩星路、乐屿路、雅星路、乐华路、善里路。"
    out, notes = SP.apply_postprocess(text, pack)
    check("无帧级依据品牌被降级", "华为智界" not in out, True)
    check("有帧级依据品牌保留", "小鹏X9" in out, True)
    check("路名按 OCR 收窄", out.count("路") <= 6, True)
    check("ASR 自动补采", "口播（ASR" in out, True)
    check("句末闭合", out.rstrip().endswith("。"), True)
    check("降级记录", "brand_downgraded" in notes, True)
    check("冗余率可算", 0 <= SP.redundancy_pct("重复重复重复") <= 100, True)
    import refresh_summaries_v11 as RV
    picked = [(0, 0.0, "a"), (1, 0.0, "b"), (2, 1.5, "c"), (3, 1.5, "d")]
    check("同时间帧去重", [x[0] for x in RV.dedupe_same_time(picked)], [0, 2])

def test_claim_contract():
    """根治层：平台线索必须归因、主体冲突必须弃权、否定式结论禁止。"""
    import claim_gate as CG
    import claim_ledger as CL
    print("[主张账本与输出契约]")
    pack = {"timeline": [
        {"frame": 2, "time_s": 1.0, "source": "platform_scene", "text": "黑色捷途SUV横跨两个相邻车位"},
        {"frame": 3, "time_s": 2.0, "source": "platform_scene", "text": "黑色理想SUV左半在209号车位、右半越出车位线"},
        {"frame": 1, "time_s": 0.0, "source": "carocr", "text": "13 JETOUR 208 209"},
    ]}
    claims = CL.build_claims(pack)
    check("平台来源归为 clue", claims[0]["source_type"], "platform_clue")
    check("OCR 归为 ocr", claims[2]["source_type"], "ocr")
    check("车位号绑定", "slot:209" in claims[1]["binding"], True)
    bad = "黑色捷途SUV横跨两个相邻车位，黑色理想SUV停在209号车位内，未超出车位标线。"
    v = CG.validate_contract(bad, pack)
    check("平台线索写成事实被拦", any(x.startswith("platform_clue_as_fact") for x in v["errors"]), True)
    check("否定式结论被拦", any(x.startswith("negative_conclusion") for x in v["errors"]), True)
    fixed, notes = CG.repair_contract(bad, pack)
    v2 = CG.validate_contract(fixed, pack)
    check("修补后平台线索归因", "平台线索称" in fixed, True)
    check("修补后契约通过", v2["errors"], [])
    conflict_pack = {"timeline": [
        {"frame": 1, "time_s": 0.0, "source": "platform_scene", "text": "黑色理想SUV斜停跨压两个车位"},
        {"frame": 1, "time_s": 0.0, "source": "platform_scene", "text": "黑色捷途SUV横跨两个相邻车位"},
    ]}
    text = "黑色理想SUV和黑色捷途SUV都跨压了两个车位。"
    v3 = CG.validate_contract(text, conflict_pack)
    check("多主体冲突未弃权被拦", any(x.startswith("subject_conflict_unresolved") for x in v3["errors"]), True)
    fixed3, _ = CG.repair_contract(text, conflict_pack)
    check("冲突修补后含弃权", any(w in fixed3 for w in ("无法区分", "需人工")), True)

def test_geometry_and_policy():
    print("[几何与帧策略]")
    slot = [(0, 0), (10, 0), (10, 10), (0, 10)]
    line = [(0, 0), (0, 10)]
    check("车位内", GE.wheel_line_relation((5, 5), line, slot, tolerance_px=1), "线内")
    check("线上", GE.wheel_line_relation((0.5, 5), line, None, tolerance_px=1), "线上")
    check("线外", GE.wheel_line_relation((-2, 5), line, slot, tolerance_px=1), "线外")
    mask = [(0, 0), (10, 0), (10, 10), (0, 10)]
    slots = [{"id": "A", "polygon": [(0, 0), (5, 0), (5, 10), (0, 10)]},
             {"id": "B", "polygon": [(5, 0), (10, 0), (10, 10), (5, 10)]}]
    hits = GE.two_slot_occupancy(mask, slots, min_ratio=0.1)
    check("跨占两个车位", [x["slot"] for x in hits], ["A", "B"])
    passage = GE.passage_blocked(mask, [(2, 2), (8, 2), (8, 8), (2, 8)], min_ratio=0.1)
    check("通道被阻断", passage["blocked"], True)
    parking = FP.choose_frame_policy({"duration_s": 40, "scene": "地下停车场"},
                                      signals={"stopped": True, "line_contact": True})
    check("停车几何路线", parking["mode"], "parking_geometry")
    check("停车决策预算不膨胀", parking["decision"]["budget"] <= 8, True)
    dyn = FP.choose_frame_policy({"duration_s": 20, "scene": "道路"},
                                  signals={"lane_change": True})
    check("动态路线", dyn["mode"], "dynamic_sequence")
    gen = FP.choose_frame_policy({"duration_s": 20, "scene": "道路"}, signals={})
    check("常规路线", gen["mode"], "general")
    check("摘要预算", gen["summary"]["budget"], 12)

def main():
    test_labels()
    test_score()
    test_input_integrity_gate()
    test_contract()
    test_geometry_and_policy()
    test_frame_citation_contract()
    test_summary_sanitizer_keeps_citations()
    test_summary_side_checks()
    test_summary_postprocess_and_dedupe()
    test_claim_contract()
    print()
    if FAILED:
        print("失败 %d 项：%s" % (len(FAILED), ", ".join(FAILED)))
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
