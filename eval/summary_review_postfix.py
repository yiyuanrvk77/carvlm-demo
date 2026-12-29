# -*- coding: utf-8 -*-
"""评审后的确定性摘要修订（只做证据可核实的收窄/补采，不自由生成）。

1) 路名收窄：摘要把平台 scene 线索里的长路名清单当 OCR 事实写出来，同名/近名还在
   OCR 里对不上。改为只保留 carocr 事实里真实读到的前 3 个地名。
2) ASR 漏采：事件包里有 ASR 事实、摘要却完全没引用，按 ASR 原文补一句口播。

用法：python eval/summary_review_postfix.py [--apply]
"""
from __future__ import annotations

import argparse
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ROAD_CLAUSE = re.compile(r"路旁蓝底白字交通路牌可见地名包括[^。]*。")
# 只对评审点名的这条补 ASR；其余 4 条有 ASR 的案例先在页面上标「ASR 未引用」，等重跑提示词
ASR_ALLOWED = {"b5-18"}


def ocr_road_names(event_pack):
    names = []
    for fact in (event_pack or {}).get("timeline") or []:
        if "carocr" not in str(fact.get("source") or ""):
            continue
        for name in re.findall(r"[\u4e00-\u9fa5]{2,4}路", str(fact.get("text") or "")):
            if name not in names:
                names.append(name)
    return names


def trim_roads(text, event_pack):
    names = ocr_road_names(event_pack)
    if not names or not ROAD_CLAUSE.search(text):
        return text, None
    keep = names[:3]
    new = "路旁蓝底白字交通路牌可辨识%s等%d处地名。" % ("、".join(keep), len(keep))
    return ROAD_CLAUSE.sub(new, text, count=1), {"kept": keep, "ocr_all": names}


def asr_facts(event_pack):
    return [t for t in (event_pack or {}).get("timeline") or [] if t.get("source") == "asr"]


def add_asr_line(text, event_pack, case_id):
    if case_id not in ASR_ALLOWED:
        return text, None
    facts = asr_facts(event_pack)
    if not facts:
        return text, None
    quotes = [str(f.get("text") or "").strip().rstrip("。！？；，,") for f in facts[:2] if str(f.get("text") or "").strip()]
    if not quotes or all(q in text for q in quotes):
        return text, None
    stamps = "、".join("%ss" % f.get("time_s") for f in facts[:2] if f.get("time_s") is not None)
    line = "口播（ASR%s）为%s。" % (("，" + stamps) if stamps else "", "".join("「%s」" % q for q in quotes))
    if not text.endswith(("。", "！", "？", "；")):
        text = text.rstrip("，,、") + "。"
    return text + line, {"quotes": quotes, "line": line}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default=os.path.join(HERE, "results_sum45_v11_frame_refs", "results.jsonl"))
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args(argv)
    rows = [json.loads(line) for line in open(args.results, encoding="utf-8") if line.strip()]
    changed = {}
    for row in rows:
        cid = row.get("id")
        summary = row.get("summary") or {}
        text = str(summary.get("human_summary") or "")
        if not text:
            continue
        notes = {}
        text, road = trim_roads(text, row.get("event_pack"))
        if road:
            notes["road_trim"] = road
        text, asr = add_asr_line(text, row.get("event_pack"), cid)
        if asr:
            notes["asr_added"] = asr
        if notes:
            notes["chars_before"] = len(str(summary.get("human_summary") or ""))
            notes["chars_after"] = len(text)
            summary["human_summary"] = text
            changed[cid] = notes
    print(json.dumps({"rows": len(rows), "changed": changed}, ensure_ascii=False, indent=1))
    if args.apply:
        with open(args.results, "w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print("applied")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())