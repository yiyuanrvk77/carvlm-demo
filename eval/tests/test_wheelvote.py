# -*- coding: utf-8 -*-
"""wheel_line 多数票测试。"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import wheelvote as W  # noqa: E402


def a(entries, rel="unknown"):
    return {"geometry": {"wheel_line": entries, "boundary_relation": rel}}


class TestWheelVote(unittest.TestCase):
    def test_majority_kept(self):
        x = {"wheel": "右前", "line": "车位边线", "side": "线外", "frame": 3}
        y = {"wheel": "左后", "line": "通道线", "side": "线内", "frame": 5}
        merged, st = W.merge([a([x]), a([x]), a([y])])
        self.assertEqual(st["kept"], 1)
        self.assertEqual(st["relation"], "crossing")
        self.assertEqual(merged["geometry"]["wheel_line"][0]["wheel"], "右前")

    def test_no_majority_drops(self):
        x = {"wheel": "右前", "line": "车位边线", "side": "线外", "frame": 3}
        y = {"wheel": "左后", "line": "通道线", "side": "线内", "frame": 5}
        merged, st = W.merge([a([x]), a([y]), a([])])
        self.assertEqual(st["kept"], 0)
        self.assertEqual(merged["geometry"]["wheel_line"], [])

    def test_inside_relation(self):
        x = {"wheel": "左前", "line": "车位边线", "side": "线内", "frame": 2}
        _, st = W.merge([a([x]), a([x])])
        self.assertEqual(st["relation"], "inside")


if __name__ == '__main__':
    unittest.main()