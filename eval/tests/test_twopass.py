# -*- coding: utf-8 -*-
"""两遍式抽帧的离线测试：不调模型，只验证切窗、抽帧、去重、分组。"""
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import frames as F  # noqa: E402
import twopass as T  # noqa: E402


def make_video(path, seconds=8):
    import subprocess
    subprocess.run([F.ffmpeg_exe(), '-hide_banner', '-loglevel', 'error', '-y',
                    '-f', 'lavfi', '-i', 'testsrc=size=320x240:rate=25:duration=%d' % seconds,
                    '-pix_fmt', 'yuv420p', path], check=True, capture_output=True)
    return path


class TestTwoPass(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='tp-')
        self.vid = make_video(os.path.join(self.tmp, 'v.mp4'))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_plan_windows_within_bounds(self):
        info = F.probe(self.vid)
        plan = T.plan_windows(self.vid, info['duration_s'], max_windows=3)
        self.assertLessEqual(len(plan['windows']), 3)
        for w in plan['windows']:
            self.assertGreaterEqual(w['start'], 0)
            self.assertLessEqual(w['end'], info['duration_s'] + 0.05)
            self.assertLess(w['start'], w['end'])

    def test_build_frames_ordered_and_bounded(self):
        info = F.probe(self.vid)
        tw = T.build(self.vid, info['duration_s'], os.path.join(self.tmp, 'out'),
                     max_windows=3, fine_fps=3.0, per_window=6)
        times = [t for t, _ in tw['frames']]
        self.assertEqual(times, sorted(times))
        self.assertLessEqual(len(times), 3 * 6 + 2)
        for t, p in tw['frames']:
            self.assertTrue(os.path.exists(p))
            self.assertLessEqual(t, info['duration_s'] + 0.1)
        for a, b in tw['groups']:
            self.assertGreaterEqual(b - a, 3)

    def test_reextract_clears_stale_frames(self):
        out = os.path.join(self.tmp, 'w')
        got1 = T.extract_window(self.vid, 0.0, 1.0, out, fps=3.0, max_frames=4)
        self.assertTrue(got1)
        n1 = len([f for f in os.listdir(out) if f.endswith('.jpg')])
        # 塞一张上一轮的残留，重抽后必须被清掉
        open(os.path.join(out, 'f99_999.jpg'), 'wb').close()
        got2 = T.extract_window(self.vid, 0.0, 1.0, out, fps=3.0, max_frames=4)
        n2 = len([f for f in os.listdir(out) if f.endswith('.jpg')])
        self.assertEqual(n1, n2)


if __name__ == '__main__':
    unittest.main()