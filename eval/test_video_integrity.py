# -*- coding: utf-8 -*-
"""帧完整性 / 视频压缩风险离线回归。不联网、不调模型。"""
from __future__ import annotations

import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

import prompts as P  # noqa: E402
import video_integrity as VI  # noqa: E402

FAILED = []


def check(name, got, want):
    ok = got == want
    print(("  ok   " if ok else "  FAIL ") + name + "  got=%r want=%r" % (got, want))
    if not ok:
        FAILED.append(name)


def test_transport_gate():
    print("[独立图片块硬门]")
    msgs = P.build_messages([(1, 0.0, "data:image/jpeg;base64,AAAA"),
                             (2, 1.0, "data:image/jpeg;base64,BBBB")], ocr_text="")
    a = VI.audit_messages(msgs)
    check("图片块数", a["image_blocks"], 2)
    check("data URL 数", a["data_url_images"], 2)
    check("无视频块", a["video_blocks"], 0)
    check("运输方式", a["transport"], "independent_image_blocks")
    check("硬门放行", VI.enforce_safe_frame_transport(msgs)["safe"], True)

    fake_video = [{"role": "user", "content": [
        {"type": "text", "text": "看视频"},
        {"type": "video_url", "video_url": {"url": "https://example.test/a.mp4"}},
    ]}]
    av = VI.audit_messages(fake_video)
    check("识别视频块", av["video_blocks"], 1)
    try:
        VI.enforce_safe_frame_transport(fake_video)
        raised = False
    except RuntimeError:
        raised = True
    check("视频输入硬拦", raised, True)


def _save(path, arr):
    Image.fromarray(arr.astype(np.uint8), mode="L").save(path)
    return path


def test_subtle_change():
    print("[32x32 分块 SSIM 微差]")
    with tempfile.TemporaryDirectory() as td:
        base = np.full((256, 256), 80, dtype=np.uint8)
        aligned = base.copy()
        aligned[64:128, 64:128] = 110
        shifted = base.copy()
        shifted[65:129, 65:129] = 110
        pb = _save(os.path.join(td, "base.png"), base)
        pa = _save(os.path.join(td, "aligned.png"), aligned)
        ps = _save(os.path.join(td, "shifted.png"), shifted)

        ca = VI.compare_frame_pair(pb, pa)
        cs = VI.compare_frame_pair(pb, ps)
        check("对齐色块属复用风险", ca["risk"], "compression_reuse_candidate")
        check("对齐色块最大差异接近文章 0.0486", 0.04 < ca["max_dissimilarity"] < 0.06, True)
        check("位移 1px 属实质变化", cs["risk"], "material_change")
        check("位移 1px 超过阈值", cs["max_dissimilarity"] > VI.SSIM_DISSIMILARITY_THRESHOLD, True)

        same = VI.compare_frame_pair(pb, pb)
        check("完全相同不误报", same["risk"], "identical")

        audit = VI.audit_frame_sequence([pb, pa])
        check("序列保留独立图片运输", audit["transport"], "independent_image_urls")
        check("高风险对计数", audit["risky_pair_count"], 1)
        check("高风险不删帧", audit["frame_count"], 2)
        check("动作要求独立图片块", "独立图片块" in audit["action"], True)


def test_probe_builder():
    print("[可复现微差探针]")
    with tempfile.TemporaryDirectory() as td:
        m = VI.build_subtle_change_probe(td)
        check("探针文件数", len(m["paths"]), 3)
        check("manifest 落盘", os.path.exists(m["manifest_path"]), True)
        manifest = json.load(open(m["manifest_path"], encoding="utf-8"))
        check("预期对齐风险", manifest["expected"]["base_vs_aligned"], "compression_reuse_candidate")
        ca = VI.compare_frame_pair(m["paths"]["base.png"], m["paths"]["aligned.png"])
        cs = VI.compare_frame_pair(m["paths"]["base.png"], m["paths"]["shifted_1px.png"])
        check("探针实测对齐风险", ca["risk"], "compression_reuse_candidate")
        check("探针实测位移可见", cs["risk"], "material_change")


def main():
    test_transport_gate()
    test_subtle_change()
    test_probe_builder()
    print()
    if FAILED:
        print("失败 %d 项：%s" % (len(FAILED), ", ".join(FAILED)))
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
