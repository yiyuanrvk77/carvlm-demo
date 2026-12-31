import os, sys, tempfile, unittest
from types import SimpleNamespace
from unittest import mock

from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import run as R


class TestMaasFrameFallback(unittest.TestCase):
    def test_missing_task_is_no_frames_not_crash(self):
        rec = {}
        args = SimpleNamespace(out="tmp", maas_ak="x", videos="tmp", min_frames=6)
        got = R.frames_from_maas({"id": "x1", "maas_task": None}, args, rec)
        self.assertIsNone(got)
        self.assertEqual(rec.get("status"), "no_frames")


class TestPromptIsolation(unittest.TestCase):
    def test_messages_text_ignores_images(self):
        msgs = [{"role": "user", "content": [{"type": "text", "text": "abc"}, {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,zzz"}}]}]
        self.assertEqual(R.messages_text(msgs), "abc")

    def test_actual_prompt_audit_catches_title_leak(self):
        case = {"id": "c1", "title": "某测试标题ABCDEFGHIJ", "label": "金标:有/压线", "expect": "", "summary": "", "subtype": "", "review_note": ""}
        msgs = [{"role": "user", "content": [{"type": "text", "text": "请分析某测试标题ABCDEFGHIJ"}]}]
        rep = R.audit_prompt_messages(msgs, case)
        self.assertTrue(rep["fail"])

    def test_vision_only_summary_strips_title_ocr_and_gold(self):
        with tempfile.TemporaryDirectory() as td:
            img = os.path.join(td, "f.jpg")
            Image.new("RGB", (32, 32), (80, 80, 80)).save(img)
            case = {"id": "c1", "title": "不该进提示词", "ocr": "不该进OCR", "label": "金标:有/压线", "expect": "", "summary": "", "subtype": "", "review_note": ""}
            args = SimpleNamespace(mock=True, vision_only=True, strict_prompt_audit=True, max_side=0,
                                   model="x", api_key="", base_url="", thinking=False,
                                   target_brand="理想", _summary_frame_source="cached")
            captured = {}
            fake_msgs = [{"role": "user", "content": [{"type": "text", "text": "vision only"}]}]
            def fake_build(frames, **kwargs):
                captured.update(kwargs)
                return fake_msgs
            with mock.patch.object(R.P, "build_summary_messages", side_effect=fake_build):
                out = R.run_summary_pass(case, args, [(1, 0.0, img)])
            self.assertEqual(captured.get("ocr_text"), "")
            self.assertEqual(captured.get("title_text"), "")
            self.assertEqual(captured.get("audio_text"), "")
            self.assertEqual(captured.get("platform_meta"), "")
            self.assertEqual(captured.get("target_brand"), "理想")
            self.assertEqual(captured.get("subject_hint"), "")
            self.assertNotIn("不该进提示词", captured.get("subject_hint", ""))
            self.assertFalse(out["prompt_audit"]["fail"])


if __name__ == "__main__":
    unittest.main()