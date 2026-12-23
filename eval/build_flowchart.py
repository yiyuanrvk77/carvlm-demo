# -*- coding: utf-8 -*-
"""生成摘要主出口 + 判定支路 + 双指标评测的 v3 流程图。"""
from PIL import Image, ImageDraw, ImageFont
import math
import os

W, H = 1800, 1700
im = Image.new('RGB', (W, H), 'white')
d = ImageDraw.Draw(im)


def font(sz, bold=False):
    for p in (('C:/Windows/Fonts/msyhbd.ttc' if bold else 'C:/Windows/Fonts/msyh.ttc'),
              'C:/Windows/Fonts/simhei.ttf'):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, sz)
            except Exception:
                pass
    return ImageFont.load_default()


F_T = font(38, True); F_L = font(25, True); F_H = font(21, True)
F_B = font(18); F_S = font(16); F_XS = font(15)


def box(x, y, w, h, lines, fill='#f7f9fc', outline='#9aa7b8', title=None, tc='#1d2129', hh=None):
    d.rounded_rectangle([x, y, x+w, y+h], radius=10, fill=fill, outline=outline, width=2)
    cy = y + 10
    if title:
        d.text((x+13, cy), title, font=(hh or F_H), fill=tc)
        cy += 30
    for ln in lines:
        d.text((x+13, cy), ln, font=F_B, fill='#3a4452')
        cy += 24
    return (x, y, w, h)


def arrow(x1, y1, x2, y2, color='#6b7a90', width=3):
    d.line([x1, y1, x2, y2], fill=color, width=width)
    ang = math.atan2(y2-y1, x2-x1)
    for da in (2.65, -2.65):
        d.line([x2, y2, x2-15*math.cos(ang+da), y2-15*math.sin(ang+da)], fill=color, width=width)


def label(x, y, text, color='#4e5969', f=None):
    d.text((x, y), text, font=(f or F_S), fill=color)


# title
d.text((50, 24), 'carvlm v3 流程图：摘要主出口 + 判定支路 + 自适应选帧（2026-12-23）', font=F_T, fill='#1d2129')
d.text((50, 75), '目标：读摘要 ≈ 直接看视频；摘要、判定、可举证、实体级误报分账。判定侧自适应选帧仍守 6 帧预算。',
       font=F_S, fill='#4e5969')

# input + same-frame gate
box(50, 120, 220, 78, ['作品内容进入'], title='① 内容', fill='#f2f3f5')
box(330, 112, 500, 94, ['同一条内容内帧全相同 → 静态图', '与其他条重复 → 复用原摘要', '否则 → 视频多模态'], title='② 同帧前置门', fill='#eef5ff', outline='#7aa7e8')
box(890, 105, 230, 82, ['单图摘要', '1 张图也产出四槽'], title='静态图', fill='#eefaf3', outline='#6cc49a')
box(1170, 105, 230, 82, ['复用原条摘要', '不重复调用', '按转载/搬运单列'], title='重复条', fill='#f6f0ff', outline='#a98adf')
box(1450, 112, 300, 94, ['视频多模态', '摘要与判定分两套取帧'], title='视频', fill='#fff7e8', outline='#e5b567')
arrow(270, 159, 330, 159); arrow(830, 159, 890, 146); arrow(830, 159, 1170, 146); arrow(830, 159, 1450, 159)

# summary lane
d.rounded_rectangle([40, 240, 1760, 610], radius=14, fill='#f4f8ff', outline='#9bbcff', width=2)
d.text((58, 250), '摘要主出口（无条件；判不判得出违规都必须有）', font=F_L, fill='#165dff')
box(65, 292, 340, 125, ['12–16 帧低密度', 'MaaS-only: 平台全帧 maas_even', '不退回 6 帧判定帧'], title='③ 摘要帧（新版）', fill='#eaf2ff', outline='#78a6ef')
box(455, 292, 430, 125, ['画面视觉 facts（带时间）', 'OCR：车牌/路牌/店招/时间地点', '音频：鸣笛/急刹/争吵/BGM', '标题：仅 metadata，不冒充画面'], title='④ 多源旁路', fill='#eefaf3', outline='#67ba91')
box(935, 292, 350, 125, ['统一事实集', '每条带 source + frame/time', '规则层不读取摘要事实'], title='⑤ 事实融合', fill='#fff7e8', outline='#dfae57')
box(1335, 292, 395, 125, ['what_happened 发生了什么（分时段）', 'brands_models 品牌/型号（主体/他车/门店/产品）', 'location 在哪', 'disposition 是否需投诉/处置'], title='⑥ 四槽位', fill='#fdf1f5', outline='#d88aa1')
arrow(405, 354, 455, 354); arrow(885, 354, 935, 354); arrow(1285, 354, 1335, 354)

box(65, 455, 480, 112, ['machine_facts：可核对的来源 + 帧号/时间戳', '给抽检、评测、规则审计使用'], title='⑦ 机器事实版', fill='#f7f9fc', outline='#9aa7b8')
box(600, 455, 480, 112, ['human_summary：自然语言叙述', '不出现帧号、quote、内部字段名', '这是「读摘要≈看视频」的验收对象'], title='⑧ 人读摘要版', fill='#eef5ff', outline='#7aa7e8')
box(1135, 455, 595, 112, ['缺失信息必须显式写「画面未呈现」并标 source=none', '品牌/型号/地点可来自 visual / OCR / audio / title_metadata，但来源分开'], title='输出约束', fill='#f2f6ff', outline='#a8c0ff')
arrow(1530, 417, 360, 455, color='#165dff')
arrow(1530, 417, 840, 455, color='#165dff')
arrow(1530, 417, 1430, 455, color='#165dff')

