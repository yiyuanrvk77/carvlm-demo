# -*- coding: utf-8 -*-
"""从 _fx45v4.json 生成可人工填写的固定集 Excel。

只生成待标注模板；不会填写任何人工结论。
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import os

from openpyxl import Workbook
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Font, PatternFill, Border, Side
from openpyxl.worksheet.datavalidation import DataValidation
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "_fx45v5.json")
OUT = os.path.join(ROOT, "carvlm-人工标注-45条-20261227-新摘要.xlsx")

TYPE_OPTIONS = [
    "有·压线", "有·占两个车位", "有·堵通道", "有·停禁停区",
    "有·停人行道或黄线区", "有·逆行", "有·闯红灯", "有·变道加塞",
    "有·事故/碰撞", "无", "看不清",
]
EVIDENCE_OPTIONS = ["有", "无", "待定"]
DISP_OPTIONS = ["待定", "可处置", "不可处置"]
CAUSE_OPTIONS = ["不适用", "模型没识别", "规则能解决", "分析链路缺信息",
                 "信息本身拿不到", "信息不足-人工也认不出", "其他"]
SLOT_OPTIONS = ["未评", "没提", "说全了", "说了一半", "说错了"]


def add_dv(ws, formula, cells):
    dv = DataValidation(type="list", formula1='"%s"' % ",".join(formula), allow_blank=True)
    ws.add_data_validation(dv)
    for c in cells:
        dv.add(c)


def thumb_from_data_url(data_url):
    try:
        if not isinstance(data_url, str) or "," not in data_url:
            return None
        raw = base64.b64decode(data_url.split(",", 1)[1])
        im = Image.open(io.BytesIO(raw)).convert("RGB")
        im.thumbnail((150, 90))
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=78)
        buf.seek(0)
        out = XLImage(buf)
        out.width, out.height = im.width, im.height
        return out
    except Exception:
        return None


def main(argv=None):
    ap = argparse.ArgumentParser(description="生成 45 条人工标注工作簿")
    ap.add_argument("--src", default=SRC)
    ap.add_argument("--out", default=OUT)
    args = ap.parse_args(argv)
    with open(args.src, encoding="utf-8") as f:
        rows = json.load(f)
    wb = Workbook()
    ws = wb.active
    ws.title = "待标注45条"
    headers = [
        "序号", "编号", "标题", "原任务", "机器状态", "机器类型",
        "历史品牌建议", "主体品牌", "行为类型", "可定位帧", "该不该处置",
        "漏判归因", "摘要①发生了什么", "摘要②品牌型号", "摘要③在哪",
        "摘要④是否需处置", "摘要全文（只读）", "人工备注", "首帧", "帧目录",
        "人眼能否一眼判定",
    ]
    ws.append(headers)
    header_fill = PatternFill("solid", fgColor="1F4E78")
    header_font = Font(color="FFFFFF", bold=True)
    thin = Side(style="thin", color="D9E2F3")
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = Border(bottom=thin)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = "A1:T46"
    for i, r in enumerate(rows, start=2):
        pref = r.get("prefill") or {}
        ws.cell(i, 1, i - 1)
        ws.cell(i, 2, str(r.get("id") or ""))
        ws.cell(i, 3, str(r.get("title") or ""))
        c = ws.cell(i, 4, str(r.get("task") or ""))
        if str(r.get("task") or "").startswith("http"):
            c.hyperlink = str(r.get("task"))
            c.style = "Hyperlink"
        ws.cell(i, 5, str(r.get("machine_state") or ""))
        ws.cell(i, 6, str(r.get("machine_types") or pref.get("machine_types") or ""))
        ws.cell(i, 7, str(pref.get("brand") or ""))
        ws.cell(i, 8, "")
        ws.cell(i, 9, "")
        ws.cell(i, 10, "待定")
        ws.cell(i, 11, "待定")
        ws.cell(i, 12, "不适用")
        for col in range(13, 17):
            ws.cell(i, col, "未评")
        ws.cell(i, 17, str(r.get("summary_full") or r.get("summary") or ""))
        ws.cell(i, 18, "")
        ws.cell(i, 20, str(r.get("frames_dir") or ""))
        ws.cell(i, 21, "待定")
        img = thumb_from_data_url((r.get("thumbs") or [None])[0])
        if img:
            ws.add_image(img, "S%d" % i)
        ws.row_dimensions[i].height = 68
        for col in range(1, 22):
            cell = ws.cell(i, col)
            cell.alignment = Alignment(vertical="top", wrap_text=(col in (3, 6, 7, 17, 20)))
    widths = {
        "A": 6, "B": 12, "C": 36, "D": 22, "E": 12, "F": 18, "G": 14,
        "H": 14, "I": 20, "J": 12, "K": 14, "L": 26, "M": 18, "N": 16,
        "O": 16, "P": 18, "Q": 50, "R": 24, "S": 22, "T": 36, "U": 18,
    }
    for col, width in widths.items():
        ws.column_dimensions[col].width = width
    add_dv(ws, TYPE_OPTIONS, ["I2:I46"])
    add_dv(ws, EVIDENCE_OPTIONS, ["J2:J46"])
    add_dv(ws, DISP_OPTIONS, ["K2:K46"])
    add_dv(ws, CAUSE_OPTIONS, ["L2:L46"])
    add_dv(ws, ["待定", "能", "不能", "犹豫"], ["U2:U46"])
    for col in ("M", "N", "O", "P"):
        add_dv(ws, SLOT_OPTIONS, ["%s2:%s46" % (col, col)])
    # 说明页
    info = wb.create_sheet("填写说明")
    info.append(["字段", "怎么填", "允许值 / 备注"])
    notes = [
        ("主体品牌", "画面里目标主体的真实品牌；看不清就选“看不清”", "自由文本，但不要用车型猜品牌"),
        ("行为类型", "画面事实层：有没有违规、是什么类型；不混“该不该处置”", "有·压线 / 有·占两个车位 / ... / 无 / 看不清"),
        ("可定位帧", "能不能回到具体帧核对", "有 / 无 / 待定；帧号第二轮正例再补"),
        ("该不该处置", "业务处置层，独立于“有没有违规”", "待定 / 可处置 / 不可处置"),
        ("漏判归因", "只对漏判样本填", "见下拉"),
        ("摘要四槽", "对照摘要全文和画面判，不是判机器违规", "未评 / 没提 / 说全了 / 说了一半 / 说错了"),
        ("说全了", "关键事实和画面一致", "例如品牌、地点、事件、是否需处置都说清"),
        ("说了一半", "提到了但关键信息缺失", "例如只说“停车场”没说城市/地库/路边"),
        ("没提", "摘要完全没提这个槽位", "只描述不给处置结论也算没提"),
        ("说错了", "提了但与画面矛盾", "地库说成露天、白车说成黑车"),
        ("导出", "最好用 label-45-v8-annotate.html 导出的 label-45.json 作为唯一候选来源", "Excel 用来离线核对/备份"),
    ]
    for row in notes:
        info.append(list(row))
    info.column_dimensions["A"].width = 18
    info.column_dimensions["B"].width = 56
    info.column_dimensions["C"].width = 68
    for cell in info[1]:
        cell.fill = header_fill
        cell.font = header_font
    for row in info.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    info.freeze_panes = "A2"
    wb.save(args.out)
    print("wrote", args.out)
    print("rows", len(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
