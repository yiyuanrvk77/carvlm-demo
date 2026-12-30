# -*- coding: utf-8 -*-
"""A2 crop 复核页、决策回写与 manifest 状态处理测试（不跑模型、不调用 ONNX）。"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import a2_generate_crops as A2G  # noqa: E402
import a2_input_manifest as A2M  # noqa: E402
import apply_a2_crop_reviews as APPLY  # noqa: E402
import build_a2_crop_review as BUILD  # noqa: E402


def _save_img(path, color=(120, 120, 120), size=(320, 200)):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.new("RGB", size, color).save(path)


def _item_by_key(data, key):
    return next((v for v in data["crops"].values() if APPLY.candidate_key(v) == key), None)


def _sha_for(data, root, key):
    item = _item_by_key(data, key)
    if not item:
        return "0" * 64
    return APPLY.crop_sha256(os.path.join(root, item["crop_path"]))


def _payload_for(data, root, decisions, reviewer="复核人A", candidates_generated_at=None):
    resolved = {}
    for key, value in decisions.items():
        d = dict(value)
        d.setdefault("note", "")
        if "crop_sha256" not in d:
            d["crop_sha256"] = _sha_for(data, root, key)
        resolved[key] = d
    return {
        "schema_version": 2,
        "generated_at": "2026-12-30T12:30:00+00:00",
        "reviewer": reviewer,
        "candidates_generated_at": candidates_generated_at if candidates_generated_at is not None else data.get("generated_at", ""),
        "decisions": resolved,
    }


class TestBuildReviewPage(unittest.TestCase):
    def test_embeds_images_unique_radio_groups_and_initial_review(self):
        with tempfile.TemporaryDirectory() as td:
            crop1 = os.path.join(td, "crops", "a.jpg")
            crop2 = os.path.join(td, "crops", "b.jpg")
            pano = os.path.join(td, "frames", "p.jpg")
            _save_img(crop1, (200, 20, 20), (160, 100))
            _save_img(crop2, (20, 20, 200), (160, 100))
            _save_img(pano, (10, 10, 10), (640, 360))
            data = {"generated_at": "2026-12-30T12:00:00+00:00", "crops": {
                "k1": {"case_id": "b5-47", "frame_index": 1, "subject_label": "白色SUV（比亚迪）",
                       "status": "candidate_needs_review", "crop_path": "crops/a.jpg",
                       "selected_box": [10, 20, 100, 70], "selected_score": 0.6431,
                       "hints": {"color": "白色", "position": ""}, "detector_meta": {"mode": "full_conf"},
                       "top_candidates": [{"box": [1, 2, 3, 4]}], "panorama_path": "frames/p.jpg"},
                "k2": {"case_id": "b5-55", "frame_index": 2, "subject_label": "黑色MPV",
                       "status": "rejected", "review": {"decision": "rejected", "note": "裁到相邻车 <x>"},
                       "crop_path": "crops/b.jpg", "panorama_path": "", "selected_box": [1, 2, 3, 4],
                       "selected_score": 0.3, "hints": {}, "detector_meta": {}, "top_candidates": []},
            }}
            cand = os.path.join(td, "candidates.json")
            out = os.path.join(td, "review.html")
            with open(cand, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
            with mock.patch.object(BUILD, "ROOT", td):
                with contextlib.redirect_stdout(io.StringIO()):
                    rc = BUILD.main(["--candidates", cand, "--out", out])
            self.assertEqual(rc, 0)
            with open(out, encoding="utf-8") as f:
                text = f.read()
            self.assertEqual(text.count("<article"), 2)
            self.assertEqual(text.count("data:image/jpeg;base64,"), 3)
            self.assertIn("全景不可用", text)
            self.assertEqual(text.count("decision-0"), 3)
            self.assertEqual(text.count("decision-1"), 3)
            self.assertIn("pending\" checked", text)
            self.assertIn("rejected\" checked", text)
            self.assertIn("裁到相邻车 &lt;x&gt;", text)
            self.assertNotIn(td, text)
            self.assertIn("applyState(load())", text)
            self.assertIn("applyState({})", text)
            self.assertIn("data-candidates-generated-at=\"2026-12-30T12:00:00+00:00\"", text)
            self.assertIn("id=\"reviewer\"", text)
            self.assertIn("data-crop-sha256=\"" + BUILD.crop_sha256(crop1) + "\"", text)
            self.assertIn("data-crop-sha256=\"" + BUILD.crop_sha256(crop2) + "\"", text)
            self.assertIn("schema_version: 2", text)
            self.assertIn("candidates_generated_at: candidatesGeneratedAt", text)
            self.assertIn("crop_sha256: c.dataset.cropSha256", text)


class TestApplyReviewDecisions(unittest.TestCase):
    def _fixture(self, td):
        crops = {}
        for idx, label in enumerate(["车A", "车B", "车C", "车D"], 1):
            rel = "crops/%d.jpg" % idx
            _save_img(os.path.join(td, rel), (40 * idx, 80, 120), (80, 60))
            crops["k%d" % idx] = {"case_id": "c1", "frame_index": idx, "subject_label": label,
                                   "status": "candidate_needs_review", "crop_path": rel}
        return {"generated_at": "2026-12-30T12:00:00+00:00", "stats": {}, "crops": crops}

    def test_updates_statuses_and_leaves_unmentioned_untouched(self):
        with tempfile.TemporaryDirectory() as td:
            data = self._fixture(td)
            payload = _payload_for(data, td, {
                "c1|1|车A": {"decision": "approved", "note": "主体正确"},
                "c1|2|车B": {"decision": "rejected", "note": "裁到相邻车"},
                "c1|3|车C": {"decision": "pending", "note": "再看看"},
            })
            updated, summary = APPLY.apply_decisions(data, payload, root=td, applied_at="2026-12-30T13:00:00+00:00")
            self.assertEqual(data["crops"]["k1"]["status"], "candidate_needs_review")
            self.assertEqual(updated["crops"]["k1"]["status"], "ready")
            self.assertEqual(updated["crops"]["k1"]["review"]["note"], "主体正确")
            self.assertEqual(updated["crops"]["k1"]["review"]["reviewer"], "复核人A")
            self.assertEqual(updated["crops"]["k1"]["review"]["crop_sha256"], _sha_for(data, td, "c1|1|车A"))
            self.assertEqual(updated["crops"]["k1"]["review"]["candidates_generated_at"], data["generated_at"])
            self.assertEqual(updated["crops"]["k1"]["review"]["decisions_generated_at"], payload["generated_at"])
            self.assertEqual(updated["crops"]["k2"]["status"], "rejected")
            self.assertEqual(updated["crops"]["k3"]["status"], "candidate_needs_review")
            self.assertEqual(updated["crops"]["k3"]["review"]["decision"], "pending")
            self.assertEqual(updated["crops"]["k4"]["status"], "candidate_needs_review")
            self.assertNotIn("review", updated["crops"]["k4"])
            self.assertEqual(summary["counts"], {"approved": 1, "rejected": 1, "pending": 1, "unchanged": 1})
            self.assertEqual(summary["status_counts"], {"candidate_needs_review": 2, "ready": 1, "rejected": 1})
            self.assertEqual(summary["reviewer"], "复核人A")
            self.assertEqual(summary["candidates_generated_at"], data["generated_at"])
            self.assertEqual(updated["review_applied_at"], "2026-12-30T13:00:00+00:00")

    def test_pending_can_reopen_a_rejected_candidate(self):
        with tempfile.TemporaryDirectory() as td:
            data = self._fixture(td)
            first = _payload_for(data, td, {"c1|1|车A": {"decision": "rejected", "note": "框错"}})
            updated, _ = APPLY.apply_decisions(data, first, root=td)
            self.assertEqual(updated["crops"]["k1"]["status"], "rejected")
            second = _payload_for(updated, td, {"c1|1|车A": {"decision": "pending", "note": "待重审"}})
            reopened, _ = APPLY.apply_decisions(updated, second, root=td)
            self.assertEqual(reopened["crops"]["k1"]["status"], "candidate_needs_review")
            self.assertEqual(reopened["crops"]["k1"]["review"]["decision"], "pending")
            self.assertEqual(reopened["crops"]["k1"]["review"]["note"], "待重审")

    def test_unknown_key_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            data = self._fixture(td)
            payload = _payload_for(data, td, {"c9|9|不存在": {"decision": "approved"}})
            with self.assertRaises(APPLY.ReviewApplyError):
                APPLY.apply_decisions(data, payload, root=td)
            self.assertEqual(data["crops"]["k1"]["status"], "candidate_needs_review")

    def test_invalid_decision_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            data = self._fixture(td)
            payload = _payload_for(data, td, {"c1|1|车A": {"decision": "maybe"}})
            with self.assertRaises(APPLY.ReviewApplyError):
                APPLY.apply_decisions(data, payload, root=td)

    def test_approved_requires_existing_crop_file(self):
        with tempfile.TemporaryDirectory() as td:
            data = self._fixture(td)
            payload = _payload_for(data, td, {"c1|1|车A": {"decision": "approved"}})
            os.remove(os.path.join(td, "crops", "1.jpg"))
            with self.assertRaises(APPLY.ReviewApplyError):
                APPLY.apply_decisions(data, payload, root=td)
            self.assertEqual(data["crops"]["k1"]["status"], "candidate_needs_review")

    def test_candidate_generation_mismatch_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            data = self._fixture(td)
            payload = _payload_for(data, td, {"c1|1|车A": {"decision": "approved"}},
                                  candidates_generated_at="2026-12-30T11:59:59+00:00")
            with self.assertRaises(APPLY.ReviewApplyError):
                APPLY.apply_decisions(data, payload, root=td)
            self.assertEqual(data["crops"]["k1"]["status"], "candidate_needs_review")

    def test_crop_hash_mismatch_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            data = self._fixture(td)
            payload = _payload_for(data, td, {"c1|1|车A": {"decision": "approved"}})
            _save_img(os.path.join(td, "crops", "1.jpg"), (250, 10, 10), (80, 60))
            with self.assertRaises(APPLY.ReviewApplyError):
                APPLY.apply_decisions(data, payload, root=td)
            self.assertEqual(data["crops"]["k1"]["status"], "candidate_needs_review")

    def test_reviewer_required(self):
        with tempfile.TemporaryDirectory() as td:
            data = self._fixture(td)
            payload = _payload_for(data, td, {"c1|1|车A": {"decision": "approved"}}, reviewer="   ")
            with self.assertRaises(APPLY.ReviewApplyError):
                APPLY.apply_decisions(data, payload, root=td)

    def test_legacy_schema_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            data = self._fixture(td)
            payload = _payload_for(data, td, {"c1|1|车A": {"decision": "approved"}})
            payload["schema_version"] = 1
            with self.assertRaises(APPLY.ReviewApplyError):
                APPLY.apply_decisions(data, payload, root=td)

    def test_cli_dry_run_then_write(self):
        with tempfile.TemporaryDirectory() as td:
            data = self._fixture(td)
            cand = os.path.join(td, "candidates.json")
            dec = os.path.join(td, "decisions.json")
            out = os.path.join(td, "applied.json")
            with open(cand, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
            payload = _payload_for(data, td, {"c1|1|车A": {"decision": "approved", "note": "ok"}})
            with open(dec, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False)
            with mock.patch.object(APPLY, "ROOT", td):
                with contextlib.redirect_stdout(io.StringIO()):
                    rc1 = APPLY.main([dec, "--candidates", cand, "--out", out, "--dry-run"])
                self.assertEqual(rc1, 0)
                self.assertFalse(os.path.exists(out))
                with contextlib.redirect_stdout(io.StringIO()):
                    rc2 = APPLY.main([dec, "--candidates", cand, "--out", out])
                self.assertEqual(rc2, 0)
            with open(out, encoding="utf-8") as f:
                applied = json.load(f)
            self.assertEqual(applied["crops"]["k1"]["status"], "ready")
            self.assertEqual(applied["review_summary"]["reviewer"], "复核人A")
            with open(cand, encoding="utf-8") as f:
                original = json.load(f)
            self.assertEqual(original["crops"]["k1"]["status"], "candidate_needs_review")


class TestManifestReviewedCropStates(unittest.TestCase):
    def test_crop_candidates_loads_pending_ready_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            cand = os.path.join(td, "candidates.json")
            items = {}
            for suffix, status in (("p", "candidate_needs_review"), ("a", "ready"), ("r", "rejected")):
                rel = "crops/%s.jpg" % suffix
                _save_img(os.path.join(td, rel), (90, 90, 90), (60, 40))
                items[suffix] = {"case_id": "c1", "frame_index": 1, "subject_label": "车" + suffix,
                                 "status": status, "crop_path": rel, "selected_box": [1, 2, 3, 4],
                                 "review": {"decision": status, "note": "n-" + suffix}}
            with open(cand, "w", encoding="utf-8") as f:
                json.dump({"crops": items}, f, ensure_ascii=False)
            with mock.patch.object(A2M, "ROOT", td), mock.patch.object(A2M, "CANDIDATES", cand):
                got = {x["subject_label"]: x for x in A2M.crop_candidates({}, "c1")}
            self.assertEqual(got["车p"]["status"], "candidate_needs_review")
            self.assertEqual(got["车a"]["status"], "ready")
            self.assertEqual(got["车r"]["status"], "rejected")
            self.assertEqual(got["车r"]["review"]["note"], "n-r")

    def test_non_ready_pairs_drop_crop_path(self):
        with tempfile.TemporaryDirectory() as td:
            rel = "crops/r.jpg"
            _save_img(os.path.join(td, rel), (90, 90, 90), (60, 40))
            with mock.patch.object(A2M, "ROOT", td):
                pending = A2M.crop_pair_fields({"status": "candidate_needs_review", "path": os.path.join(td, rel),
                                                "review": {"decision": "pending", "note": "看车轮线"}})
                rejected = A2M.crop_pair_fields({"status": "rejected", "path": os.path.join(td, rel),
                                                 "review": {"decision": "rejected", "note": "裁到邻车"}})
                ready = A2M.crop_pair_fields({"status": "ready", "path": os.path.join(td, rel),
                                              "track_id": "t1", "bbox": [1, 2, 3, 4]})
            self.assertEqual(pending["crop_status"], "candidate_needs_review")
            self.assertIsNone(pending["crop_path"])
            self.assertEqual(pending["crop_review"]["note"], "看车轮线")
            self.assertEqual(rejected["crop_status"], "rejected")
            self.assertIsNone(rejected["crop_path"])
            self.assertEqual(rejected["crop_review"]["note"], "裁到邻车")
            self.assertEqual(ready["crop_status"], "ready")
            self.assertEqual(os.path.normpath(ready["crop_path"]), os.path.normpath(rel))
            self.assertEqual(ready["track_id"], "t1")
            self.assertEqual(A2M.crop_pair_fields(None)["crop_status"], "needs_generation")

    def test_validate_blocks_non_ready_path_and_missing_ready_path(self):
        pano = [{"frame_index": 1, "path": "p.jpg", "ready": True}]
        a = [{"case_id": "c1", "panorama": pano, "pairs": []}]
        b = [{"case_id": "c1", "panorama": pano, "pairs": [
            {"frame_index": 1, "crop_status": "rejected", "crop_path": "bad1.jpg"},
            {"frame_index": 1, "crop_status": "candidate_needs_review", "crop_path": "bad2.jpg"},
            {"frame_index": 1, "crop_status": "ready", "crop_path": None},
        ]}]
        issues = A2M.validate(a, b)
        self.assertEqual(sum(1 for x in issues if "non-ready crop still has path" in x), 2)
        self.assertTrue(any("ready crop missing path" in x for x in issues))

    def test_generator_preserves_reviewed_ready_and_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            in_b = os.path.join(td, "inputs_B.jsonl")
            out_json = os.path.join(td, "candidates.json")
            existing = {"generated_at": "2026-12-30T12:00:00+00:00", "stats": {}, "crops": {
                "c1|1|车A": {"case_id": "c1", "frame_index": 1, "subject_label": "车A", "status": "rejected",
                             "crop_path": "x1.jpg", "review": {"decision": "rejected", "note": "bad"}},
                "c1|2|车B": {"case_id": "c1", "frame_index": 2, "subject_label": "车B", "status": "ready",
                             "crop_path": "x2.jpg", "review": {"decision": "approved", "note": "ok"}},
            }}
            with open(out_json, "w", encoding="utf-8") as f:
                json.dump(existing, f, ensure_ascii=False)
            row = {"case_id": "c1", "pairs": [
                {"frame_index": 1, "subject_label": "车A", "crop_status": "rejected"},
                {"frame_index": 2, "subject_label": "车B", "crop_status": "candidate_needs_review"},
            ]}
            with open(in_b, "w", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            with mock.patch.object(A2G, "IN_B", in_b), mock.patch.object(A2G, "OUT_JSON", out_json):
                with contextlib.redirect_stdout(io.StringIO()):
                    rc = A2G.main()
            self.assertEqual(rc, 0)
            with open(out_json, encoding="utf-8") as f:
                updated = json.load(f)
            self.assertEqual(updated["stats"]["already_rejected"], 1)
            self.assertEqual(updated["stats"]["already_ready"], 1)
            self.assertEqual(updated["stats"]["candidate"], 0)
            self.assertEqual(updated["crops"]["c1|1|车A"]["status"], "rejected")
            self.assertEqual(updated["crops"]["c1|2|车B"]["status"], "ready")
            self.assertEqual(updated["crops"]["c1|1|车A"]["review"]["note"], "bad")

    def test_generator_preserves_pending_note_but_not_decision(self):
        with tempfile.TemporaryDirectory() as td:
            pano = os.path.join(td, "pano.jpg")
            _save_img(pano, (80, 80, 80), (320, 200))
            in_b = os.path.join(td, "inputs_B.jsonl")
            out_json = os.path.join(td, "candidates.json")
            existing = {"generated_at": "2026-12-30T12:00:00+00:00", "stats": {}, "crops": {
                "c1|1|车A": {"case_id": "c1", "frame_index": 1, "subject_label": "车A",
                             "status": "candidate_needs_review", "crop_path": "old.jpg",
                             "review": {"decision": "pending", "note": "需要再看车轮线"}},
            }}
            with open(out_json, "w", encoding="utf-8") as f:
                json.dump(existing, f, ensure_ascii=False)
            row = {"case_id": "c1", "pairs": [{"frame_index": 1, "subject_label": "车A",
                                               "crop_status": "candidate_needs_review",
                                               "panorama_path": "pano.jpg"}]}
            with open(in_b, "w", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            boxes = [[20, 20, 180, 140, 0.9, "car"]]
            with mock.patch.object(A2G, "IN_B", in_b), mock.patch.object(A2G, "OUT_JSON", out_json), \
                    mock.patch.object(A2G, "ROOT", td), mock.patch.object(A2G, "OUT_DIR", os.path.join(td, "out")), \
                    mock.patch.object(A2G.detector, "detect_robust_meta", return_value=(boxes, {"mode": "mock"})):
                with contextlib.redirect_stdout(io.StringIO()):
                    rc = A2G.main()
            self.assertEqual(rc, 0)
            with open(out_json, encoding="utf-8") as f:
                updated = json.load(f)
            record = updated["crops"]["c1|1|车A"]
            self.assertEqual(updated["stats"]["candidate"], 1)
            self.assertEqual(record["status"], "candidate_needs_review")
            self.assertEqual(record["review"], {"note": "需要再看车轮线"})
            self.assertNotIn("decision", record["review"])
            self.assertTrue(os.path.isfile(os.path.join(td, record["crop_path"])))



if __name__ == "__main__":
    unittest.main(verbosity=2)
