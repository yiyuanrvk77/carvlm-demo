# -*- coding: utf-8 -*-
"""生成静态演示页 evidence-v2.html：流程图 + 关键指标 + 4 条前后对比样例（含帧缩略图）。

为什么要有这一页：给卢章/金鑫一个能直接打开、不依赖本地数据目录的 demo，
说明「证据层」现在做到什么程度、前后差别在哪、误报底线有没有守住。
"""
from __future__ import annotations

import base64
import glob
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import metrics as M  # noqa: E402
import violations as VIO  # noqa: E402

CASES = [
    ("b5-19", "变道加塞：事实写到了，但主体为 unknown，品牌门后按口径不下违规结论", "漏判"),
    ("b5-46", "停在机动车通行路面：规则原来只认「通道/出入口」", "救回"),
    ("b5-16", "银车停在机动车道：模型只写了「两车同向行驶」——证据不足", "漏判"),
    ("b5-22", "嘲讽内容非真违规：旧规则曾判「堵通道」，品牌门后不下违规结论", "门控修复"),
]


def esc(s):
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def load_answers():
    rows = {}
    for run in ("b5run_all", "b5xrun"):
        p = os.path.join(HERE, "results", run)
        if os.path.isdir(p):
            for r in M.ok_rows(M.load_rows(p)):
                rows.setdefault(str(r["id"]), r)
    return rows


