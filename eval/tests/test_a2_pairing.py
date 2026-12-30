# -*- coding: utf-8 -*-
"""A2 成对图片消息与两臂输入校验。"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import a2_input_manifest as A2M  # noqa: E402
import prompts as P  # noqa: E402


class TestPairedMessages(unittest.TestCase):
    def test_crop_follows_same_frame_panorama(self):
        frames = [(1, 0.0, "FRAME1"), (2, 1.0, "FRAME2")]
        pairs = [{"frame_no": 1, "label": "白色SUV crop", "data_url": "CROP1"}]
        msgs = P.build_v11_summary_messages_v21_paired(frames, "evidence", "", pairs)
        content = msgs[1]["content"]
        urls = [x["image_url"]["url"] for x in content if x.get("type") == "image_url"]
        self.assertEqual(urls, ["FRAME1", "CROP1", "FRAME2"])
        texts = [x.get("text", "") for x in content if x.get("type") == "text"]
        joined = "\n".join(texts)
        self.assertIn("[全景] 帧1", joined)
        self.assertIn("[主体crop｜与上一张全景成帧1成对]", joined)
        self.assertIn("不得把 crop 当作独立帧", joined)

    def test_pair_must_have_panorama(self):
        frames = [(1, 0.0, "FRAME1")]
        with self.assertRaises(ValueError):
            P.build_v11_summary_messages_v21_paired(frames, "evidence", "", [{"frame_no": 99, "label": "x", "data_url": "CROP"}])


class TestManifestValidation(unittest.TestCase):
    def test_valid_pairing(self):
        pano = [{"frame_index": 1, "path": "a.jpg", "ready": True}]
        a = [{"case_id": "c1", "panorama": pano, "pairs": []}]
        b = [{"case_id": "c1", "panorama": pano, "pairs": [{"frame_index": 1}]}]
        self.assertEqual(A2M.validate(a, b), [])

    def test_pair_frame_must_be_in_panorama(self):
        pano = [{"frame_index": 1, "path": "a.jpg", "ready": True}]
        a = [{"case_id": "c1", "panorama": pano, "pairs": []}]
        b = [{"case_id": "c1", "panorama": pano, "pairs": [{"frame_index": 3}]}]
        issues = A2M.validate(a, b)
        self.assertTrue(any("not in panorama" in x for x in issues))

    def test_a_arm_must_not_have_pairs(self):
        pano = [{"frame_index": 1, "path": "a.jpg", "ready": True}]
        a = [{"case_id": "c1", "panorama": pano, "pairs": [{"frame_index": 1}]}]
        b = [{"case_id": "c1", "panorama": pano, "pairs": [{"frame_index": 1}]}]
        self.assertTrue(any("A arm has crop pairs" in x for x in A2M.validate(a, b)))


class TestSubjectDedupe(unittest.TestCase):
    def test_generic_dropped_when_specific_exists(self):
        self.assertEqual(A2M.dedupe_subjects(["该车辆", "白色斯柯达车辆"]), ["白色斯柯达车辆"])

    def test_same_subject_variants_merge(self):
        out = A2M.dedupe_subjects(["浅绿色SUV", "浅绿色比亚迪SUV"])
        self.assertEqual(len(out), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
