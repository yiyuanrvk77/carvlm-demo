# -*- coding: utf-8 -*-
"""把金标 + 修正后系统判定做成结果对照表。"""
import json, os, re, sys
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import violations as V

SRC = r'C:\Users\jinxi\Downloads\car30金标-实时配置12帧-20261220-全填.xlsx'
OUT = os.path.join(os.path.dirname(HERE), 'car30金标-结果对照-20261220.xlsx')

THIN = Side(style='thin', color='D9D9D9')
BD = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HF = PatternFill('solid', fgColor='1F4E79')
HFONT = Font(color='FFFFFF', bold=True, size=10)
WRAP = Alignment(wrap_text=True, vertical='top')
OKF = PatternFill('solid', fgColor='E8FFEA')
BADF = PatternFill('solid', fgColor='FFECE8')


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
    wb = openpyxl.load_workbook(SRC, data_only=True)
    rows = list(wb['金标回填'].iter_rows(values_only=True))
    head = [str(h) for h in rows[0]]
    idx = {h: i for i, h in enumerate(head)}
    sysrows = {r['id']: r for r in json.load(open(os.path.join(HERE, 'results', 'car30_final', 'car30.json'), encoding='utf-8')) if r.get('status') == 'ok'}

    out = openpyxl.Workbook()
    ws = out.active
    ws.title = '逐条对照'
    cols = ['用例', '标题', 'Maas链接', '人工·有违规', '人工·类型', '人工·证据帧',
            '系统·原判定', '系统·修正后', '命中', '严格对错', '备注']
    ws.append(cols)
    tp = fp = fn = tn = 0
    strict_tp = 0
    pos = 0
    for r in rows[1:]:
        cid = str(r[idx['用例']])
        has = str(r[idx['人工·是否有违规(有/无/看不清)']] or '')
        htype = str(r[idx['人工·违规类型']] or '')
        frames = str(r[idx['人工·证据帧']] or '')
        correct = str(r[idx['人工·系统是否正确(对/错/部分)']] or '')
        note = str(r[idx['人工·备注']] or '')
        old = str(r[idx['系统·违规类型']] or '-')
        sr = sysrows.get(cid, {})
        new = [v['type'] for v in V.extract(parse(sr.get('answer') or ''))]
        newtxt = '/'.join(new) or '-'
        if has == '有':
            pos += 1
            if new:
                tp += 1
                hit = 'TP'
                ok = '部分' if correct == '部分' else '对'
                if ok == '对':
                    strict_tp += 1
            else:
                fn += 1; hit = 'FN'; ok = '错'
        elif has == '无':
            if new:
                fp += 1; hit = 'FP'; ok = '错'
            else:
                tn += 1; hit = 'TN'; ok = '对'
        else:
            hit = '—'; ok = '—'
        ws.append([cid, r[idx['标题']], r[idx['Maas任务链接']], has, htype, frames, old, newtxt, hit, ok, note])
        ws.cell(row=ws.max_row, column=9).fill = OKF if hit in ('TP', 'TN') else (BADF if hit in ('FP', 'FN') else PatternFill())
    for i, _ in enumerate(cols, 1):
        c = ws.cell(row=1, column=i)
        c.fill, c.font, c.border = HF, HFONT, BD
        c.alignment = Alignment(wrap_text=True, vertical='center', horizontal='center')
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.border, c.font, c.alignment = BD, Font(size=9), WRAP
    for i, w in enumerate([10, 34, 44, 10, 14, 12, 16, 16, 8, 8, 40], 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = 'B2'

    m = out.create_sheet('指标')
    def line(a, b='', c=''):
        m.append([a, b, c])
    m.append(['指标', '宽松（类型对上就算对）', '严格（帧不符算部分）'])
    for i in range(1, 4):
        cc = m.cell(row=1, column=i); cc.fill, cc.font, cc.border = HF, HFONT, BD
    line('人工有违规', pos, pos)
    line('系统判有', tp + fp, tp + fp)
    line('TP', tp, strict_tp)
    line('FP', fp, fp)
    line('FN', fn, pos - strict_tp)
    line('精确率', '%.1f%%' % (100.0 * tp / (tp + fp)) if tp + fp else '-',
         '%.1f%%' % (100.0 * strict_tp / (tp + fp)) if tp + fp else '-')
    line('召回率', '%.1f%%' % (100.0 * tp / pos) if pos else '-',
         '%.1f%%' % (100.0 * strict_tp / pos) if pos else '-')
    line('负样本过判', '%d/%d' % (fp, fp + tn), '%d/%d' % (fp, fp + tn))
    line('', '', '')
    line('说明', 'c30-25 人工标“部分”（类型对、引用帧不符），宽松记 TP、严格不记', '')
    line('说明', '规则在同批 20 条上调过，属 in-sample，需留出集验证', '')
    for row in m.iter_rows(min_row=2):
        for c in row:
            c.border = BD; c.alignment = WRAP; c.font = Font(size=10)
    m.column_dimensions['A'].width = 18
    m.column_dimensions['B'].width = 46
    m.column_dimensions['C'].width = 46

    out.save(OUT)
    print(OUT)
    print('TP', tp, 'FP', fp, 'FN', fn, 'TN', tn, 'strictTP', strict_tp, 'pos', pos)


if __name__ == '__main__':
    main()