# -*- coding: utf-8 -*-
"""A4 三档判档函数单测。"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import claim_tier as CT  # noqa: E402


class TestClaimTier(unittest.TestCase):
    def test_confirmed_requires_all_three(self):
        tier, reasons = CT.assign_tier(subject_evidence=True, binding=True, geometry=True, multi_frame=True)
        self.assertEqual(tier, "可确认")
        self.assertEqual(len(reasons), 3)

    def test_binding_without_geometry_is_suspected(self):
        tier, _ = CT.assign_tier(subject_evidence=True, binding=True, geometry=False, multi_frame=True)
        self.assertEqual(tier, "疑似")

    def test_only_vlm_is_suspected(self):
        tier, _ = CT.assign_tier(subject_evidence=True, binding=False, geometry=False, multi_frame=False)
        self.assertEqual(tier, "疑似")

    def test_conflict_overrides_everything(self):
        tier, reasons = CT.assign_tier(subject_evidence=True, binding=True, geometry=True, multi_frame=True, conflict=True)
        self.assertEqual(tier, "无法确认")
        self.assertIn("主体冲突未解决", reasons)

    def test_platform_contradiction_is_unconfirmed(self):
        tier, _ = CT.assign_tier(subject_evidence=True, binding=True, geometry=True, multi_frame=True, platform_contradiction=True)
        self.assertEqual(tier, "无法确认")

    def test_no_subject_is_unconfirmed(self):
        tier, _ = CT.assign_tier(subject_evidence=False, binding=False, geometry=False, multi_frame=False)
        self.assertEqual(tier, "无法确认")

    def test_export_keeps_binary_column(self):
        row = CT.export_row({"claim_id": "c1", "text": "x", "source": "visual", "source_type": "visual"},
                           {"binding": "plate", "geometry": True, "multi_frame": True}, "原二值", "可确认", ["ok"])
        self.assertEqual(row["binary_verdict"], "原二值")
        self.assertEqual(row["tier"], "可确认")


if __name__ == "__main__":
    unittest.main(verbosity=2)
