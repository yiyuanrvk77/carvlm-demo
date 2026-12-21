# -*- coding: utf-8 -*-
"""链路闸门测试：泄露的用例必须在调用模型前被拦下。"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import frames as F  # noqa: E402
import run as R  # noqa: E402


class FakeArgs:
    videos = os.path.join(R.HERE, "videos")
    out = os.path.join(R.HERE, "results")
    mock = True
    synthetic = 2
    dump_prompts = False
    api_key = ""
    model = "x"
    base_url = ""
    frames_source = "video"
    maas_ak = ""
    thinking = False
    brand_pass = False


CASE = {
    "id": "t-01",
    "title": "理想车主又乱停车！想怎么停就怎么停 鄂A",
    "url": "",
    "summary": "地下停车场，白色理想SUV跨压两个车位标线。",
    "subtype": "主体识别·他牌误认",
    "review_note": "",
    "expect": "",
}


class TestGate(unittest.TestCase):
    def test_leaky_prompt_blocked_before_model(self):
        leaky = "请判断：" + CASE["title"]
        with mock.patch.object(R.P, "render_prompt_text", return_value=leaky):
            rec = R.run_one(CASE, FakeArgs())
        self.assertEqual(rec["status"], "BLOCKED_leak")

    def test_clean_prompt_not_blocked(self):
        clean = "你是画面事实抽取器。只根据帧描述可见事实。"
        with mock.patch.object(R.P, "render_prompt_text", return_value=clean), \
             mock.patch.object(R, "synth_video"):
            rec = R.run_one(CASE, FakeArgs())
        self.assertNotEqual(rec["status"], "BLOCKED_leak")


class TestBudget(unittest.TestCase):
    def test_30s_8_frames(self):
        self.assertEqual(F.frame_budget(30), 8)

    def test_90s_12_frames(self):
        self.assertEqual(F.frame_budget(90), 12)

    def test_over_90_rejected(self):
        self.assertIsNone(F.frame_budget(91))


if __name__ == "__main__":
    unittest.main(verbosity=2)