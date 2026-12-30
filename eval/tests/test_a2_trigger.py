# -*- coding: utf-8 -*-
"""A2 触发规则单测。"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import a2_trigger_windows as A2  # noqa: E402


class TestTriggers(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(A2.detect_triggers([]), [])

    def test_t1_multi_subject(self):
        groups = [{"signal_type": "plate", "value": "京A12345", "subject_candidates": [{"label": "白色SUV", "n": 1}, {"label": "黑色轿车", "n": 1}]}]
        self.assertIn("T1_主体多候选", A2.detect_triggers(groups))

    def test_t2_weak(self):
        groups = [{"signal_type": "plate", "value": "京A12345", "subject_candidates": [], "verdict": "弱归属（仅最近主体）"}]
        self.assertIn("T2_弱归属", A2.detect_triggers(groups))

    def test_t3_slot(self):
        groups = [{"signal_type": "slot", "value": "3", "display": "3号", "subject_candidates": []}]
        self.assertEqual(A2.detect_triggers(groups), ["T3_车位号"])

    def test_t4_multi_plate_values(self):
        groups = [{"signal_type": "plate", "value": "京A12345"}, {"signal_type": "plate", "value": "沪B67890"}]
        self.assertIn("T4_同案多号牌值", A2.detect_triggers(groups))

    def test_mask_keeps_shape(self):
        out = A2.mask_plate("京A·12345")
        self.assertTrue(out.startswith("京A·"))
        self.assertEqual(len(out), len("京A·12345"))
        self.assertIn("*", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
