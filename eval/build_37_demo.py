# -*- coding: utf-8 -*-
"""Build evidence-37-v2.html from _merged37_v2.json + _exp_v3_all.jsonl."""
import json, os, html

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rows = json.load(open(os.path.join(ROOT, "_merged37_v2.json"), encoding="utf-8"))
v3 = {}
for line in open(os.path.join(ROOT, "_exp_v3_all.jsonl"), encoding="utf-8"):
    if line.strip():
        r = json.loads(line)
        v3[r["id"]] = r

def answer_obj(s):
    try:
        return json.loads(s) if isinstance(s, str) else (s or {})
    except Exception:
        return {}

out = []
for r in rows:
    v = v3.get(r["id"])
    ans = answer_obj(v.get("answer")) if v else {}
    old_facts = [{"text": x.get("quote") or x.get("text") or "", "frames": x.get("frames") or []}
                 for x in (ans.get("facts") or []) if isinstance(x, dict)]
    new_facts = []
    if v:
        new_facts = [{"text": x.get("text") or "", "frames": [x.get("frame")] if x.get("frame") else []}
                     for x in ((v.get("summary") or {}).get("machine_facts") or [])[:12]]
    gold = str(r.get("人工行为类型") or "").startswith("有·")
    pred = str(r.get("对外判定（v3三跑）") or "").startswith("有·")
    kind = "EXCLUDED" if not v else ("TP" if gold and pred else "FN" if gold else "FP" if pred else "TN")
    out.append({
        "id": r["id"], "kind": kind, "title": r.get("原文", ""), "old_summary": r.get("旧摘要", ""),
        "human_summary": r.get("human_summary") or "—（本轮未产出 human_summary；unclear/排除，不进入当前 26 条质量评测）",
        "old_facts": old_facts, "new_facts": new_facts, "verdict": r.get("对外判定（v3三跑）", ""),
        "vote": r.get("三跑票型", ""), "brands": r.get("逐跑品牌", ""), "run_types": r.get("逐跑类型", ""),
        "type_match": r.get("类型一致", ""), "attribution": r.get("漏判归因", ""),
        "human": r.get("人工行为类型", ""), "human_brand": r.get("人工品牌", ""), "brand_status": r.get("人工品牌状态", ""),
        "cite": r.get("可引用性", ""), "old_verdict": r.get("原判定", ""), "diag_verdict": r.get("新判定（诊断）", ""),
        "maas": r.get("任务链接", "")
    })
data = json.dumps(out, ensure_ascii=False).replace("</", "<\\/")

