# -*- coding: utf-8 -*-
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from leakcheck import audit, audit_template, normalize, find_hits  # noqa: E402


class TestNormalize(unittest.TestCase):
    def test_strips_punct_and_space(self):
        self.assertEqual(normalize("理想 车主，乱停车！"), "理想车主乱停车")

    def test_fullwidth_folded(self):
        self.assertEqual(normalize("ＡＢＣ１２３"), "abc123")


class TestAudit(unittest.TestCase):
    def test_exact_title_leak_fails(self):
        title = "理想车主又乱停车！想怎么停就怎么停 鄂A"
        prompt = "请判断这段视频：" + title + " 是否违规"
        rep = audit(prompt, {"标题": title})
        self.assertTrue(rep["fail"])
        self.assertGreaterEqual(rep["hits"][0]["length"], 10)

    def test_summary_leak_fails(self):
        summary = "画面为地下停车场，白色理想SUV跨压两个车位标线，车头朝内。"
        prompt = "已知：" + summary
        self.assertTrue(audit(prompt, {"采集/AI 摘要": summary})["fail"])

    def test_generic_prompt_passes(self):
        prompt = "你是画面事实抽取器。只根据给定帧描述可见事实，不确定写 unknown。"
        sources = {"标题": "理想车主又乱停车！想怎么停就怎么停 鄂A",
                   "采集/AI 摘要": "画面为地下停车场，白色理想SUV跨压两个车位标线。"}
        rep = audit(prompt, sources)
        self.assertFalse(rep["fail"])

    def test_short_overlap_warns_not_fails(self):
        # 9 字重合：警告但不阻断
        prompt = "这辆车停在消防通道"
        sources = {"标题": "这辆车停在消防通道上被贴条"}
        rep = audit(prompt, sources)
        self.assertFalse(rep["fail"])
        self.assertTrue(rep["warn"])

    def test_uuid_fails(self):
        prompt = "task 239ec070-9348-4fd9-bcb4-316fea92744e"
        rep = audit(prompt, {})
        self.assertTrue(rep["fail"])

    def test_punctuation_variant_still_caught(self):
        title = "理想车主，又乱停车！"
        prompt = "理想车主 又乱停车"
        self.assertTrue(audit(prompt, {"标题": title})["fail"])


class TestTemplate(unittest.TestCase):
    def test_clean_template_passes(self):
        tpl = "你是画面事实抽取器。输出 JSON：主体品牌、场景、违规行为、证据帧号。"
        cases = [{"id": "c1", "title": "理想车主又乱停车", "summary": "地下停车场，跨压车位线"}]
        self.assertFalse(audit_template(tpl, cases)["fail"])

    def test_template_with_example_leak_fails(self):
        tpl = "示例：理想车主又乱停车，跨压两个车位。请照此格式输出。"
        cases = [{"id": "c1", "title": "理想车主又乱停车", "summary": "跨压两个车位"}]
        self.assertTrue(audit_template(tpl, cases)["fail"])

    def test_find_hits_extension(self):
        hits = find_hits(normalize("abcdefghijklmn"), "abcdefghijklmnop")
        self.assertEqual(hits[0], "abcdefghijklmn")


if __name__ == "__main__":
    unittest.main(verbosity=2)