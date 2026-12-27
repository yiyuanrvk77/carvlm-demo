# -*- coding: utf-8 -*-
"""从 v7 页面和 _fx45v5 新摘要生成 v8 标注页。"""
from __future__ import annotations

import html
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "label-45-v7-annotate.html")
OUT = os.path.join(ROOT, "label-45-v8-annotate.html")
FX = os.path.join(ROOT, "_fx45v5.json")


def main():
    s = open(SRC, encoding="utf-8").read()
    rows = json.load(open(FX, encoding="utf-8"))
    missing = []
    for row in rows:
        old = html.escape(str(row.get("summary_legacy_full") or row.get("summary") or ""), quote=False)
        new = html.escape(str(row.get("summary_full") or ""), quote=False)
        if not old or old not in s:
            missing.append(row["id"])
            continue
        s = s.replace(old, new, 1)
    s = s.replace("carvlm 固定评测集 45 条 · 可标注版 v7",
                  "carvlm 固定评测集 45 条 · 可标注版 v8")
    s = s.replace("<h1>carvlm 固定评测集 · 45 条标注页（v7 可标注版）</h1>",
                  "<h1>carvlm 固定评测集 · 45 条标注页（v8 新摘要版）</h1>")
    old_lead = str(
        "<p class=\"lead\">30 条已有金标 + 15 条候选。摘要已补齐全 45 条全文；"
        "候选的「该不该处置」不再预填。<br><b>摘要来源已逐条标注：</b>"
        "24 条为历史人工参考摘要，21 条为模型摘要补跑批次；"
        "只用于判断摘要覆盖，不是摘要金标。</p>"
    )
    new_lead = str(
        "<p class=\"lead\">30 条已有金标 + 15 条候选。"
        "45 条摘要均由本轮模型重新生成；候选的「该不该处置」不再预填。<br>"
        "<b>本轮摘要：</b>doubao-seed-2-1-lite、temperature=0、thinking off、"
        "MaaS 缓存帧均匀取样 2–12 帧；只用于判断摘要覆盖，不是摘要金标。</p>"
    )
    s = s.replace(old_lead, new_lead)
    s = s.replace("<b>机器摘要（判覆盖用，全文）</b>",
                  "<b>参考摘要（本轮模型新跑，判覆盖用，全文）</b>")
    # The old page added a source badge at init from mixed-source ID sets.
    # Replace that one statement with a uniform fresh-summary label.
    start = s.find("const sumTitle=c.querySelector")
    if start >= 0:
        end = s.find("if(!c.querySelector", start)
        if end > start:
            s = s[:start] + str(
                "const sumTitle=c.querySelector(\".sum > b\");"
                "if(sumTitle){sumTitle.textContent=\"参考摘要（本轮模型新跑，判覆盖用，全文）\";}"
            ) + s[end:]
    open(OUT, "w", encoding="utf-8").write(s)
    print(json.dumps({"out": OUT, "bytes": os.path.getsize(OUT),
                      "missing_old_summary": missing, "rows": len(rows),
                      "fresh_label": "本轮模型新跑" in s, "v8": "可标注版 v8" in s},
                     ensure_ascii=False, indent=1))
    return 0 if not missing else 2


if __name__ == "__main__":
    raise SystemExit(main())
