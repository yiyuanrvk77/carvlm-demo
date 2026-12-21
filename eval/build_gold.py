# -*- coding: utf-8 -*-
"""把 car30 跑批结果做成可回填的金标表（xlsx）。"""
from __future__ import annotations

import json
import os
import sys

import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

THIN = Side(style='thin', color='D9D9D9')
BD = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HEAD_FILL = PatternFill('solid', fgColor='1F4E79')
HEAD_FONT = Font(color='FFFFFF', bold=True, size=10)
WRAP = Alignment(wrap_text=True, vertical='top')
HUMAN_FILL = PatternFill('solid', fgColor='FFF2CC')

VIO_TYPES = "压线 / 占两个车位 / 堵通道 / 停人行道或黄线区 / 逆行 / 闯红灯 / 停禁停区 / 无违规 / 看不清"


def main():
    src = os.path.join(HERE, 'results', sys.argv[1] if len(sys.argv) > 1 else 'car30_final', 'car30.json')
    rows = json.load(open(src, encoding='utf-8'))
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = '金标回填'
    head = ['#', '用例', '标题', 'Maas任务链接', '系统·状态', '系统·品牌',
            '系统·违规类型', '系统·wheel_line', '系统·facts（前3条）', '系统·confidence',
            '系统·复核原因', '人工·是否有违规(有/无/看不清)', '人工·违规类型',
            '人工·证据帧', '人工·系统是否正确(对/错/部分)', '人工·备注']
    ws.append(head)
    for r in rows:
        if r.get('status') != 'ok':
            continue
        wl = r.get('wheel_line') or []
        wl_txt = '; '.join('%s/%s/%s/帧%s' % (w.get('wheel'), w.get('line'), w.get('side'), w.get('frame')) for w in wl[:4])
        facts = r.get('facts') or []
        f_txt = ' | '.join(str(f.get('quote'))[:40] for f in facts[:3] if isinstance(f, dict))
        ws.append([r.get('id'), r.get('id'), r.get('title'), r.get('maas'), r.get('status'),
                   r.get('brand') or '-', '/'.join(r.get('violations') or []) or '-', wl_txt or '-',
                   f_txt or '-', r.get('confidence'),
                   '/'.join((r.get('review') or {}).get('reasons') or []) or '-',
                   '', '', '', '', ''])
    for i, h in enumerate(head, 1):
        c = ws.cell(row=1, column=i)
        c.fill, c.font, c.border = HEAD_FILL, HEAD_FONT, BD
        c.alignment = Alignment(wrap_text=True, vertical='center', horizontal='center')
    for row in ws.iter_rows(min_row=2):
        for j, c in enumerate(row, 1):
            c.border, c.font, c.alignment = BD, Font(size=9), WRAP
            if j >= 12:
                c.fill = HUMAN_FILL
    widths = [6, 10, 30, 42, 9, 10, 14, 30, 40, 10, 22, 20, 16, 12, 18, 22]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = 'C2'

    ws2 = wb.create_sheet('口径')
    notes = [
        ['填法', '只填浅黄列（L–P）；其余只读'],
        ['是否有违规', '有 / 无 / 看不清（画面本身无法判断）'],
        ['违规类型', VIO_TYPES],
        ['证据帧', '写帧号，如 3,4；没有就写 -'],
        ['系统是否正确', '对 / 错 / 部分（类型对但帧不对算部分）'],
        ['判定原则', '画面里没有的，不能因为标题写了就标“有”；拿不准一律“看不清”'],
        ['样本口径', '12 帧实时配置，20 条（8 条无视频、2 条超 90s 不在内）'],
        ['用途', '算出实时配置的违规精确率/召回率，替代“4 条抽查”'],
    ]
    for r in notes:
        ws2.append(r)
    ws2.column_dimensions['A'].width = 14
    ws2.column_dimensions['B'].width = 80
    for row in ws2.iter_rows(min_row=1):
        row[0].font = Font(bold=True)
        row[1].alignment = WRAP
    out = os.path.join(ROOT, 'car30金标-实时配置12帧-20261220.xlsx')
    wb.save(out)
    print(out, 'rows=', ws.max_row - 1)


if __name__ == '__main__':
    main()