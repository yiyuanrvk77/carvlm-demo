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
    ("b5-19", "变道压线：原来被「压线收紧」规则丢掉，现在映射成变道加塞", "救回"),
    ("b5-46", "停在机动车通行路面：规则原来只认「通道/出入口」", "救回"),
    ("b5-16", "银车停在机动车道：模型只写了「两车同向行驶」——证据不足", "漏判"),
    ("b5-22", "嘲讽内容非真违规：系统判「堵通道」——已知误报", "误报"),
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
        tag = {"救回": "ok", "漏判": "warn", "误报": "bad"}.get(kind, "na")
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
.box .s{color:#86909c;font-size:11.5px}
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
<h1>carvlm 证据层 · 当前链路与实测</h1>
<p class="lead">目标不是研判，而是<b>分析准确度 + 违规事实召回率</b>；<b>误报一条也不能涨</b>。
这一页展示现行链路、最新指标，以及 4 条可核对的样例（平台原分析 vs 现行策略 vs 人工标注）。</p>"""

    H += """<h2>一、现行链路</h2><div class="flow">
<div class="row">
  <div class="box"><b>① 取帧</b><span class="s">均匀 6 帧（原生 1080）/ 两遍事件窗 / 混帧<br>长视频 &gt;90s 自动切片</span></div>
  <div class="arw">→</div>
  <div class="box"><b>② 泄露审计</b><span class="s">标题/标签不得进画面提示<br>命中即阻断</span></div>
  <div class="arw">→</div>
  <div class="box"><b>③ 视觉模型</b><span class="s">doubao-seed-2-1-lite<br>只输出「看得见的事实」+ 帧号</span></div>
  <div class="arw">→</div>
  <div class="box"><b>④ 规则层</b><span class="s">wheel_line 结构证据优先<br>8 类违规 + 事实→类型映射</span></div>
</div>
<div class="row" style="margin-top:10px">
  <div class="box"><b>⑤ 三条闸门 + 他牌门</b><span class="s">仅 1 帧不判堵通道；斑马线行驶不判压线；<br>路肩需车轮压上；他牌车不作违规主体</span></div>
  <div class="arw">→</div>
  <div class="box"><b>⑥ 复核队列</b><span class="s">结构冲突 / 缺证据 / 低置信带证据<br>→ 人工</span></div>
  <div class="arw">→</div>
  <div class="box"><b>⑦ 输出</b><span class="s">violations + 证据帧 + 依据<br>可选：三跑多数票</span></div>
  <div class="arw">→</div>
  <div class="box"><b>⑧ 研判模式（可选）</b><span class="s">第二遍只描述不判定<br>信息量 1.2 → 6.7 条/案</span></div>
</div>
<div class="row" style="margin-top:10px">
  <div class="box" style="flex:1 1 100%"><b>评测与治理（不进线上链路）</b>
    <span class="s">人工标注（事实层/处置层/可引用性）→ 金标修正 → 回归集 v2（开发池 161 / 测试池 33）→ eval_split 防回退；
    下架用例剔除；单跑方差大 → 出指标用三跑取多数</span></div>
</div></div>"""

    H += """<h2>二、最新实测（2026-12-21 夜）</h2><div class="stats">
<div class="stat"><div class="k">判定精确率</div><div class="v">90.9%<small> / 24 条可算</small></div></div>
<div class="stat"><div class="k">判定召回率</div><div class="v">58.8%<small> / 7 条漏判全在证据层</small></div></div>
<div class="stat"><div class="k">车标（能认定时认对）</div><div class="v">74%<small> 保留标题提示后</small></div></div>
<div class="stat"><div class="k">行为召回</div><div class="v">85%<small> 有违规→写出事实</small></div></div>
<div class="stat"><div class="k">信息量（研判模式）</div><div class="v">6.7<small> 条/案，100% 带帧</small></div></div>
<div class="stat"><div class="k">单条成本</div><div class="v">9.7k<small> tokens / 6.8s（研判模式 18.5k / 14.3s）</small></div></div>
</div>
<p class="note">口径：182 条采集用例剔除平台下架 33 条 → 149 条活跃，其中人工已标注 34 条（旧金标在已标注里错 6 条，已修正）。
单跑方差大（同配置两次跑 TP 6 vs 9），对外数字需三跑取多数。</p>"""

    H += "<h2>三、四条样例（可核对）</h2>" + "".join(cards)

    H += """<h2>四、口径与边界</h2><table>
<tr><th>项</th><th>结论</th></tr>
<tr><td>取帧</td><td>均匀 6 帧原生：沉默 12→9/34、召回 27.3%→36.4%、tokens -20%；混帧有害；12 帧无增益</td></tr>
<tr><td>信息量</td><td>两遍调用（违规+描述）实测信息量 1.2→6.7 条/案，成本 +90%，建议做成研判模式开关</td></tr>
<tr><td>车标</td><td>问题在帧清晰度，不在模型不认识；不建图片库，走原生分辨率 + 主体大图</td></tr>
<tr><td>瞬态违规</td><td>逆行/闯红灯真实样本 4/1 条（多为否定句），需专门造样本后验证事件窗</td></tr>
<tr><td>误报</td><td>当前 1 条（b5-22）；新增规则全部离线验证零新增误报，宁可漏判不放松口径</td></tr>
<tr><td>可引用性</td><td>结构 100% 合规（带帧号、帧号在范围内），语义对率 23.5% 待提升</td></tr>
</table>
<p class="note" style="margin-top:18px">详细文档：<a href="策略流程图-现行-20261222.md">策略流程图 v2</a> · 
<a href="解决方案-证据层-20261221.md">证据层解决方案</a> · <a href="验收指标-20261221.md">验收指标</a></p>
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
