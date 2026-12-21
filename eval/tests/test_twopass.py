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


class TestLongVideo(unittest.TestCase):
    """长视频切片：不跑 ffmpeg 也能验的纯逻辑（分块、窗合并、取前 N）。"""

    def test_merge_windows_merges_overlap_and_takes_top(self):
        wins = [{"start": 0.0, "end": 2.0, "peak": 1.0, "score": 0.1},
                {"start": 1.5, "end": 3.5, "peak": 2.6, "score": 0.9},
                {"start": 10.0, "end": 12.0, "peak": 11.0, "score": 0.5}]
        merged = T._merge_windows(wins, max_windows=3)
        self.assertEqual(len(merged), 2)
        self.assertEqual(merged[0]["start"], 0.0)
        self.assertEqual(merged[0]["end"], 3.5)
        self.assertEqual(merged[0]["score"], 0.9)
        self.assertEqual(merged[1]["start"], 10.0)

    def test_merge_windows_limits_count(self):
        wins = [{"start": i * 5.0, "end": i * 5.0 + 1.0, "peak": i * 5.0, "score": i / 10.0}
                for i in range(6)]
        merged = T._merge_windows(wins, max_windows=2)
        self.assertEqual(len(merged), 2)
        self.assertEqual([w["start"] for w in merged], [20.0, 25.0])  # 分最高的两个，按时间排序

    def test_long_plan_scans_every_chunk(self):
        calls, old_scan, old_peaks = [], T.scan, T.peaks
        def fake_scan(path, fps=6.0, max_sec=95.0, start_s=0.0):
            calls.append((start_s, round(max_sec, 1)))
            return {"diffs": [], "cuts": [], "fps": fps, "n": 0}
        def fake_peaks(m, top_k=6, **kw):
            return [(5.0, 0.5)]  # 每块都在第 5s 有一个峰
        T.scan, T.peaks = fake_scan, fake_peaks
        try:
            out = T.long_plan("x.mp4", 200.0, chunk_s=90.0, max_windows=3)
        finally:
            T.scan, T.peaks = old_scan, old_peaks
        self.assertEqual([c[0] for c in calls], [0.0, 90.0, 180.0])
        self.assertEqual(out["chunks"], 3)
        starts = [w["start"] for w in out["windows"]]
        self.assertEqual(starts, [4.2, 94.2, 184.2])

    def test_long_plan_clamps_window_to_chunk(self):
        old_scan, old_peaks = T.scan, T.peaks
        def fake_scan(path, fps=6.0, max_sec=95.0, start_s=0.0):
            return {"diffs": [], "cuts": [], "fps": fps, "n": 0}
        def fake_peaks(m, top_k=6, **kw):
            return [(0.1, 0.5)]  # 贴块开头，窗口不能跑到前一块里
        T.scan, T.peaks = fake_scan, fake_peaks
        try:
            out = T.long_plan("x.mp4", 200.0, chunk_s=90.0, max_windows=3)
        finally:
            T.scan, T.peaks = old_scan, old_peaks
        for w in out["windows"]:
            self.assertGreaterEqual(w["start"], 0)
            self.assertLess(w["start"], w["end"])


if __name__ == '__main__':
    unittest.main()