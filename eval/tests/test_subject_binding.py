# -*- coding: utf-8 -*-
"""A1 主体绑定探针：格式校验、车位号抽取、车辆指称与归属级别。"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import subject_binding_probe as SB  # noqa: E402


class TestPlate(unittest.TestCase):
    def test_valid_partial_noise(self):
        text = "前车京A·12345，另一台沪B·67890，噪声见WORLD，残缺粤A 1234"
        rows = SB.find_plates(text)
        valid = [r["norm"] for r in rows if r["strength"] == "valid"]
        partial = [r["norm"] for r in rows if r["strength"] == "partial"]
        self.assertEqual(valid, ["京A12345", "沪B67890"])
        self.assertEqual(partial, ["粤A1234"])
        self.assertFalse(any("WORLD" in r["raw"] for r in rows))

    def test_loose_regex_catches_what_strict_rejects(self):
        loose = SB.find_plates("画面可见见WORLD和光MINIEV", loose=True)
        strict = SB.find_plates("画面可见见WORLD和光MINIEV")
        self.assertEqual(len(loose), 2)
        self.assertEqual(strict, [])


class TestSlot(unittest.TestCase):
    def test_explicit_slot_patterns(self):
        text = "停在编号03的车位内；前方191、192号泊位；车位编号05；编号 07 的露天车位"
        vals = sorted({h["value"] for h in SB.find_slots(text)}, key=int)
        self.assertEqual(vals, ["3", "5", "7", "191", "192"])

    def test_no_false_slot_from_generic_numbers(self):
        self.assertEqual(SB.find_slots("2026-11-27 00:16:25 车速 130 km/h 20°"), [])


class TestMentions(unittest.TestCase):
    def test_plate_phrase_is_not_a_vehicle(self):
        ms = SB.vehicle_mentions("车头绿色新能源车牌清晰可读为京A·12345，银灰色理想SUV静止停放")
        labels = [m["label"] for m in ms]
        self.assertIn("银灰色理想SUV", labels)
        self.assertFalse(any("新能源车" in x for x in labels))

    def test_brand_as_vehicle_and_anaphor(self):
        self.assertTrue(SB.vehicle_mentions("深灰色丰田的车牌为沪B·67890"))
        self.assertTrue(SB.vehicle_mentions("该车辆悬挂绿色新能源车牌"))
        self.assertEqual(SB.vehicle_mentions("各车辆均正常排队"), [])


class TestAttribution(unittest.TestCase):
    def test_clause_subject_is_direct(self):
        text = "前方白色SUV车牌京A·12345清晰可见"
        ms = SB.vehicle_mentions(text)
        p = SB.find_plates(text)[0]
        label, level = SB.attribution_for(text, ms, p["start"])
        self.assertEqual(level, "clause")
        self.assertIn("白色SUV", label)

    def test_multi_subject_signal_clause_is_only_nearest(self):
        text = "拍摄车辆跟随前方白色SUV，本车仍压线，车牌清晰可辨识为粤A 1234"
        ms = SB.vehicle_mentions(text)
        p = SB.find_plates(text)[0]
        _, level = SB.attribution_for(text, ms, p["start"])
        self.assertEqual(level, "sentence_nearest")

    def test_note_line_has_no_subject(self):
        text = "ddpai min2S 2026-11-27 00:16:25 粤A 1234"
        self.assertEqual(SB.vehicle_mentions(text), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
