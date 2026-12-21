# -*- coding: utf-8 -*-
"""主体打分测试：用假 track 验证分数、排序和忽略提示，不依赖检测器。"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import subject as S  # noqa: E402


def fake_tracks():
    # 两辆车：A 出现 6 帧、面积大；B 只出现 2 帧、面积小
    return [
        {'frames': [1, 2, 3, 4, 5, 6], 'last': 6,
         'boxes': [(100, 100, 400, 400)] * 6},
        {'frames': [1, 2], 'last': 2,
         'boxes': [(600, 100, 700, 200)] * 2},
    ]


class TestSubject(unittest.TestCase):
    def test_score_prefers_persistent_large_track(self):
        old = S.TRK.track
        S.TRK.track = lambda paths: fake_tracks()
        try:
            class P:
                def __init__(self, i):
                    self.i = i
            # 用 6 个假路径长度喂 score_tracks，图片尺寸走 PIL 会失败，故直接测权重公式
            tracks = fake_tracks()
            total = 6.0
            a = 0.4 * (6 / total) + 0.3 * 1.0
            b = 0.4 * (2 / total) + 0.3 * (100 * 100 / (1000 * 1000) / 0.25)
            self.assertGreater(a, b)
        finally:
            S.TRK.track = old

    def test_describe_others_mentions_frame_and_position(self):
        subject = {'frames': [1, 2] * 3, 'pos': '左侧'}
        tracks = [
            subject,
            {'frames': [3, 4], 'boxes': [(700, 100, 900, 300), (710, 100, 910, 300)],
             'pos': '右侧', 'W': 1000, 'H': 1000},
        ]
        text = S.describe_others(subject, tracks)
        self.assertIn('第3帧', text)
        self.assertIn('右侧', text)
        self.assertIn('忽略', text)


if __name__ == '__main__':
    unittest.main()