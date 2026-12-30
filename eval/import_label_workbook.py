# -*- coding: utf-8 -*-
"""把人工填写好的 Excel 转成 label-45.json。"""
from __future__ import annotations

import argparse
import io
import json
import os

from openpyxl import load_workbook

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_XLSX = os.path.join(ROOT, "carvlm-人工标注-45条-20261226.xlsx")
DEFAULT_JSON = os.path.join(ROOT, "label-45.json")

FIELDS = {
    "编号": "id",
    "主体品牌": "brand",
    "行为类型": "type",
    "可定位帧": "evidence",
    "该不该处置": "disp",
    "漏判归因": "cause",
    "人眼能否一眼判定": "human_easy",
    "摘要①发生了什么": "s_what",
    "摘要②品牌型号": "s_brand",
    "摘要③在哪": "s_loc",
    "摘要④是否需处置": "s_disp",
    "人工备注": "note",
}


def text(v):
    if v is None:
        return ""
    return str(v).strip()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("xlsx", nargs="?", default=DEFAULT_XLSX)
    ap.add_argument("--out", default=DEFAULT_JSON)
    args = ap.parse_args(argv)
    wb = load_workbook(args.xlsx, data_only=True, read_only=True)
    ws = wb["待标注45条"]
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        raise SystemExit("空工作簿")
    header = [text(x) for x in rows[0]]
    col = {}
    for name, key in FIELDS.items():
        if name not in header:
            raise SystemExit("缺少列：%s" % name)
        col[key] = header.index(name)
    out = []
    for r in rows[1:]:
        if not r or not text(r[col["id"]]):
            continue
        item = {}
        for key, idx in col.items():
            item[key] = text(r[idx]) if idx < len(r) else ""
        item["evidence"] = item.get("evidence") or "待定"
        item["disp"] = item.get("disp") or "待定"
        item["cause"] = item.get("cause") or "不适用"
        item["human_easy"] = item.get("human_easy") or "待定"
        for s in ("s_what", "s_brand", "s_loc", "s_disp"):
            item[s] = item.get(s) or "未评"
        out.append(item)
    wb.close()
    with io.open(args.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    done = sum(1 for x in out if x.get("type") and x.get("brand"))
    print("wrote %s" % args.out)
    print("rows %d | 主体品牌和类型都已填 %d" % (len(out), done))
    print("下一步：python eval/eval_suite.py validate --labels %s --strict" % args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
