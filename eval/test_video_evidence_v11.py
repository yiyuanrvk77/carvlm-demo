# -*- coding: utf-8 -*-
"""v11 事件包与摘要质检回归。"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import video_evidence as V  # noqa: E402
import catalog_evidence as CAT  # noqa: E402


def check(name, got, want):
    if got != want:
        raise AssertionError("%s: got=%r want=%r" % (name, got, want))
    print("  ok   %s  got=%r want=%r" % (name, got, want))


def main():
    print("[v11 conclusion cleanup]")
    s, gaps = V.normalize_conclusion_text("车辆未占用机动车道通行空间，未发现压线、占道违规特征，暂无需投诉")
    check("否定结论清理", V.banned_hits(s), [])
    check("保留复核缺口", bool(gaps), True)
    check("未出现车位线不算违规结论", V.banned_hits("画面未出现车位线"), [])
    check("未呈现违规行为被识别", bool(V.banned_hits("未呈现任何可指认的道路交通违规行为")), True)

    print("[v11 coverage aliases]")
    pack = {"required_terms": ["停车位", "车道线", "白色车辆", "深色大型SUV", "花坛"], "brand_candidates": []}
    text = "车辆停在车位内；路面有白色虚线；白色SUV在左侧；黑色SUV停在花坛旁。"
    v = V.validate_v11_text(text, pack, min_chars=1)
    check("同义覆盖", v["metrics"]["coverage"], 100.0)
    check("无缺失", v["metrics"]["missing"], [])

    print("[v11 stage counting]")
    text2 = "视频起始0.0-0.9秒展示道路。0.9-3.2秒镜头移动。约9.2秒后出现车辆。最后画面收尾。"
    v2 = V.validate_v11_text(text2, {"required_terms": [], "brand_candidates": []}, min_chars=1)
    check("时间窗计阶段", v2["metrics"]["stage_markers"] >= 4, True)
    text3 = "00:00-00:01.7阶段镜头向前。00:01.7-00:03.5阶段靠近车辆。00:03.5-00:04.7阶段扫过通道。00:04.7-00:07.0阶段回到车辆。00:07.0-00:08.0收尾。"
    v3 = V.validate_v11_text(text3, {"required_terms": [], "brand_candidates": []}, min_chars=1)
    check("时钟时间窗计阶段", v3["metrics"]["stage_markers"] >= 5, True)

    print("[v11 suspected brand gate]")
    pack_b = {"required_terms": ["理想"], "brand_candidates": [{"brands": ["理想"], "status": "suspected", "evidence": "方正车身+标题"}]}
    bad = "画面疑似为理想，外观像大型 SUV。"
    vb = V.validate_v11_text(bad * 30, pack_b, min_chars=1)
    check("疑似缺未经确认被拦", any(x.startswith("suspected_evidence_missing") for x in vb["errors"]), True)
    good = "画面疑似为理想，依据是方正车身和贯穿式尾灯；车标不可辨，未经确认。" * 30
    vg = V.validate_v11_text(good, pack_b, min_chars=1)
    check("疑似有依据通过品牌门", [x for x in vg["errors"] if x.startswith("suspected_")], [])

    print("[v11 frame citations]")
    refs = [{"frame_index": 2, "time_s": 1.2}, {"frame_index": 3, "time_s": 2.0}]
    pack_f = {"required_terms": [], "brand_candidates": [], "engineering": {"frame_refs": refs}}
    cited = "视频起始道路空旷。帧2（1.2s）灰色轿跑仍停在原地。帧3（2.0s）白色SUV从右侧驶入。最后画面收尾。"
    vf = V.validate_v11_text(cited, pack_f, min_chars=1)
    check("合法帧引用通过", [x for x in vf["errors"] if x.startswith("frame_")], [])
    check("帧引用计数", vf["metrics"]["frame_ref_n"], 2)
    check("越界帧失败", any(x.startswith("frame_out_of_range:99") for x in V.validate_v11_text(cited + "帧99（99s）可见。", pack_f, min_chars=1)["errors"]), True)
    check("帧时间不一致失败", any(x.startswith("frame_time_mismatch:2") for x in V.validate_v11_text(cited.replace("帧2（1.2s）", "帧2（9.9s）"), pack_f, min_chars=1)["errors"]), True)
    check("裸帧号失败", "invalid_frame_reference_format" in V.validate_v11_text(cited + "第3帧可见。", pack_f, min_chars=1)["errors"], True)
    check("内部字段失败", "invalid_frame_reference_format" in V.validate_v11_text(cited + " frame_index=2", pack_f, min_chars=1)["errors"], True)

    print("[v11 fallback keeps valid frame citations]")
    pack_c = {"timeline": [{"source": "visual", "text": "车辆出现", "frame": 0, "time_s": 1.0}], "tracks": [{"frame_motion": "框位向左", "area_trend": "面积增大"}], "evidence_gaps": ["缺车位线"]}
    fb = V.compose_fallback_summary(pack_c, {"slots": {}})
    check("兜底含合法帧号", "帧0（1.0s）" in fb, True)
    check("兜底不含轨迹技术句", "跨帧对象轨迹" in fb or "镜头自身在移动" in fb, False)

    print("[v11 shot-aware selection]")
    recs = [(i, i * 0.5, "/tmp/f%d.jpg" % i) for i in range(20)]
    scenes = [{"frame_range": [0, 6]}, {"frame_range": [7, 13]}, {"frame_range": [14, 19]}]
    picked, meta = V.pick_shot_aware_frames(recs, 12, scenes)
    check("同预算选帧", len(picked), 12)
    check("每镜至少一帧", all(any(r["frame_index"] in range(s["frame_range"][0], s["frame_range"][1] + 1) for r in picked) for s in scenes), True)

    print("[v11 engineering summary]")
    eng_pack = {"engineering": {"detection": {"fallback_frames": 2}, "quality_gate": {"ok": True},
                  "frame_selection": {"shot_coverage": {"covered_n": 3, "scene_n": 3}},
                  "frame_integrity": {"ok": True, "risky_pair_count": 0},
                  "subject_crop": {"used": True},
                  "decision_policy": {"auto_disposition_allowed": False}}}
    note = V.engineering_summary_text(eng_pack)
    check("工程摘要含镜头覆盖", "3/3" in note, True)
    check("工程摘要含兜底", "低置信" in note, True)
    check("工程摘要含处置分层", "自动处置" in note, True)

    print("[v11 declared stages and partial coverage]")
    pv = {"required_terms": ["a", "b", "c", "d", "e", "f", "g", "h"], "brand_candidates": []}
    vv = V.validate_v11_text("仅覆盖 a b c d e f g 的长文本。" * 30, pv, min_chars=1, declared_stages=5)
    check("声明阶段可补足", vv["metrics"]["stage_markers"] >= 5, True)
    check("单个缺项不拦门", any(x.startswith("required_terms_partial") for x in vv["warnings"]), True)

    print("[v11 catalog safe entity clues]")
    qs = CAT.extract_queries("#理想进行曲 #西安下雪 #城市随拍", brand_mentions=[{"brands": ["理想"]}])
    check("KG只取品牌相关查询", qs, ["理想进行曲", "理想"])
    check("跨品牌不串", CAT._brand_compatible("蔚来", "理想汽车"), False)
    check("理想梗归理想", CAT._brand_compatible("理想进行曲", "理想汽车"), True)
    safe = CAT._safe_alias_item("理想进行曲", {"subject_name": "理想汽车", "alias": "内部黑称", "alias_type": "derogatory", "confidence": 0.9, "background": "【内部·勿对外】", "caution": "禁止外发"})
    check("安全字段不含内部背景", any(k in safe for k in ("background", "caution", "evidence")), False)

    print("全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())