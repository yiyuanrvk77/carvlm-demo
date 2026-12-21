# -*- coding: utf-8 -*-
"""留出集 30 条的 Excel 金标表。"""
import json, os, re, sys
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import violations as V, review as RV

THIN = Side(style='thin', color='D9D9D9')
BD = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HF = PatternFill('solid', fgColor='1F4E79')
HFONT = Font(color='FFFFFF', bold=True, size=10)
WRAP = Alignment(wrap_text=True, vertical='top')
HUMAN = PatternFill('solid', fgColor='FFF2CC')
VIO = "压线 / 占两个车位 / 堵通道 / 停人行道或黄线区 / 逆行 / 闯红灯 / 停禁停区 / 无违规 / 看不清"


def parse(s):
    try:
        return json.loads(s)
    except Exception:
        m = re.search(r'\{.*\}', s or '', re.S)
        try:
            return json.loads(m.group(0)) if m else {}
        except Exception:
            return {}


def main():
    run = sys.argv[1] if len(sys.argv) > 1 else 'heldout'
    outname = sys.argv[2] if len(sys.argv) > 2 else '留出集-30条-金标-20261220.xlsx'
    d = os.path.join(HERE, 'results', run)
    recs = [json.loads(l) for l in open(os.path.join(d, 'results.jsonl'), encoding='utf-8') if l.strip()]
    maas = {}
    for cf in ('heldout2-cases.json', 'heldout-cases.json', 'cases-all.json'):
        p = os.path.join(HERE, cf)
        if os.path.exists(p):
            for c in json.load(open(p, encoding='utf-8')).get('cases', []):
                if c.get('maas_task'):
                    maas.setdefault(c['id'], c['maas_task'])
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = '金标回填'
    head = ['#', '用例', '标题', 'Maas任务链接', '系统·判定', '系统·wheel_line',
            '系统·facts（前3条）', '系统·confidence', '系统·复核原因', '系统·帧数', '系统·耗时s', '系统·tokens',
            '人工·是否有违规(有/无/看不清)', '人工·违规类型', '人工·证据帧', '人工·系统是否正确(对/错/部分)', '人工·备注']
    ws.append(head)
    i = 0
    for r in recs:
        if r.get('status') != 'ok':
            continue
        i += 1
        a = parse(r.get('answer') or '')
        ts = r.get('violation_types') or [v['type'] for v in V.extract(a)]
        wl = (a.get('geometry') or {}).get('wheel_line') or []
        wl_txt = '; '.join('%s/%s/%s/帧%s' % (w.get('wheel'), w.get('line'), w.get('side'), w.get('frame')) for w in wl[:6]) or '-'
        facts = a.get('facts') or []
        f_txt = ' | '.join(str(f.get('quote'))[:40] for f in facts[:3] if isinstance(f, dict)) or '-'
        ws.append([i, r['id'], r.get('title'), maas.get(r['id'], ''),
                   '/'.join(ts) or '无', wl_txt, f_txt, a.get('confidence'),
                   '/'.join(RV.assess(a).get('reasons') or []) or '-',
                   r.get('frames'), r.get('total_s'), r.get('total_tokens'), '', '', '', '', ''])
    for c in ws[1]:
        c.fill, c.font, c.border = HF, HFONT, BD
        c.alignment = Alignment(wrap_text=True, vertical='center', horizontal='center')
    for row in ws.iter_rows(min_row=2):
        for j, c in enumerate(row, 1):
            c.border, c.font, c.alignment = BD, Font(size=9), WRAP
            if j >= 13:
                c.fill = HUMAN
    widths = [5, 10, 30, 42, 12, 26, 40, 10, 22, 7, 9, 9, 18, 16, 12, 18, 26]
    for k, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(k)].width = w
    ws.freeze_panes = 'C2'
    n = ws.max_row
    dv1 = DataValidation(type='list', formula1='"有,无,看不清"', allow_blank=True)
    dv2 = DataValidation(type='list', formula1='"压线,占两个车位,堵通道,停人行道或黄线区,逆行,闯红灯,停禁停区,无违规,看不清"', allow_blank=True)
    dv3 = DataValidation(type='list', formula1='"对,错,部分"', allow_blank=True)
    ws.add_data_validation(dv1); ws.add_data_validation(dv2); ws.add_data_validation(dv3)
    dv1.add('M2:M%d' % n); dv2.add('N2:N%d' % n); dv3.add('P2:P%d' % n)
    ws2 = wb.create_sheet('口径')
    notes = [
        ['填法', '只填浅黄列（M–Q）；其余只读'],
        ['是否有违规', '有 / 无 / 看不清（画面本身无法判断）'],
        ['违规类型', VIO],
        ['证据帧', '写帧号，如 3,4；没有写 -'],
        ['系统是否正确', '对 / 错 / 部分（类型对但帧不对算部分）'],
        ['判定原则', '画面里没有的，不能因为标题写了就标“有”；拿不准一律“看不清”'],
        ['样本口径', '226 条随机抽 30 条，排除已用于调规则的 28 条与 car30 20 条'],
        ['证据源', 'MaaS 已抽帧（2–17 帧），不是两遍式 12 帧；只验证规则在未见内容上的表现'],
        ['用途', '留出验证：确认 20 条那组 100%/85.7% 是否过拟合'],
    ]
    for r in notes:
        ws2.append(r)
    ws2.column_dimensions['A'].width = 14
    ws2.column_dimensions['B'].width = 86
    for row in ws2.iter_rows(min_row=1):
        row[0].font = Font(bold=True)
        row[1].alignment = WRAP
    out = os.path.join(ROOT, outname)
    wb.save(out)
    print(out, 'rows=', n - 1)


if __name__ == '__main__':
    main()