TPL = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>carvlm 37 条证据对照 · 2026-12-22</title><style>
*{box-sizing:border-box}body{margin:0;background:#f5f6f8;color:#1d2129;font:14px/1.7 -apple-system,"PingFang SC","Microsoft YaHei",sans-serif}.wrap{max-width:1280px;margin:0 auto;padding:24px 18px 60px}h1{font-size:24px;margin:0 0 4px}.lead{color:#4e5969;margin:6px 0 15px}.banner{background:#fff7e8;border:1px solid #ffd591;border-radius:8px;padding:10px 12px;color:#8a4b00;margin:10px 0}.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:9px;margin:12px 0 18px}.stat{background:#fff;border:1px solid #e5e6eb;border-radius:8px;padding:9px 11px}.stat .k{color:#86909c;font-size:12px}.stat .v{font-size:21px;font-weight:700}.stat .v small{font-size:11px;font-weight:400;color:#86909c}.filters{display:flex;gap:10px;flex-wrap:wrap;background:#fff;border:1px solid #e5e6eb;border-radius:8px;padding:10px;margin:8px 0 14px}.filters select,.filters input{padding:6px 8px;border:1px solid #c9cdd4;border-radius:5px;font-size:13px}.filters input{min-width:260px}.case{background:#fff;border:1px solid #e5e6eb;border-radius:9px;padding:12px 14px;margin-bottom:12px}.chead{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.chead b{font-size:17px}.sub{color:#4e5969;font-size:12.5px;margin:2px 0 9px}.pill{border:1px solid #dfe5ee;background:#f7f9fc;border-radius:999px;padding:1px 8px;font-size:11.5px;color:#4e5969}.badpill{border-color:#ffccc7;background:#fff1f0;color:#cb2634}.badge{border-radius:4px;padding:1px 7px;font-size:11px}.badge.tp{background:#f6ffed;color:#237804;border:1px solid #b7eb8f}.badge.fn{background:#fff7e8;color:#d25f00;border:1px solid #ffd591}.badge.tn{background:#f2f3f5;color:#4e5969;border:1px solid #c9cdd4}.badge.fp{background:#fff1f0;color:#cb2634;border:1px solid #ffccc7}.badge.excluded{background:#f7f0ff;color:#7b3ac2;border:1px solid #d8c2f5}.grid{display:grid;grid-template-columns:1fr 1fr;gap:10px}.panel{border:1px solid #eef1f6;border-radius:7px;padding:8px 10px;background:#fcfcfd;min-height:95px}.panel.old{background:#fafbfc}.panel.new{background:#f6fbff}.panel h4{font-size:12px;color:#86909c;margin:0 0 4px;font-weight:500}.panel p{margin:0 0 6px;font-size:12.5px;color:#4e5969}.panel details{font-size:12px}.facts{margin:4px 0 0;padding-left:18px}.fr{color:#86909c;font-size:11px}.meta{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;border-top:1px dashed #dfe5ee;margin-top:8px;padding-top:6px;color:#4e5969;font-size:12px}.diag{color:#86909c}.muted{color:#86909c}@media(max-width:780px){.grid{grid-template-columns:1fr}}
</style></head><body><div class="wrap"><h1>carvlm 37 条人工核对 · 证据对照</h1><p class="lead">目标：读摘要 ≈ 直接看视频。旧 AI 摘要 / 新 human_summary（模型输出） / 旧 facts / 新 facts / 对外判定并排；human_summary 不是人工金标。</p>
<div class="banner"><b>范围：</b>汽车违停切片；26 条有 human_summary，11 条 unclear/排除未运行 v3，未伪造摘要。<b>线上状态：</b>分析链路自 12-08 后未改，本页是离线评测。</div><div class="stats" id="stats"></div>
<div class="filters"><select id="kind"><option value="all">全部结论</option><option>TP</option><option>FN</option><option>FP</option><option>TN</option><option>EXCLUDED</option></select><select id="cite"><option value="all">全部可引用性</option><option>对</option><option>部分</option><option>错</option><option>—</option></select><input id="q" placeholder="搜用例 / 标题 / 摘要 / 判定"><span id="count" class="muted"></span></div><div id="cards"></div></div>
<script>const DATA=__DATA__;const esc=s=>String(s??"").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
const factList=fs=>fs.length?"<ul class=facts>"+fs.map(f=>"<li>"+esc(f.text)+(f.frames&&f.frames.length?" <span class=fr>帧 "+esc(f.frames.join(","))+"</span>":"")+"</li>").join("")+"</ul>":"<div class=muted>（无）</div>";
const counts={TP:0,FN:0,FP:0,TN:0,EXCLUDED:0};DATA.forEach(x=>counts[x.kind]++);const c=counts;
document.querySelector("#stats").innerHTML=`<div class=stat><div class=k>37 条样本</div><div class=v>37</div></div><div class=stat><div class=k>human_summary</div><div class=v>26<small> / 11 无摘要</small></div></div><div class=stat><div class=k>TP / FP / FN / TN</div><div class=v>${c.TP} / ${c.FP} / ${c.FN} / ${c.TN}<small> / 26 可算</small></div></div><div class=stat><div class=k>敏感性 R</div><div class=v>18.2%<small> 剔 8 条人工不可辨识</small></div></div><div class=stat><div class=k>类型一致率</div><div class=v>1/2<small> 50.0%（仅诊断）</small></div></div><div class=stat><div class=k>可引用性</div><div class=v>8/36<small> 22.2%；b3-043 全—已剔出</small></div></div>`;
const cards=DATA.map(r=>`<section class=case data-kind="${r.kind}" data-cite="${esc(r.cite)}" data-text="${esc((r.id+" "+r.title+" "+r.human_summary+" "+r.verdict).toLowerCase())}"><div class=chead><b>${esc(r.id)}</b><span class="badge ${r.kind.toLowerCase()}">${r.kind}</span><span class=pill>对外判定 ${esc(r.verdict)}</span><span class=pill>票型 ${esc(r.vote)}</span><span class="pill ${r.type_match==="不一致"?"badpill":""}">类型 ${esc(r.type_match)}</span><a href="${esc(r.maas)}" target=_blank>MaaS</a></div><div class=sub>${esc(r.title)}</div><div class=grid><div class="panel old"><h4>旧 AI 摘要</h4><p>${esc(r.old_summary)}</p><details><summary>旧 facts (${r.old_facts.length})</summary>${factList(r.old_facts)}</details></div><div class="panel new"><h4>human_summary（人读摘要，模型输出）</h4><p>${esc(r.human_summary)}</p><details><summary>新 machine_facts (${r.new_facts.length})</summary>${factList(r.new_facts)}</details></div></div><div class=meta><span>人工：${esc(r.human)}｜品牌 ${esc(r.human_brand)}（${esc(r.brand_status)}）｜可引用性 ${esc(r.cite)}｜归因 ${esc(r.attribution)}</span><span class=diag>诊断（不对外）：原判定 ${esc(r.old_verdict)} → 单次重放 ${esc(r.diag_verdict)}</span></div></section>`).join("");
document.querySelector("#cards").innerHTML=cards;const els=[...document.querySelectorAll(".case")];function filt(){const k=document.querySelector("#kind").value,c=document.querySelector("#cite").value,q=document.querySelector("#q").value.trim().toLowerCase();let n=0;for(const el of els){const ok=(k==="all"||el.dataset.kind===k)&&(c==="all"||el.dataset.cite===c)&&(!q||el.dataset.text.includes(q));el.style.display=ok?"":"none";if(ok)n++;}document.querySelector("#count").textContent="显示 "+n+" / "+els.length;}for(const x of ["#kind","#cite","#q"])document.querySelector(x).addEventListener("input",filt);filt();
</script></body></html>"""

html = TPL.replace("__DATA__", data)
path = os.path.join(ROOT, "evidence-37-v2.html")
open(path, "w", encoding="utf-8").write(html)
print("written", path, len(html), "chars", len(out), "cases")