# decision lane
d.rounded_rectangle([40, 645, 1760, 1000], radius=14, fill='#f5fbf7', outline='#86c8a7', width=2)
d.text((58, 655), '判定支路（只回答能不能自动处置；摘要已在上方独立产出）', font=F_L, fill='#237804')
box(65, 700, 285, 110, ['6 帧预算', '运动峰值 + Laplacian', '全片覆盖 + 质量门回退'], title='⑨ 自适应判定帧', fill='#eefaf3', outline='#67ba91')
box(385, 700, 245, 110, ['帧数 <2 → 不可判', '不交多模态，但仍保留摘要'], title='硬门', fill='#fff7e8', outline='#dfae57')
box(665, 700, 285, 110, ['标题/标签不得进画面提示', '命中 → 阻断判定提示'], title='泄露审计', fill='#fdf1f5', outline='#d88aa1')
box(985, 700, 330, 110, ['视觉模型只出 facts / wheel_line / brand', '不下结论'], title='证据模型', fill='#eef5ff', outline='#7aa7e8')
box(1350, 680, 380, 145, ['wheel_line → 事实→类型', '三条闸门 + 他牌门', 'brand=target_brand（当前=理想）', 'brand_evidence≠unknown 才判'], title='规则层（target_brand 配置）', fill='#f2f6ff', outline='#a8c0ff')
arrow(350, 755, 385, 755); arrow(630, 755, 665, 755); arrow(950, 755, 985, 755); arrow(1315, 755, 1350, 755)

box(1020, 855, 350, 110, ['证据充分 → 违规类型 + 证据帧/依据', '处置动作仍与摘要分栏'], title='⑩ 自动处置出口', fill='#eefaf3', outline='#67ba91')
box(1410, 855, 320, 110, ['证据不足 / 低置信 → 人工', '只影响处置，不影响摘要'], title='复核队列', fill='#fff7e8', outline='#dfae57')
arrow(1540, 825, 1195, 855); arrow(1540, 825, 1570, 855)

# evaluation lane
d.rounded_rectangle([40, 1035, 1760, 1335], radius=14, fill='#f8f8fa', outline='#a7adb8', width=2)
d.text((58, 1045), '评测与开工门（不进线上链路）', font=F_L, fill='#1d2129')
box(65, 1085, 355, 120, ['判定 P/R', '每案 3 跑 → 多数票', '测试池只作防回退'], title='指标 A', fill='#eefaf3', outline='#67ba91')
box(450, 1085, 500, 120, ['摘要要素召回 + claim 校验', '四槽/实体/证据/时间', '品牌提及 vs 判定可举证分开'], title='指标 B（新版）', fill='#eef5ff', outline='#7aa7e8')
box(980, 1085, 330, 120, ['video=82 / mixed=64', 'article=3 / single=0 / reuse=0', '三类不混算'], title='分母（新版）', fill='#f6f0ff', outline='#a98adf')
box(1340, 1085, 390, 155, ['金标 == 人工裁决，空壳金标拦截', '测试池/开发池/规则/下架分别指纹', '下架 33 条剔出分母', '三跑多数票缺失 → exit 2', '摘要四槽/来源/人读去帧号校验'], title='开工门（代码断言）', fill='#fdf1f5', outline='#d88aa1')
arrow(420, 1145, 450, 1145); arrow(950, 1145, 980, 1145); arrow(1310, 1145, 1340, 1145)

# bottom outcomes
d.rounded_rectangle([40, 1350, 1760, 1585], radius=14, fill='#f3fff7', outline='#67ba91', width=2)
d.text((58, 1360), '2026-12-23 技术更新与真实 A/B（只报已验证，不报计划）', font=F_L, fill='#237804')
box(65, 1400, 820, 150, ['自适应选帧：帧间运动 + Laplacian 清晰度 + 全片覆盖槽', '清晰度门失败 → coverage/even fallback；仍 6 帧预算', '15 条 A/B：完成 11→13，正例类型命中 0→3', '平均 tokens 9,786→9,732/call；p50 10.31→12.50s'], title='选帧（已接入 run.py / frames.py）', fill='#eefaf3', outline='#67ba91')
box(925, 1400, 810, 150, ['MaaS 摘要 12 帧：maas_even；b5-93 17.3k tokens/10.2s', '品牌：target_brand 配置 + brand_evidence 门；confirmed_target', 'dHash：180 张选帧/52 近重；crop-only = 负结果', '未接：RapidOCR / ASR / 开放词表；不能算已完成'], title='数据契约与边界', fill='#f7f9fc', outline='#9aa7b8')
d.text((70, 1633), '描述做宽（摘要无条件、全品牌/全环境）｜判定收窄（target_brand + brand_evidence + 规则冻结 + 证据不足挂起）｜成本与实体误报分开报。',
       font=F_H, fill='#1d2129')

out = 'assets/flowchart-20261223.png'
os.makedirs('assets', exist_ok=True)
im.save(out)
print('saved', out, os.path.getsize(out), 'bytes,', W, 'x', H)
