# -*- coding: utf-8 -*-
"""复核队列判定测试。"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import review as R  # noqa: E402


def a(geom=None, facts=None, conf=0.8):
    return {"geometry": geom or {}, "facts": facts or [], "confidence": conf}


class TestReview(unittest.TestCase):
    def test_clean_not_flagged(self):
        x = a({"slot_lines_visible": True, "boundary_relation": "crossing",
               "wheel_line": [{"wheel": "右前", "line": "车位边线", "side": "线外"}]})
        self.assertFalse(R.assess(x)["uncertain"])

    def test_slot_visible_without_wheel(self):
        x = a({"slot_lines_visible": True}, [{"quote": "车辆停在两个车位之间"}])
        self.assertIn("slot_visible_no_wheel_line", R.assess(x)["reasons"])

    def test_side_conflict(self):
        x = a({"wheel_line": [{"wheel": "左前", "line": "车位边线", "side": "线上"},
                                {"wheel": "左前", "line": "车位边线", "side": "线内"}]})
        self.assertTrue(any(r.startswith("side_conflict") for r in R.assess(x)["reasons"]))

    def test_relation_vs_evidence(self):
        x = a({"boundary_relation": "crossing",
               "wheel_line": [{"wheel": "左前", "line": "车位边线", "side": "线内"}]})
        self.assertIn("relation_vs_evidence", R.assess(x)["reasons"])

    def test_keyword_without_wheel(self):
        x = a({}, [{"quote": "车尾压在斑马线上"}])
        self.assertIn("keyword_without_wheel_line", R.assess(x)["reasons"])

    def test_parking_type_uncertain_on_divider_line(self):
        # 车位分隔线 线上：类型可能是压线也可能是占位，入队人工定
        x = a({"slot_lines_visible": True,
               "wheel_line": [{"wheel": "左后", "line": "车位分隔线", "side": "线上", "frame": 6}]})
        self.assertIn("parking_type_uncertain", R.assess(x)["reasons"])

    def test_edge_line_not_flagged_as_parking_uncertain(self):
        x = a({"slot_lines_visible": True,
               "wheel_line": [{"wheel": "左前", "line": "车位边线", "side": "线上", "frame": 1}]})
        self.assertNotIn("parking_type_uncertain", R.assess(x)["reasons"])

    def test_crosswalk_flagged_for_review(self):
        x = a({"wheel_line": [{"wheel": "左后", "line": "斑马线", "side": "线内"}]})
        self.assertIn("crosswalk_inside", R.assess(x)["reasons"])

    def test_low_confidence_only_with_wheel_line(self):
        # 没有 wheel_line 的纯低置信是噪音，不入队
        self.assertNotIn("low_confidence", R.assess(a({}, [], 0.3))["reasons"])
        self.assertIn("low_confidence", R.assess(
            a({"wheel_line": [{"wheel": "左后", "line": "车位边线", "side": "线上"}]}, [], 0.3))["reasons"])


if __name__ == '__main__':
    unittest.main()