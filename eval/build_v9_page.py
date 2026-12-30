# -*- coding: utf-8 -*-
"""从 v8 页面和 _fx45v6 多源对齐摘要生成 v9 标注页。"""
from __future__ import annotations

import html
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "label-45-v8-annotate.html")
OUT = os.path.join(ROOT, "label-45-v9-annotate.html")
FX = os.path.join(ROOT, "_fx45v6.json")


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
            "violations": bool(ch.get("platform_violations")),
            "claims": bool(ch.get("claims_without_visual_evidence")),
            "image_recognition": bool(ch.get("image_recognition")),
        }
    s = s.replace("carvlm 固定评测集 45 条 · 可标注版 v8",
                  "carvlm 固定评测集 45 条 · 可标注版 v9")
    s = s.replace("<h1>carvlm 固定评测集 · 45 条标注页（v8 新摘要版）</h1>",
                  "<h1>carvlm 固定评测集 · 45 条标注页（v9 多源对齐版）</h1>")
    old_lead = (
        '<p class="lead">30 条已有金标 + 15 条候选。'
        '45 条摘要均由本轮模型重新生成；候选的「该不该处置」不再预填。<br>'
        '<b>本轮摘要：</b>doubao-seed-2-1-lite、temperature=0、thinking off、'
        'MaaS 缓存帧均匀取样 2–12 帧；只用于判断摘要覆盖，不是摘要金标。</p>'
    )
    new_lead = (
        '<p class="lead">30 条已有金标 + 15 条候选。'
        '本轮摘要已按现行 MaaS 契约接入多源证据：任务详情、stages/carocr、visual、OCR、ASR、'
        'title/平台元数据、platform analysis/scenes/event_timeline、品牌实体和多品牌线索。<br>'
        '<b>本轮摘要：</b>doubao-seed-2-1-lite、temperature=0、thinking off；摘要只用于判断覆盖，不是摘要金标。</p>'
    )
    s = s.replace(old_lead, new_lead)
    s = s.replace("参考摘要（本轮模型新跑，判覆盖用，全文）",
                  "参考摘要（多源对齐 · 本轮模型新跑，判覆盖用，全文）")
    css = ".ev-channels{font-size:11px;color:#4e5969;background:#f7f9fc;border:1px dashed #c9d8f2;border-radius:4px;padding:3px 7px;margin:4px 0}"
    s = s.replace("</style>", css + "</style>")
    js_map = "const EVIDENCE_CHANNELS=" + json.dumps(channels, ensure_ascii=False, separators=(",", ":")) + ";\n"
    s = s.replace('let currentFilter="all";', js_map + 'let currentFilter="all";')
    old_init = '    c.dataset.isCandidate=c.querySelector(".tag.candidate")?"1":"0";'
    new_init = (
        '    c.dataset.isCandidate=c.querySelector(".tag.candidate")?"1":"0";\n'
        '    const ev=EVIDENCE_CHANNELS[c.dataset.id];\n'
        '    if(ev&&!c.querySelector(".ev-channels")){const d=document.createElement("div");'
        'd.className="ev-channels";'
        'd.textContent="多源证据：视觉 "+ev.visual+" · OCR "+ev.ocr+" · ASR "+ev.asr+'
        '" · 平台事实 "+ev.platform_facts+" · 平台事件 "+ev.events+" · 品牌线索 "+ev.brands+'
        '(ev.violations?" · 平台违规线索":"")+(ev.claims?" · 无视觉证据声明":"")+'
        '(ev.image_recognition?" · 图文识别":"");c.querySelector(".sum").before(d);}'
        '    if(!c.querySelector("[data-f=human_easy]")){const w=document.createElement("div");w.className="note-row";w.innerHTML="<label>人眼能否一眼判定</label><select data-f=\\"human_easy\\"><option value=\\"待定\\" selected>待定</option><option value=\\"能\\">能</option><option value=\\"不能\\">不能</option><option value=\\"犹豫\\">犹豫</option></select>";c.appendChild(w);}'
    )
    s = s.replace(old_init, new_init)
    open(OUT, "w", encoding="utf-8").write(s)
    print(json.dumps({"out": OUT, "bytes": os.path.getsize(OUT), "missing_old_summary": missing,
                      "rows": len(rows)}, ensure_ascii=False, indent=1))
    return 0 if not missing else 2


if __name__ == "__main__":
    raise SystemExit(main())
