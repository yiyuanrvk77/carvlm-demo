# -*- coding: utf-8 -*-
"""A2 候选 crop 生成器的纯函数测试（不加载 ONNX）。"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import a2_generate_crops as C  # noqa: E402


class TestHints(unittest.TestCase):
    def test_color_and_position(self):
        self.assertEqual(C.hints_from_label("白色MPV"), ("白色", ""))
        self.assertEqual(C.hints_from_label("画面左侧银色理想SUV"), ("银色", "画面左侧"))

    def test_color_score_prefers_matching_prototype(self):
        self.assertGreater(C.color_score((230, 230, 230), "白色"), C.color_score((30, 30, 30), "白色"))

    def test_position_score_left_right_center(self):
        self.assertGreater(C.position_score(100, 300, 1000, 600, "左侧"), C.position_score(800, 300, 1000, 600, "左侧"))
        self.assertGreater(C.position_score(900, 300, 1000, 600, "右侧"), C.position_score(100, 300, 1000, 600, "右侧"))
        self.assertGreater(C.position_score(500, 300, 1000, 600, "中央"), C.position_score(900, 300, 1000, 600, "中央"))

    def test_crop_path_is_slugged(self):
        p = C.crop_path("b5-47", 3, "白色SUV（比亚迪）")
        self.assertIn("b5-47", p)
        self.assertTrue(p.endswith(".jpg"))
        self.assertNotIn("（", p)


if __name__ == "__main__":
    unittest.main(verbosity=2)
