# -*- coding: utf-8 -*-
"""长尾样本集：逆行 / 闯红灯。

现状：226 条全量里这两类几乎为 0，653 条清单里能挖出十几条逆行、几条红灯，
离每类 20 条还差。这个脚本只做"找 + 去重 + 出清单"，不下载、不调模型。

用法：python eval/longtail.py  → eval/longtail-set.json + longtail-采集清单-20261220.md
"""
from __future__ import annotations

import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

REVERSE = re.compile("逆行|逆向|迎面|对向车道")
REDLIGHT = re.compile("闯红灯|闯灯|红灯说闯|无视红灯|红灯.*(直行|通过|加速)")


def _vid(url: str) -> str:
    m = re.search(r"/video/(\d+)", url or "") or re.search(r"(\d{15,})", url or "")
    return m.group(1) if m else (url or "").strip()


def _cat(title: str):
    if "等红灯" in title or "红灯停车" in title or "红灯等待" in title:
        return ""
    if REDLIGHT.search(title):
        return "闯红灯"
    if REVERSE.search(title):
        return "逆行"
    return ""


def from_json():
    out = []
    for name in ("cases-all.json", "cases-batch3.json", "cases-random.json"):
        p = os.path.join(HERE, name)
        if not os.path.exists(p):
            continue
        try:
            data = json.load(open(p, encoding="utf-8"))
        except Exception:
            continue
        for c in data.get("cases", []):
            out.append({"id": c.get("id"), "title": c.get("title", ""), "url": c.get("url", ""),
                        "maas": c.get("maas_task", ""), "platform": c.get("platform", ""),
                        "source": name})
    return out


def from_xlsx():
    try:
        import openpyxl
    except Exception:
        return []
    p = os.path.join(ROOT, "四批全量清单-653条-20261217.xlsx")
    if not os.path.exists(p):
        return []
    wb = openpyxl.load_workbook(p, data_only=True)
    ws = wb.worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    head = [str(h or "") for h in rows[0]]
    idx = {h: i for i, h in enumerate(head)}
    out = []
    for r in rows[1:]:
        item = {k: (r[i] if i < len(r) else "") for k, i in idx.items()}
        out.append({"id": "%s#%s" % (item.get("批次", ""), item.get("序号", "")),
                    "title": str(item.get("标题") or ""),
                    "url": str(item.get("原链接") or ""),
                    "maas": str(item.get("Maas任务链接") or ""),
                    "platform": "", "source": "653清单"})
    return out


def build():
    seen, items = set(), []
    for c in from_json() + from_xlsx():
        cat = _cat(c["title"])
        if not cat:
            continue
        key = _vid(c["url"]) or c["id"]
        if key in seen:
            continue
        seen.add(key)
        c["category"] = cat
        c["has_maas"] = bool(c.get("maas"))
        items.append(c)
    items.sort(key=lambda x: (x["category"], x["id"]))
    stats = {}
    for it in items:
        stats[it["category"]] = stats.get(it["category"], 0) + 1
    return {"generated_at": "20261220", "stats": stats, "target_per_class": 20,
            "shortfall": {k: max(0, 20 - v) for k, v in stats.items()}, "items": items}


def to_md(data):
    lines = ["# 长尾样本采集清单（逆行 / 闯红灯）", "",
             "> 目标：每类 20 条；当前从 226 条 + 653 条清单里能挖到的如下。", ""]
    lines += ["| 类别 | 已有 | 目标 | 缺口 |", "|---|---|---|---|"]
    for k in ("逆行", "闯红灯"):
        n = data["stats"].get(k, 0)
        lines.append("| %s | %d | 20 | %d |" % (k, n, max(0, 20 - n)))
    lines += ["", "## 候选", "", "| # | 类别 | 标题 | 链接 | 有 Maas 任务 |", "|---|---|---|---|---|"]
    for i, it in enumerate(data["items"], 1):
        lines.append("| %d | %s | %s | %s | %s |" % (
            i, it["category"], (it["title"] or "")[:40].replace("|", "/"),
            it["url"] or "-", "是" if it.get("has_maas") else "否"))
    lines += ["", "## 缺口怎么补", "",
              "- 逆行：现有素材以抖音行车记录仪为主，可直接用 MaaS 任务（有 ID 的）拉帧；",
              "- 闯红灯：语料里大多是「等红灯/红灯停车」的误命中，真闯灯样本仅个位数，",
              "  需要按「路口 + 信号灯 + 车过停止线」重新采集，建议从交管曝光号/本地拍客号抓；",
              "- 每类补齐后，用 `eval/run.py --cases eval/longtail-set.json` 跑同一套提示词。"]
    return "\n".join(lines)


if __name__ == "__main__":
    data = build()
    json.dump(data, open(os.path.join(HERE, "longtail-set.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    open(os.path.join(ROOT, "longtail-采集清单-20261220.md"), "w", encoding="utf-8").write(to_md(data))
    print(json.dumps(data["stats"], ensure_ascii=False), data["shortfall"])
