# -*- coding: utf-8 -*-
from PIL import Image, ImageDraw, ImageFont
import os
W, H = 1800, 1240
im = Image.new('RGB', (W, H), 'white')
d = ImageDraw.Draw(im)
def font(sz, bold=False):
    for p in (('C:/Windows/Fonts/msyhbd.ttc' if bold else 'C:/Windows/Fonts/msyh.ttc'), 'C:/Windows/Fonts/simhei.ttf'):
        if os.path.exists(p):
            try: return ImageFont.truetype(p, sz)
            except Exception: pass
    return ImageFont.load_default()
F_T = font(40, True); F_H = font(26, True); F_B = font(20); F_S = font(17)
def box(x, y, w, h, lines, fill='#f7f9fc', outline='#9aa7b8', title=None, tc='#1d2129'):
    d.rounded_rectangle([x, y, x+w, y+h], radius=10, fill=fill, outline=outline, width=2)
    cy = y + 12
    if title:
        d.text((x+14, cy), title, font=F_H, fill=tc); cy += 34
    for ln in lines:
        d.text((x+14, cy), ln, font=F_B, fill='#3a4452'); cy += 26
    return (x, y, w, h)
def arrow(x1, y1, x2, y2, color='#6b7a90'):
    d.line([x1, y1, x2, y2], fill=color, width=3)
    import math
    ang = math.atan2(y2-y1, x2-x1)
    for da in (2.6, -2.6):
        d.line([x2, y2, x2-16*math.cos(ang+da), y2-16*math.sin(ang+da)], fill=color, width=3)
d.text((50, 30), 'carvlm 现行链路流程图（2026-12-22）', font=F_T, fill='#1d2129')
d.text((50, 84), '目标：分析准确度 + 违规事实召回率；误报一条也不能涨。指标：P 91.7% / R 57.9% / 误报 1 条 / 挂起 18.1% / 自动处置 81.9%', font=F_S, fill='#4e5969')
# Row1
b1 = box(50, 130, 250, 78, ['作品内容进入'], title='① 内容')
b2 = box(340, 130, 330, 110, ['有本地视频 → 探测时长', '无 → 取平台帧（<6 帧则回退原片）'], title='② 取帧')
b3 = box(710, 130, 420, 110, ['>90s → 两遍切片（6fps→窗口→3fps）', 'even 均匀 6 帧原生｜event 事件窗 8 帧｜mixed'], title='③ 取帧模式')
b4 = box(1170, 130, 270, 110, ['帧数 < 2 → 不可判（0 token）', '不硬判 / 转人工'], title='④ 硬门')
b5 = box(1480, 130, 270, 110, ['标题/标签不得进画面提示', '命中 → 阻断'], title='⑤ 泄露审计')
arrow(300, 170, 340, 170); arrow(670, 170, 710, 170); arrow(1130, 170, 1170, 170); arrow(1440, 170, 1480, 170)
# Row2
b6 = box(50, 330, 470, 130, ['① wheel_line 结构证据优先（车轮-标线四元组）', '② 事实→类型映射（8 类枚举 + 语义）', '③ 三条闸门 + 他牌门'], title='⑥ 规则层（确定性）')
b7 = box(560, 330, 450, 130, ['· 堵通道要落点证据，单帧不判', '· 斑马线线上遇行驶描述不判压线', '· 路肩/绿化带需车轮/车身压上或进入', '· 他牌车不作违规主体（禁止误报）'], title='闸门')
b8 = box(1050, 330, 320, 130, ['证据不足 → 复核队列', '挂起率 18.1%'], title='⑦ 挂起 / 复核')
b9 = box(1410, 330, 340, 130, ['证据充分 → 输出违规 + 证据帧', '自动处置率 81.9%'], title='⑧ 输出')
arrow(520, 395, 560, 395); arrow(1010, 395, 1050, 395); arrow(1370, 395, 1410, 395)
# arrow from 视觉模型 down to rules: draw a vertical arrow at right
d.line([1600, 240, 1600, 300], fill='#6b7a90', width=3)
d.line([1600, 300, 270, 300], fill='#6b7a90', width=3)
arrow(270, 300, 270, 330)
d.text((900, 280), '视觉模型：doubao-seed-2-1-lite，只输出看得见的事实 + 帧号（facts / wheel_line / brand）', font=F_B, fill='#1d2129')
# Row3
b10 = box(50, 530, 400, 120, ['出指标 → 三跑多数票（25–27s）', '实时链路 → 单跑 6.8s / 9.7k tokens'], title='⑨ 出指标 / 上线')
b11 = box(500, 530, 500, 120, ['研判模式 → 第二遍只描述不判定', 'desc_facts 6.7 条/案，100% 带帧（不参与判定）'], title='⑩ 研判模式（可选）')
b12 = box(1050, 530, 700, 120, ['标注页（车标 / 行为 / 可引用性 / 处置判断）→ 标注总表 → 金标修正', '→ 回归集 v2（开发池 161 / 测试池 33）→ eval_split（回退退出码 2）'], title='11. 评测与治理环（不进线上链路）')
arrow(450, 590, 500, 590); arrow(1000, 590, 1050, 590)
# bottom summary strip
d.rounded_rectangle([50, 710, 1750, 990], radius=10, fill='#f2f6ff', outline='#a8c0ff', width=2)
d.text((70, 726), '关键口径（2026-12-22）', font=F_H, fill='#1d2129')
kv = ['判定：P 91.7% / R 57.9%（26 条可算，已标 37/149，1 条误报）',
      '证据层：车标认对 74%｜合理弃权 88.9%｜行为召回 81.8%｜可引用性对率 21.6%',
      '信息量：存量 0.67 条/案 → 研判模式 6.7 条/案（平台原分析 4.9 条）',
      '取帧：均匀 6 帧原生（沉默 12→9/34、召回 +9.1pp、tokens -20%）已验证；事件窗 8 帧 @768 为原基线',
      '成本：单跑 9.7k tokens / 6.8s；研判模式 18.5k / 14.3s；长视频切片 18k / 13–21s',
      '治理：旧金标 37 条错 6 条已按标注修正；平台下架 33 条剔除；回归集 v2 锁定防回退']
yy = 770
for k in kv:
    d.text((70, yy), '· ' + k, font=F_B, fill='#1d2129'); yy += 34
out = 'assets/flowchart-20261222.png'
os.makedirs('assets', exist_ok=True)
im.save(out)
print('saved', out, os.path.getsize(out), 'bytes,', W, 'x', H)