import os, sys, unittest
from types import SimpleNamespace
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import run as R


class TestMaasFrameFallback(unittest.TestCase):
    def test_missing_task_is_no_frames_not_crash(self):
        rec = {}
        args = SimpleNamespace(out="tmp", maas_ak="x", videos="tmp", min_frames=6)
        got = R.frames_from_maas({"id": "x1", "maas_task": None}, args, rec)
        self.assertIsNone(got)
        self.assertEqual(rec.get("status"), "no_frames")


if __name__ == "__main__":
    unittest.main()