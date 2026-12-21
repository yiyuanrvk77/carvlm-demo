import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import vote as V


class TestVote(unittest.TestCase):
    def test_majority_yes(self):
        ex = [[{"type": "压线"}], [], [{"type": "压线"}]]
        keep, st = V.apply([{}, {}, {}], ex)
        self.assertEqual(keep, ["压线"])
        self.assertTrue(st["has_violation"])
        self.assertEqual(st["need"], 2)

    def test_minority_type_dropped(self):
        ex = [[{"type": "压线"}], [{"type": "堵通道"}], [{"type": "压线"}]]
        keep, st = V.apply([{}, {}, {}], ex)
        self.assertEqual(keep, ["压线"])
        self.assertEqual(st["type_votes"]["堵通道"], 1)

    def test_two_of_three_no_violation(self):
        ex = [[{"type": "压线"}], [], []]
        keep, st = V.apply([{}, {}, {}], ex)
        self.assertEqual(keep, [])
        self.assertFalse(st["has_violation"])


if __name__ == "__main__":
    unittest.main()