# -*- coding: utf-8 -*-
"""从 v9 页面和 _fx45v7 最终多源摘要生成 v10 标注页。"""
from __future__ import annotations

import html
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "label-45-v9-annotate.html")
OUT = os.path.join(ROOT, "label-45-v10-annotate.html")
FX = os.path.join(ROOT, "_fx45v7.json")


def main():
    s = open(SRC, encoding="utf-8").read()
    rows = json.load(open(FX, encoding="utf-8"))
    missing = []
    channels = {}
    for row in rows:
        old = html.escape(str(row.get("summary_legacy_full") or row.get("summary") or ""), quote=False)
        new = html.escape(str(row.get("summary_full") or ""), quote=False)
        if not old or old not in s:
            missing.append(row["id"])
        else:
            s = s.replace(old, new, 1)
        pe = (row.get("summary_provenance") or {}).get("platform_evidence") or {}
        ch = pe.get("channels") or {}
        channels[row["id"]] = {
            "visual": pe.get("visual_count", 0),
            "ocr": pe.get("ocr_count", 0),
            "asr": pe.get("asr_count", 0),
            "platform_facts": pe.get("platform_fact_count", 0),
            "events": pe.get("event_timeline_count", 0),
            "brands": len(pe.get("brand_mentions") or []),
            "violation_count": pe.get("violation_count", 0),
            "claims_count": pe.get("claims_count", 0),
        }
    s = s.replace("carvlm 固定评测集 45 条 · 可标注版 v9",
                  "carvlm 固定评测集 45 条 · 可标注版 v10")
    s = s.replace("<h1>carvlm 固定评测集 · 45 条标注页（v9 多源对齐版）</h1>",
                  "<h1>carvlm 固定评测集 · 45 条标注页（v10 最终对齐版）</h1>")
    old_lead = (
        '<p class="lead">30 条已有金标 + 15 条候选。'
        '本轮摘要已按现行 MaaS 契约接入多源证据：任务详情、stages/carocr、visual、OCR、ASR、'
        'title/平台元数据、platform analysis/scenes/event_timeline、品牌实体和多品牌线索。<br>'
        '<b>本轮摘要：</b>doubao-seed-2-1-lite、temperature=0、thinking off；摘要只用于判断覆盖，不是摘要金标。</p>'
    )
    new_lead = (
        '<p class="lead">30 条已有金标 + 15 条候选。'
        '45 条摘要全部由本轮模型重新生成，并已按现行 MaaS 契约接入任务详情、stages/carocr、visual、OCR、ASR、'
        'title/平台元数据、platform ai_summary/analysis/scenes/event_timeline、entities 品牌、violations.subject、'
        'claims_without_visual_evidence。<br>'
        '<b>标注口径：</b>先冻结 45 条，先完成摘要四槽；新口径需负责人确认后才能替代 12/13 的旧验收指标。</p>'
    )
    s = s.replace(old_lead, new_lead)
    s = s.replace("参考摘要（多源对齐 · 本轮模型新跑，判覆盖用，全文）",
                  "参考摘要（现行接口多源对齐 · 本轮模型新跑，判覆盖用，全文）")
    js_map = "const EVIDENCE_CHANNELS=" + json.dumps(channels, ensure_ascii=False, separators=(",", ":")) + ";"
    s = re.sub(r"const EVIDENCE_CHANNELS=\{.*?\};", lambda _m: js_map, s, count=1, flags=re.S)
    s = s.replace("(ev.violations?\" · 平台违规线索\":\"\")+(ev.claims?\" · 无视觉证据声明\":\"\")+(ev.image_recognition?\" · 图文识别\":\"\")", "(ev.violation_count?\" · 平台违规线索 \"+ev.violation_count:\"\")+(ev.claims_count?\" · 无视觉证据声明 \"+ev.claims_count:\"\")+(ev.image_recognition?\" · 图文识别\":\"\")")
    open(OUT, "w", encoding="utf-8").write(s)
    print(json.dumps({"out": OUT, "bytes": os.path.getsize(OUT), "missing_old_summary": missing,
                      "rows": len(rows)}, ensure_ascii=False, indent=1))
    return 0 if not missing else 2


if __name__ == "__main__":
    raise SystemExit(main())