def frame_thumbnails(cid, n=3):
    out = []
    for run in ("b5run_all", "b5xrun"):
        d = os.path.join(HERE, "results", run, "frames", cid)
        if not os.path.isdir(d):
            continue
        files = sorted(glob.glob(os.path.join(d, "**", "*.jpg"), recursive=True))[:n]
        for p in files:
            try:
                from PIL import Image
                im = Image.open(p).convert("RGB")
                w = 300
                im = im.resize((w, int(im.height * w / im.width)), Image.LANCZOS)
                buf = io.BytesIO()
                im.save(buf, format="JPEG", quality=68)
                out.append("data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode())
            except Exception:
                continue
    return out


def main():
    rows = load_answers()
    try:
        cache = json.load(open(os.path.join(HERE, "maas-detail-cache.json"), encoding="utf-8"))
    except Exception:
        cache = {}
    try:
        labels = json.load(open(os.path.join(ROOT, "证据召回-标注-总表-20261221.json"), encoding="utf-8"))
    except Exception:
        labels = {}

    cards = []
    for cid, note, kind in CASES:
        r = rows.get(cid) or {}
        ans = M.parse_answer(r.get("answer") or "")
        facts = [f for f in (ans.get("facts") or []) if isinstance(f, dict)]
        types = VIO.types(ans)
        brand = str((ans.get("subject") or {}).get("brand") or "unknown")
        dt = cache.get(cid) or {}
        plat_sum = str(dt.get("ai_summary") or "")[:220]
        pf = "".join("<li>%s</li>" % esc(_p(f)) for f in (dt.get("facts") or [])[:4])
        cf = "".join("<li>%s <span class='fr'>帧%s</span></li>" % (esc(str(f.get("quote"))[:70]), f.get("frames"))
                     for f in facts[:4]) or "<li>（无）</li>"
        lab = labels.get(cid) or {}
        imgs = "".join('<img src="%s">' % u for u in frame_thumbnails(cid))
        tag = {"救回": "ok", "漏判": "warn", "误报": "bad", "门控修复": "ok"}.get(kind, "na")
        cards.append("""<section class="case">
  <div class="chead"><b>%s</b><span class="tag %s">%s</span><span class="note">%s</span></div>
  <div class="cbody">
    <div class="col plat"><h4>平台原分析（旧）</h4><p>%s</p><ul>%s</ul></div>
    <div class="col cur"><h4>现行策略（新）</h4><p>品牌 <b>%s</b>｜判定 <b>%s</b>｜facts %d</p><ul>%s</ul>
      <div class="note">人工标注：%s %s</div></div>
  </div>
  <div class="thumbs">%s</div>
</section>""" % (cid, tag, kind, esc(note), esc(plat_sum or "（无缓存）"), pf or "<li>（无）</li>",
                 esc(brand), esc("/".join(types) or "无"), len(facts), cf,
                 esc(str(lab.get("act") or "-")), esc(str(lab.get("act_type") or "")), imgs))

    H = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>carvlm 证据层 · 当前链路与实测</title><style>
*{box-sizing:border-box}body{margin:0;background:#f5f6f8;color:#1d2129;
  font:14px/1.75 -apple-system,"PingFang SC","Microsoft YaHei",sans-serif}
.wrap{max-width:1080px;margin:0 auto;padding:28px 18px 60px}
h1{font-size:24px;margin:0 0 6px}h2{font-size:17px;margin:34px 0 10px}
.lead{color:#4e5969;margin:0 0 18px}
.flow{background:#fff;border:1px solid #e5e6eb;border-radius:8px;padding:16px}
.row{display:flex;gap:10px;align-items:stretch;flex-wrap:wrap}
.box{flex:1 1 180px;border:1px solid #c9cdd4;border-radius:6px;padding:8px 10px;background:#fcfcfd;font-size:12.5px}
.box b{display:block;font-size:12.5px;margin-bottom:2px}
.box .s{color:#86909c;font-size:11.5px}.banner{background:#fff7e8;border:1px solid #ffd591;border-radius:8px;padding:9px 12px;color:#8a4b00;margin:10px 0}.notice{background:#f6fbff;border:1px solid #b8d8ff;border-radius:8px;padding:9px 12px;margin:10px 0}
.arw{display:flex;align-items:center;color:#86909c;font-size:16px}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.stat{background:#fff;border:1px solid #e5e6eb;border-radius:8px;padding:10px 12px}
.stat .k{color:#86909c;font-size:12px}.stat .v{font-size:20px;font-weight:600}
.stat .v small{font-size:12px;font-weight:400;color:#86909c}
.case{background:#fff;border:1px solid #e5e6eb;border-radius:8px;padding:12px 14px;margin-bottom:12px}
.chead{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:8px}
.chead .note{color:#4e5969;font-size:12.5px}
.tag{border-radius:3px;padding:0 6px;font-size:11.5px}
.tag.ok{background:#f6ffed;color:#237804;border:1px solid #b7eb8f}
.tag.warn{background:#fff7e8;color:#d25f00;border:1px solid #ffd591}
.tag.bad{background:#fff1f0;color:#cb2634;border:1px solid #ffccc7}
.cbody{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.col{border:1px solid #f0f1f3;border-radius:6px;padding:8px 10px;background:#fcfcfd;font-size:12.5px}
.col h4{margin:0 0 4px;font-size:12px;color:#86909c;font-weight:normal}
.col p{margin:0 0 6px;color:#4e5969;max-height:80px;overflow:auto}
.col ul{margin:0;padding-left:16px}
.fr{color:#86909c;font-size:11px}.note{color:#86909c;font-size:12px}
.thumbs{display:flex;gap:6px;margin-top:8px;overflow-x:auto}
.thumbs img{height:120px;border-radius:4px}
table{border-collapse:collapse;width:100%;background:#fff;font-size:13px}
th,td{border-bottom:1px solid #f0f1f3;padding:6px 8px;text-align:left}
th{background:#fafbfc;color:#4e5969;font-weight:normal}
a{color:#165dff}
@media(max-width:720px){.cbody{grid-template-columns:1fr}}
</style></head><body><div class="wrap">
<h1>carvlm v3 · 摘要主出口 + 判定支路</h1>
<p class="lead">目标改为<b>读摘要 ≈ 直接看视频</b>：发生了什么 / 品牌型号 / 在哪 / 是否需处置。
摘要无条件产出；违规判定单独跑；判定 P/R 与信息要素召回分开报。</p>
<div class="banner">线上状态：carvlm 分析链路自 12-08 后未修改；12-13 是最新策略文档（仅采集/调度/样本清洗）；judge-smart 仍在评审。本页为离线评测 demo，不代表线上算法已更新。</div>"""

    H += """<h2>一、现行链路（v3）</h2><div class="flow">
<div class="row">
  <div class="box"><b>① 同帧前置门</b><span class="s">同条帧全相同 → 单图摘要<br>跨条重复 → 复用摘要<br>否则 → 视频多模态</span></div>
  <div class="arw">→</div>
  <div class="box"><b>② 摘要侧取帧</b><span class="s">12–16 帧全程低密度<br>按镜头 1–2 帧</span></div>
  <div class="arw">→</div>
  <div class="box"><b>③ 多源事实</b><span class="s">视觉 + OCR + 音频 + 标题/平台元数据<br>每条带 source + frame/time</span></div>
  <div class="arw">→</div>
  <div class="box"><b>④ 四槽位</b><span class="s">发生了什么 / 品牌型号 / 在哪 / 是否需处置<br>缺失写「画面未呈现」</span></div>
  <div class="arw">→</div>
  <div class="box"><b>⑤ 两份摘要</b><span class="s">机器事实版：带帧号<br>人读摘要版：无帧号</span></div>
</div>
<div class="row" style="margin-top:10px">
  <div class="box"><b>判定侧：判定帧</b><span class="s">均匀 6 帧原生<br>长视频事件窗 7–8 帧</span></div>
  <div class="arw">→</div>
  <div class="box"><b>泄露审计</b><span class="s">标题/标签不进判定视觉提示</span></div>
  <div class="arw">→</div>
  <div class="box"><b>视觉模型</b><span class="s">只出 facts / wheel_line / brand</span></div>
  <div class="arw">→</div>
  <div class="box"><b>规则层冻结</b><span class="s">结构证据 → 事实→类型<br>三条闸门 + 他牌门 + 品牌门</span></div>
  <div class="arw">→</div>
  <div class="box"><b>复核 / 输出</b><span class="s">证据不足进人工<br>充分才自动处置</span></div>
</div>
<div class="row" style="margin-top:10px">
  <div class="box" style="flex:1 1 100%"><b>评测与治理（不进线上链路）</b>
    <span class="s">判定 P/R（每案 3 跑多数票）｜信息要素召回（人工 covered / partial / missing / wrong（hallucination 单列））｜视频 / 静态图 / 重复条分母拆分；
    开工门拦截金标、测试池、下架、规则冻结、三跑票数和摘要结构问题。</span></div>
</div></div>"""

    H += """<h2>二、最新实测（2026-12-22 · v3 三跑 + 摘要）</h2><div class="stats">
<div class="stat"><div class="k">判定精确率</div><div class="v">100.0%<small> / TP 2 · FP 0</small></div></div>
<div class="stat"><div class="k">判定召回率</div><div class="v">10.5%<small> / TP 2 · FN 17</small></div></div>
<div class="stat"><div class="k">三跑 presence 一致</div><div class="v">23/26<small> 不一致按多数票</small></div></div>
<div class="stat"><div class="k">摘要出口</div><div class="v">26/26<small> 判定不足/复核也有摘要</small></div></div>
<div class="stat"><div class="k">摘要结构校验</div><div class="v">26/26<small> 四槽 + 来源 + 人读去帧号</small></div></div>
<div class="stat"><div class="k">信息要素召回</div><div class="v">待标注<small> 不拿结构通过冒充语义正确</small></div></div>
<div class="stat"><div class="k">摘要 tokens p50</div><div class="v">17.2k<small> 12 帧或复用判定帧</small></div></div>
<div class="stat"><div class="k">判定成本</div><div class="v">9.7k<small> tokens / 6.8s（单跑）</small></div></div>
<div class="stat"><div class="k">敏感性召回率</div><div class="v">18.2%<small> 剔 8 条人工不可辨识品牌</small></div></div>
<div class="stat"><div class="k">类型一致率</div><div class="v">50.0%<small> 1/2，仅诊断</small></div></div>
</div>
<div class="notice"><b>37 条逐条证据对照：</b><a href="evidence-37-v2.html">旧摘要 / 新 human_summary / 旧 facts / 新 facts / 对外判定 / MaaS 链接</a>（26 条有摘要，11 条 unclear/排除明确标无）。</div>
<div class="notice"><b>关键帧技术 A/B：</b><a href="frame-ab-demo.html">15 条 even vs adaptive 真实模型对照</a>（6 帧预算、逐案帧图和模型类型；单次调用，不作对外总指标）。</div>
<div class="notice"><b>2026-12-23 现行流程图：</b><a href="assets/flowchart-20261223.png">摘要主出口 + 判定支路 + 自适应选帧</a>（含 target_brand、brand_evidence、分母、A/B 技术更新）。</div>
<p class="note">口径：26 条可算样本三跑多数票；摘要与判定分开跑。信息要素召回需人工从视频列四类要素并标 covered / wrong；结构合规不等于摘要正确。</p>"""

    H += "<h2>三、四条样例（可核对）</h2>" + "".join(cards)

    H += """<h2>四、口径与边界</h2><table>
<tr><th>项</th><th>结论</th></tr>
<tr><td>取帧</td><td>判定侧均匀 6 帧原生；摘要侧 12–16 帧全程低密度。「12 帧零增益」只相对判定 P/R，不代表摘要信息覆盖无增益</td></tr>
<tr><td>摘要</td><td>v3 摘要为无条件主出口；四槽校验 26/26；机器事实版带帧号，人读版不带帧号</td></tr>
<tr><td>车标</td><td>问题在帧清晰度，不在模型不认识；不建图片库，走原生分辨率 + 主体大图</td></tr>
<tr><td>瞬态违规</td><td>逆行/闯红灯真实样本 4/1 条（多为否定句），需专门造样本后验证事件窗</td></tr>
<tr><td>品牌门</td><td>主体 brand ≠ 理想（他牌 + unknown）不下违规结论；描述仍保留，判定精确率 100.0%、误报 0</td></tr>
<tr><td>判定</td><td>v3 三跑 P 100.0% / R 10.5%，FP 0；单跑与规则重放数字降级为诊断，不作对外指标</td></tr>
<tr><td>可引用性</td><td>结构 100% 合规（带帧号、帧号在范围内），语义对率 22.2% 待提升（8/36；b3-043 全—已剔出）</td></tr>
</table>
<p class="note" style="margin-top:18px">详细文档：<a href="策略流程图-现行-20261222.md">v3 流程图</a> ·
<a href="评估-v3-三跑与摘要-20261222.md">v3 三跑与摘要实测</a> · <a href="信息要素标注-20261222.json">信息要素标注模板</a> · <a href="前后对照表-20261222.html">149 条前后对照表</a></p>
</div></body></html>"""

    out = os.path.join(ROOT, "evidence-v2.html")
    open(out, "w", encoding="utf-8").write(H)
    print("已写 %s（%d 条样例，%.0f KB）" % (out, len(cards), os.path.getsize(out) / 1024))
    return 0


def _p(f):
    if isinstance(f, dict):
        return str(f.get("quote") or f.get("desc") or f.get("text") or f)
    return str(f)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
