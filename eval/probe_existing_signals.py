# -*- coding: utf-8 -*-
"""零成本探底：扫描 15 smoke 事件包里的车牌/车位号文本与主体裁剪可用性。

这是 A1 之前的原始探针，结果写入 2026-12-30 执行包的“现成信号探底”一行。
宽正则只用于找候选，正式 A1 用 subject_binding_probe.py 做格式校验与主体归属。
"""
from __future__ import annotations

import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(HERE, "results_sum45_v11_frame_refs", "results.jsonl")


def main():
    rows = [json.loads(line) for line in open(SRC, encoding="utf-8") if line.strip()]
    plate_re = re.compile(r"[\u4e00-\u9fa5][A-Z][·\s]?[A-Z0-9]{4,6}")
    plate_cases = []
    slot_cases = []
    crop_cases = 0
    for row in rows:
        pack = row.get("event_pack") or {}
        text = " ".join(str(fact.get("text") or "") for fact in (pack.get("timeline") or []))
        plates = sorted(set(plate_re.findall(text)))
        if plates:
            plate_cases.append((row["id"], plates[:3]))
        slots = sorted(set(re.findall(r"(?:车位编号|编号|车位)\D{0,3}(\d{1,3})", text)))
        if slots:
            slot_cases.append((row["id"], slots[:5]))
        crop = ((pack.get("engineering") or {}).get("subject_crop") or {})
        if crop.get("used"):
            crop_cases += 1
    print("cases", len(rows), "| 有车牌文本", len(plate_cases), "| 有车位号文本", len(slot_cases), "| 有主体裁剪", crop_cases)
    print("plates:", plate_cases)
    print("slots:", slot_cases)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
