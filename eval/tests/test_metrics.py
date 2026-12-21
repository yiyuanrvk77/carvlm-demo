# -*- coding: utf-8 -*-
"""常规指标模块测试：证据覆盖率 / 判定分布 / 成本 / 金标 P-R / 落盘。"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import metrics as M  # noqa: E402


def row(cid, brand="unknown", facts=0, wl=0, types=None, status="ok", **kw):
    ans = {"subject": {"brand": brand},
           "facts": [{"quote": "q%d" % i} for i in range(facts)],
           "geometry": {"wheel_line": [{"wheel": "左前", "line": "车位边线"} for _ in range(wl)]}}
    r = {"id": cid, "status": status, "violation_types": types or [],
         "answer": json.dumps(ans, ensure_ascii=False)}
    r.update(kw)
    return r


class TestParse(unittest.TestCase):
    def test_plain_json(self):
        self.assertEqual(M.parse_answer('{"subject": {"brand": "理想"}}'),
                         {"subject": {"brand": "理想"}})

    def test_json_with_trailing_text(self):
        # 模型常在 JSON 后面再说一句话，要能抠出来
        self.assertEqual(M.parse_answer('{"a": 1} 以上为分析。'), {"a": 1})

    def test_empty_or_none(self):
        self.assertEqual(M.parse_answer(""), {})
        self.assertEqual(M.parse_answer(None), {})
        self.assertEqual(M.parse_answer("没有 JSON"), {})

    def test_truncated_answer_gives_empty(self):
        # answer 在 6000 字被截断时宁可算"没抽到"，不要瞎补
        self.assertEqual(M.parse_answer('{"facts": [{"quote": "压线"}'), {})


class TestEvidence(unittest.TestCase):
    def test_flags(self):
        f = M.evidence_flags(row("a", brand="理想", facts=2, wl=1))
        self.assertTrue(f["brand_known"])
        self.assertEqual(f["facts"], 2)
        self.assertEqual(f["wheel_line"], 1)
        f2 = M.evidence_flags(row("b", brand="unknown"))
        self.assertFalse(f2["brand_known"])
        self.assertEqual(f2["facts"], 0)

    def test_unknown_and_blank_brand_not_counted(self):
        for b in ("unknown", "", "未知", "看不清"):
            self.assertFalse(M.evidence_flags(row("x", brand=b))["brand_known"], b)

    def test_coverage_rates(self):
        rows = [row("a", brand="理想", facts=1),
                row("b", wl=1),
                row("c"),
                row("d", status="no_frames")]
        ev = M.evidence_stats(rows)
        self.assertEqual(ev["n"], 3)  # no_frames 不进分母
        self.assertEqual(ev["brand"], 1)
        self.assertEqual(ev["facts"], 1)
        self.assertEqual(ev["wheel_line"], 1)
        self.assertEqual(ev["any"], 2)
        self.assertEqual(ev["silent"], 1)
        self.assertAlmostEqual(ev["any_rate"], 66.7, places=1)
        self.assertAlmostEqual(ev["silent_rate"], 33.3, places=1)

    def test_empty_rows_no_div_zero(self):
        ev = M.evidence_stats([])
        self.assertIsNone(ev["any_rate"])
        self.assertIsNone(ev["silent_rate"])


class TestVerdictAndCost(unittest.TestCase):
    def test_verdict_buckets(self):
        rows = [row("a", types=["压线"]),
                row("b"),
                row("c", status="not_applicable"),
                row("c2", status="insufficient_frames"),
                row("d", status="no_frames"),
                row("e", status="BLOCKED_leak"),
                row("f", status="error")]
        vd = M.verdict_stats(rows)
        self.assertEqual(vd["ok"], 2)
        self.assertEqual(vd["has"], 1)
        self.assertEqual(vd["none"], 1)
        self.assertEqual(vd["undecidable"], 2)  # 分流 + 帧不足都算不可判
        self.assertEqual(vd["unavailable"], 1)
        self.assertEqual(vd["blocked"], 1)
        self.assertEqual(vd["error"], 1)

    def test_percentile_none_and_single(self):
        self.assertIsNone(M.percentile([], 50))
        self.assertIsNone(M.percentile([None, None], 50))
        self.assertEqual(M.percentile([5], 50), 5)
        self.assertEqual(M.percentile([10, 20, 30], 50), 20)

    def test_cost_stats(self):
        rows = [row("a", total_s=10.0, total_tokens=1000, frames=8),
                row("b", total_s=40.0, total_tokens=3000, frames=6),
                row("c", status="no_video")]
        cs = M.cost_stats(rows)
        self.assertEqual(cs["n"], 2)
        self.assertEqual(cs["s_max"], 40.0)
        self.assertEqual(cs["tok_sum"], 4000)
        self.assertEqual(cs["within_30"], 1)
        self.assertEqual(cs["within_90"], 2)
        self.assertEqual(cs["frames_p50"], 8)  # 与 run.py 的 pct 同口径（2 条时取上界）


class TestTypeAndGold(unittest.TestCase):
    def test_type_hit(self):
        self.assertTrue(M.type_hit("压线", ["压线"]))
        self.assertFalse(M.type_hit("压线", ["堵通道"]))
        # 同义/包含关系按宽松口径算对
        self.assertTrue(M.type_hit("压线/跨位", ["占两个车位"]))
        self.assertTrue(M.type_hit("堵出入口", ["堵通道"]))
        self.assertFalse(M.type_hit("", ["压线"]))

    def test_split_types(self):
        self.assertEqual(M.split_types("压线/跨位、堵通道"), ["压线", "跨位", "堵通道"])

    def test_gold_score(self):
        rows = [row("b1", types=["压线"]),
                row("b2"),
                row("b3", types=["堵通道"]),
                row("b4")]
        gold = {"b1": {"has": "有", "type": "压线"},
                "b2": {"has": "有", "type": "压线"},
                "b3": {"has": "无"},
                "b4": {"has": "无"},
                "b5": {"has": "有"},
                "b6": {"has": "看不清"}}
        sc = M.gold_score(rows, gold)
        self.assertEqual((sc["tp"], sc["fp"], sc["fn"], sc["tn"]), (1, 1, 1, 1))
        self.assertEqual(sc["precision"], 50.0)
        self.assertEqual(sc["recall"], 50.0)
        self.assertEqual(sc["type_ok"], 1)
        self.assertEqual(sc["typed"], 1)
        self.assertEqual(sc["missing_n"], 1)  # b5 没跑到
        self.assertEqual(sc["undecided"], 1)  # 看不清 不计入
        self.assertEqual(sc["fn_ids"], ["b2"])
        self.assertEqual(sc["fp_ids"], ["b3"])

    def test_gold_score_by_title_fallback(self):
        r = row("sys-001", types=["压线"], title="某条视频标题")
        gold = {"平台视频ID-X": {"has": "有", "type": "压线", "title": "某条视频标题"}}
        sc = M.gold_score([r], gold)
        self.assertEqual(sc["tp"], 1)


    def test_gold_title_beats_ambiguous_number(self):
        # 金标"用例"列只填序号时，不能按尾部数字硬配：标题对得上才算
        rows = [row("b5-14", types=["压线"], title="标题甲"),
                row("b3-14", title="标题乙")]
        gold = {"14": {"has": "有", "type": "压线", "title": "标题乙"}}
        sc = M.gold_score(rows, gold)
        self.assertEqual((sc["tp"], sc["fn"]), (0, 1))
        self.assertEqual(sc["fn_ids"], ["b3-14"])

    def test_gold_id_tail_when_no_title(self):
        rows = [row("b5-14", types=["压线"])]
        gold = {"14": {"has": "有", "type": "压线"}}
        self.assertEqual(M.gold_score(rows, gold)["tp"], 1)

    def test_gold_ambiguous_tail_not_matched(self):
        rows = [row("b5-14", title="甲"), row("b3-14", title="乙")]
        gold = {"14": {"has": "有"}}
        sc = M.gold_score(rows, gold)
        self.assertEqual(sc["missing_n"], 1)  # 歧义就不猜

class TestLoadAndAnnotate(unittest.TestCase):
    def test_dedupe_keeps_ok(self):
        rows = [{"id": "a", "status": "no_video"}, {"id": "a", "status": "ok"},
                {"id": "b", "status": "ok"}]
        out = M.dedupe(rows)
        self.assertEqual([x["id"] for x in out], ["a", "b"])
        self.assertEqual(out[0]["status"], "ok")

    def test_load_rows_and_annotate(self):
        with tempfile.TemporaryDirectory() as d:
            rows = [row("a", brand="理想"), row("b", status="no_frames")]
            with open(os.path.join(d, "results.jsonl"), "w", encoding="utf-8") as f:
                for r in rows:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
            self.assertEqual(len(M.load_rows(d)), 2)
            with open(os.path.join(d, "report.md"), "w", encoding="utf-8") as f:
                f.write("# 报告\n")
            M.annotate_run(d, rows, label="测试批")
            self.assertTrue(os.path.exists(os.path.join(d, "metrics.json")))
            with open(os.path.join(d, "metrics.json"), encoding="utf-8") as f:
                s = json.load(f)
            self.assertEqual(s["label"], "测试批")
            self.assertEqual(s["evidence"]["n"], 1)
            with open(os.path.join(d, "report.md"), encoding="utf-8") as f:
                md = f.read()
            self.assertIn("常规指标", md)
            self.assertIn("证据覆盖率", md)

    def test_render_md_with_gold(self):
        rows = [row("a", brand="理想", types=["压线"])]
        gold = {"a": {"has": "有", "type": "压线"}}
        s = M.summarize(rows, "样本")
        md = M.render_md(s, "样本", M.gold_score(rows, gold), ["runs1"])
        self.assertIn("精确率", md)
        self.assertIn("100.0%", md)
        self.assertIn("沉默", md)


if __name__ == "__main__":
    unittest.main()
