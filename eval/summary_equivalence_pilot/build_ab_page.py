# -*- coding: utf-8 -*-
"""生成 A/B 摘要标注台：每条案例 = 帧图 + 共用证据（OCR/违规线索/ASR）+ A/B 摘要 + 标注控件。

数据源：v11-ab15.json、results_sum45_v11_frame_refs/results.jsonl、_fx45v4.json（帧目录与任务链接）、
brand_trace_audit.csv（提示无帧级依据的品牌）。
输出：仓库根目录 review-ab.html。
"""
from __future__ import annotations

import base64
import csv
import io
import json
import os

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
EVAL = os.path.dirname(HERE)
ROOT = os.path.dirname(EVAL)
P = HERE
REP = json.load(open(os.path.join(ROOT, "v11-ab15.json"), encoding="utf-8"))
REP19 = json.load(open(os.path.join(ROOT, "v11-ab15-v19.json"), encoding="utf-8"))
ROWS = {x["id"]: x for x in [json.loads(l) for l in open(os.path.join(EVAL, "results_sum45_v11_frame_refs", "results.jsonl"), encoding="utf-8") if l.strip()]}
FX = {x["id"]: x for x in json.load(open(os.path.join(ROOT, "_fx45v4.json"), encoding="utf-8"))}


def unbacked_brands():
    out = {}
    path = os.path.join(P, "brand_trace_audit.csv")
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if r.get("cited_in_v11") == "yes" and r.get("traceable") != "yes":
                out.setdefault(r["case_id"], []).append(r["brand"])
    return out


def thumb(path, width=420):
    if not os.path.exists(path):
        return ""
    im = Image.open(path).convert("RGB")
    ratio = width / max(1, im.width)
    im = im.resize((width, max(1, int(im.height * ratio))), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=72, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def version_block(case):
    val = case.get("v11_validation") or {}
    return {
        "text": case.get("v11") or "",
        "chars": case.get("v11_chars") or 0,
        "coverage": case.get("v11_required_coverage"),
        "refs": len(case.get("v11_frame_refs") or []),
        "gate_ok": bool(val.get("ok")),
        "gate_errors": val.get("errors") or [],
    }


def build_data():
    bad = unbacked_brands()
    rep19 = {c["id"]: c for c in REP19.get("cases") or []}
    out = []
    for case in REP["cases"]:
        cid = case["id"]
        row = ROWS.get(cid) or {}
        eng = ((row.get("event_pack") or {}).get("engineering") or {})
        tl = (row.get("event_pack") or {}).get("timeline") or []
        ocr = [{"frame": t.get("frame"), "time": t.get("time_s"), "text": str(t.get("text") or "")[:220]}
               for t in tl if "carocr" in str(t.get("source") or "")]
        asr = [{"time": t.get("time_s"), "text": str(t.get("text") or "")[:220]} for t in tl if t.get("source") == "asr"]
        rule = eng.get("rule_layer") or {}
        sel = (eng.get("frame_selection") or {}).get("frame_indices") or []
        frames_dir = (FX.get(cid) or {}).get("frames_dir") or ""
        paths = [os.path.join(ROOT, frames_dir, "m_%02d.jpg" % i) for i in sel]
        step = max(1, len(paths) // 4)
        thumbs = [{"src": thumb(p), "name": os.path.basename(p)} for p in paths[::step][:4]]
        out.append({
            "id": cid, "title": case.get("title") or "", "task_url": (FX.get(cid) or {}).get("task") or "",
            "maas": case.get("maas") or "", "maas_chars": case.get("maas_chars") or 0,
            "b18": version_block(case),
            "b19": version_block(rep19.get(cid) or {}),
            "violations": {"n": rule.get("platform_violation_n") or 0, "frames": rule.get("platform_violation_frames") or []},
            "ocr": ocr, "asr": asr, "thumbs": thumbs, "unbacked_brands": bad.get(cid, []),
        })
    return out


def main():
    data = build_data()
    template = open(os.path.join(P, "review_ab_template.html"), encoding="utf-8").read()
    html = template.replace("@@DATA@@", json.dumps(data, ensure_ascii=False))
    path = os.path.join(ROOT, "review-ab.html")
    open(path, "w", encoding="utf-8").write(html)
    print(json.dumps({"out": path, "cases": len(data), "bytes": os.path.getsize(path)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
