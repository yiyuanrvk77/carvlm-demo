# -*- coding: utf-8 -*-
import io, json, shutil, datetime
p = 'eval/../_merged37_v2.json'
p = '_merged37_v2.json'
shutil.copyfile(p, '_merged37_v2.before-gold-1223.json')
rows = json.load(io.open(p, encoding='utf-8'))
CH = {
 'b5-93': ('有·压线', '2026-12-23 金鑫确认：实际为压线（原标「堵通道」有误）；原判定=压线，模型三跑=压线 3/3 → 改标后该条转 TP。'),
 'b5-218': (None, '2026-12-23 金鑫确认：乱停车·堵通道，gold 不变（地下车库行车通道内停放）。'),
 'b5-6': (None, '2026-12-23 金鑫确认：有·占两个车位，gold 不变；注意本行「判定依据」记的是系统 wheel_line 盲道判定，与人工类型不一致，仅作参考。'),
}
for r in rows:
    cid = r.get('id')
    if cid in CH:
        new_type, note = CH[cid]
        old = r.get('人工行为类型')
        if new_type:
            r['人工行为类型'] = new_type
            r['裁决'] = '人工复核（2026-12-23 金鑫）'
        prev = (r.get('人工备注') or '').strip()
        r['人工备注'] = (note if prev in ('', '—') else prev + ' ｜ ' + note)
        print(cid, old, '->', r['人工行为类型'])
json.dump(rows, io.open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('saved', p)
