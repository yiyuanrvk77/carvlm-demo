# -*- coding: utf-8 -*-
"""证据召回三列评分测试。"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import evidence_score as E  # noqa: E402


def row(cid, facts=0):
    a = {"facts": [{"quote": "q%d" % i} for i in range(facts)]}
    return {"id": cid, "status": "ok", "answer": json.dumps(a, ensure_ascii=False)}


class TestEvidenceScore(unittest.TestCase):
    def test_three_columns(self):
        rows = {"a": row("a", 2), "b": row("b", 0)}
        cite = {"a": {"brand_truth": "理想", "brand_ok": "对", "act": "有", "cite": "对"},
                "b": {"brand_truth": "看不清", "brand_ok": "对", "act": "有", "cite": ""},
                "zzz": {"brand_truth": "他牌", "brand_ok": "错", "act": "有", "cite": "错"}}
        s = E.score(cite, rows)
        self.assertEqual(s["n"], 2)
        self.assertEqual(s["unmatched"], 1)
        self.assertEqual((s["brand_ok"], s["brand_n"]), (1, 1))
        self.assertEqual((s["abstain_ok"], s["abstain_n"]), (1, 1))
        self.assertEqual((s["act_described"], s["act_pos"]), (1, 2))
        self.assertEqual(s["act_rate"], 50.0)
        self.assertEqual(s["silent"], 1)
        self.assertEqual(s["silent_with_act"], 1)
        self.assertEqual(s["cite"], {"对": 1})

    def test_brand_wrong_counts_as_miss(self):
        rows = {"a": row("a", 1)}
        cite = {"a": {"brand_truth": "他牌", "brand_ok": "错", "act": "无", "cite": "对"}}
        s = E.score(cite, rows)
        self.assertEqual((s["brand_ok"], s["brand_n"]), (0, 1))
        self.assertEqual(s["brand_rate"], 0.0)
        self.assertEqual(s["act_pos"], 0)
        self.assertIsNone(s["act_rate"])

    def test_render_contains_three_metrics(self):
        rows = {"a": row("a", 1)}
        cite = {"a": {"brand_truth": "理想", "brand_ok": "对", "act": "有", "cite": "对"}}
        md = E.render(E.score(cite, rows))
        for k in ("车标召回", "行为召回", "可引用性", "沉默"):
            self.assertIn(k, md)


if __name__ == "__main__":
    unittest.main()
