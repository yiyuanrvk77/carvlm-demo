# -*- coding: utf-8 -*-
import os, sys, unittest
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import geometry as G


class TestHomography(unittest.TestCase):
    def test_identity_square(self):
        src = [(0, 0), (1, 0), (1, 1), (0, 1)]
        dst = [(0, 0), (2.4, 0), (2.4, 5.3), (0, 5.3)]
        H = G.homography(src, dst)
        out = G.apply_h(H, [(0.5, 0.5)])
        self.assertAlmostEqual(out[0][0], 1.2, places=3)
        self.assertAlmostEqual(out[0][1], 2.65, places=3)


class TestPoly(unittest.TestCase):
    def test_area(self):
        sq = np.array([[0, 0], [2, 0], [2, 2], [0, 2]], dtype=float)
        self.assertAlmostEqual(G.poly_area(sq), 4.0)

    def test_clip_half(self):
        subj = [(-1, 0), (1, 0), (1, 2), (-1, 2)]
        clip = [(0, 0), (2, 0), (2, 2), (0, 2)]
        inter = G.clip(subj, clip)
        self.assertAlmostEqual(G.poly_area(inter), 2.0, places=3)


class TestSolve(unittest.TestCase):
    def test_inside(self):
        # 1px = 1cm：车位 2.4m x 5.3m，车宽 1.7m、轴距 2.9m
        slot = [(0, 0), (240, 0), (240, 530), (0, 530)]
        wheels = [(35, 480), (205, 480), (35, 190), (205, 190)]
        r = G.solve(slot, wheels)
        self.assertEqual(r['status'], 'ok')
        self.assertFalse(r['boundary_cross'])

    def test_crossing(self):
        slot = [(0, 0), (240, 0), (240, 530), (0, 530)]
        # 轮点整体左移 60px = 0.6m，左轮出界
        wheels = [(-25, 480), (145, 480), (-25, 190), (145, 190)]
        r = G.solve(slot, wheels)
        self.assertEqual(r['status'], 'ok')
        self.assertTrue(r['boundary_cross'])
        self.assertAlmostEqual(r['max_overrun_m'], 0.25, places=1)

    def test_incomplete_points(self):
        self.assertEqual(G.solve([(0, 0)], [])['reject_reason'], 'points_incomplete')


if __name__ == '__main__':
    unittest.main(verbosity=2)