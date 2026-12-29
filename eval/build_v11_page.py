# -*- coding: utf-8 -*-
"""生成 v11 高密度摘要 A/B smoke 页面。"""
from __future__ import annotations

import html
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
REPORT = os.path.join(ROOT, "v11-ab15.json")
RESULTS = os.path.join(HERE, "results_sum45_v11_frame_refs", "results.jsonl")
OUT = os.path.join(ROOT, "v11-ab15.html")
ACCEPT = os.path.join(ROOT, "v11-imagerec-acceptance.json")
JUDGE_ACCEPT = os.path.join(ROOT, "v11-judgements-acceptance.json")
VOICE_ACCEPT = os.path.join(ROOT, "v11-voiceprint-acceptance.json")

import v11_page_metrics as PM  # noqa: E402


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", default=REPORT)
    ap.add_argument("--results", default=RESULTS)
    ap.add_argument("--out", default=OUT)
    args = ap.parse_args(argv)
    report = json.load(open(args.report, encoding="utf-8"))
    accept = json.load(open(ACCEPT, encoding="utf-8")) if os.path.exists(ACCEPT) else {}
    judge = json.load(open(JUDGE_ACCEPT, encoding="utf-8")) if os.path.exists(JUDGE_ACCEPT) else {}
    voice = json.load(open(VOICE_ACCEPT, encoding="utf-8")) if os.path.exists(VOICE_ACCEPT) else {}
    if accept:
        ir = accept.get("image_recognition") or {}
        mt = (ir.get("matches") or [{}])[0]
        accept_html = ("<div class=\"accept\"><b>image_recognition 接口验收（独立验收任务，不是本批 15 条）</b>"
                       "<span>task=%s</span><span>returned frames=%s</span><span>命中 %s 帧</span>"
                       "<span>entry match=%s</span><span>参考图=%s</span><span>score=%s / %s</span>"
                       "<span>该样例语义：%s（仅该任务，勿套用到本批）</span></div>") % (
            html.escape(str(accept.get("task_id") or "")), html.escape(str(accept.get("returned_frame_indices") or [])),
            ir.get("frame_hit_count"), ir.get("match_count"), html.escape(str(mt.get("entry_name") or "")),
            mt.get("score"), html.escape(str(mt.get("verdict") or "")), html.escape(str(accept.get("frame_index_semantics") or "")))
    else:
        accept_html = ""
    if judge:
        jr = judge.get("sample_result") or {}
        accept_html += ("<div class=\"accept\"><b>judgements/batch 实测：通过</b>"
                        "<span>batch=%s</span><span>%s/%s completed</span><span>费用 %s 分</span>"
                        "<span>重放命中=%s</span><span>结果=%s</span></div>") % (
            html.escape(str(judge.get("batch_id") or "")), (judge.get("stats") or {}).get("completed"),
            (judge.get("stats") or {}).get("total"), (judge.get("billing") or {}).get("cost_cents"),
            judge.get("reused"), html.escape(str(jr.get("td_prob") or "")))
    if voice:
        rv = voice.get("result_voiceprint") or {}
        matches = voice.get("matches") or []
        m0 = matches[0] if matches else {}
        if rv or m0:
            pending = (rv.get("needs_review") if rv else m0.get("needs_review")) or voice.get("review_state") == "pending"
            accept_html += ("<div class=\"accept\"><b>voiceprint 实测：%s</b>"
                            "<span>entry=%s</span><span>kind=%s</span><span>score=%s</span>"
                            "<span>verdict=%s</span><span>review_state=%s</span><span>needs_review=%s</span>"
                            "<span>字段来自 result_voiceprint/matches，不是 items/total</span><span>二值确认，不是 ASR</span></div>") % (
                "待人工复核" if pending else "已确认", html.escape(str(rv.get("entry_name") or m0.get("entry_name") or "")),
                html.escape(str(rv.get("kind") or m0.get("kind") or "")), rv.get("score", m0.get("score")),
                html.escape(str(m0.get("verdict") or "")), html.escape(str(m0.get("review_state") or voice.get("review_state") or "")),
                html.escape(str(rv.get("needs_review"))))
        else:
            accept_html += "<div class=\"accept warn\"><b>voiceprint：未测/字段未映射</b><span>acceptance JSON 里没有 result_voiceprint 或 matches</span></div>"
    rows = {r["id"]: r for r in [json.loads(x) for x in open(args.results, encoding="utf-8") if x.strip()]}
    accept_html += "<div class=\"accept\"><b>帧号口径</b><span>%s</span></div>" % html.escape(PM.frame_contract_note(report, rows))
    cards = []
    for x in report["cases"]:
        rid = x["id"]
        ev = (rows.get(rid) or {}).get("event_pack") or {}
        eng = ev.get("engineering") or {}
        det = eng.get("detection") or {}
        qual = eng.get("quality_gate") or {}
        sel = eng.get("frame_selection") or {}
        cov = sel.get("shot_coverage") or {}
        integ = eng.get("frame_integrity") or {}
        crop = eng.get("subject_crop") or {}
        rule = eng.get("rule_layer") or {}
        dpol = eng.get("decision_policy") or {}
        geom = eng.get("geometry_contract") or {}
        catalog = ev.get("catalog") or {}
        vp = ev.get("voiceprint") or {}
        vp_html = "".join("<li>kind=%s · entry=%s · score=%s · verdict=%s · review_state=%s · needs_review=%s · below_threshold=%s</li>" % (html.escape(str(x.get("kind") or "")), html.escape(str(x.get("entry_name") or "")), html.escape(str(x.get("score") or "")), html.escape(str(x.get("verdict") or "")), html.escape(str(x.get("review_state") or "")), html.escape(str(x.get("needs_review"))), html.escape(str(x.get("below_threshold")))) for x in (vp.get("items") or [])[:8])
        kg = "".join("<li>query=%s · subject=%s · type=%s · confidence=%s</li>" % (html.escape(str(x.get("query") or "")), html.escape(str(x.get("subject_name") or x.get("name") or "")), html.escape(str(x.get("alias_type") or x.get("node_type") or "")), html.escape(str(x.get("confidence") or ""))) for x in ((catalog.get("alias_matches") or []) + (catalog.get("entity_matches") or []))[:10])
        engfacts = "".join("<li>%s</li>" % html.escape(str(f)) for f in (ev.get("engineering_facts") or [])[:8])
        eng_lines = [
            "检测三级兜底：%s；抽检 %s/%s 帧有车；最大车宽 %spx" % (det.get("modes"), det.get("detected_frames"), det.get("frame_n"), det.get("max_car_px")),
            "输入质量门：%s%s" % ("通过" if qual.get("ok") else "降级", "；理由=" + str(qual.get("reason")) if qual.get("reason") else ""),
            "镜头覆盖率：%s/%s（%s%%）；策略=%s" % (cov.get("covered_n"), cov.get("scene_n"), cov.get("coverage_pct"), (sel.get("policy") or {}).get("mode")),
            "帧完整性：%s；唯一帧 %s/%s；高风险近似对 %s" % (integ.get("transport"), integ.get("unique_frame_hashes"), integ.get("frame_count"), integ.get("risky_pair_count")),
            "主体裁剪：%s；规则层：平台违规线索 %s 条，自动处置=%s" % ("已生成" if crop.get("used") else "未生成", rule.get("platform_violation_n"), rule.get("auto_disposition_allowed")),
            "几何契约：文本信号=%s；结构化轮位-线关系=%s；几何定性=%s" % ("/".join(geom.get("geometry_terms") or []) or "无", geom.get("structured_wheel_line_n"), geom.get("decision_allowed")),
            "处置分层：多数票只用于自动处置，任跑只进复核队列，两遍式默认关闭",
        ]
        eng_detail = "".join("<li>%s</li>" % html.escape(str(x)) for x in eng_lines)
        v11 = html.escape(x.get("v11") or "").replace("\n", "<br>")
        maas = html.escape(x.get("maas") or "（平台无 ai_summary）").replace("\n", "<br>")
        timeline = "".join(
            "<li><span class=\"src\">%s</span><span class=\"tm\">%s</span>%s</li>" % (
                html.escape(str(f.get("source") or "")),
                html.escape(("%ss" % f.get("time_s")) if f.get("time_s") is not None else "时间未知"),
                html.escape(str(f.get("text") or "")[:500]))
            for f in (ev.get("timeline") or [])[:16])
        tracks = "".join(
            "<li><b>%s</b> %s；平均置信度 %.2f；平均面积 %.2f%%；镜头运动混杂=是</li>" % (
                html.escape(str(t.get("track_id") or "")), html.escape(str(t.get("fact") or "")),
                float(t.get("mean_confidence") or 0), 100 * float(t.get("mean_area_ratio") or 0))
            for t in (ev.get("tracks") or [])[:8])
        gaps = "".join("<li>%s</li>" % html.escape(str(g)) for g in (ev.get("evidence_gaps") or [])[:8])
        machine_facts = ((rows.get(rid) or {}).get("summary") or {}).get("machine_facts") or []
        trace = PM.brand_trace(ev, machine_facts)
        brands = "".join(
            "<li><b>%s</b> · 平台状态=%s · 平台依据=%s%s</li>" % (
                html.escape(t["name"]), html.escape(str(t["status"])), html.escape(str(t["platform_evidence"])),
                ("<br><span class=\"src\">摘要依据</span>" + html.escape("；".join(t["basis"]))) if t["basis"] else " · <b>摘要未给帧级依据</b>")
            for t in trace)
        asr = PM.asr_facts(ev)
        asr_ok = PM.asr_used(x.get("v11"), asr)
        asr_title = ("ASR 口播事实（%d 条，摘要%s）" % (len(asr), "已引用" if asr_ok else "未引用")) if asr else "ASR 口播事实（本批无 ASR）"
        asr_html = "".join("<li><span class=\"src\">asr</span><span class=\"tm\">%ss</span>%s</li>" % (
            html.escape(str(a.get("time_s"))), html.escape(str(a.get("text") or "")[:200])) for a in asr)
        dup_cited = PM.duplicated_time_citations(x.get("v11"), ev)
        end_ok = PM.end_complete(x.get("v11"))
        red = PM.redundancy_pct(x.get("v11"))
        delta = round(100.0 * (x["v11_chars"] - x["maas_chars"]) / max(1, x["maas_chars"]), 1) if x.get("maas_chars") else None
        gate_err = "；".join((x["v11_validation"].get("errors") or [])[:3])
        warn_badges = ""
        if not end_ok:
            warn_badges += "<span class=\"badge warn\">末句未闭合</span>"
        if asr and not asr_ok:
            warn_badges += "<span class=\"badge warn\">ASR %d 条未引用</span>" % len(asr)
        elif asr:
            warn_badges += "<span class=\"badge ok\">ASR 已引用</span>"
        if dup_cited:
            warn_badges += "<span class=\"badge warn\">同时间两帧</span>"
        warn_badges += "<span class=\"badge\">重复率 %.1f%%</span>" % red
        if delta is not None:
            warn_badges += "<span class=\"badge\">长度 %+.1f%%</span>" % delta
        gate = x["v11_validation"]["ok"]
        metric = x["v11_validation"]["metrics"]
        longer = x["maas_chars"] and x["v11_chars"] >= x["maas_chars"]
        suspect = (not end_ok) or (asr and not asr_ok)
        cls = "card" + (" problem" if not gate else "") + (" warn" if suspect else "") + (" longer" if longer else "") + (" track" if x["v11_tracks"] else "")
        search = html.escape((rid + " " + (x.get("title") or "") + " " + x.get("v11") or "").lower(), quote=True)
        cards.append(f"""<article class="{cls}" data-id="{rid}" data-search="{search}">
  <div class="chead"><div><span class="cid">{rid}</span><h2>{html.escape(x.get("title") or "（无标题）")}</h2></div>
    <div class="badges"><span class="badge ok">{"质检通过" if gate else "未过"}</span><span class="badge">v11 {x["v11_chars"]} 字</span><span class="badge">MaaS {x["maas_chars"]} 字</span><span class="badge">覆盖 {x["v11_required_coverage"]}%</span><span class="badge">帧引用 {len(x.get("v11_frame_refs") or [])}</span><span class="badge">轨迹 {x["v11_tracks"]}</span><span class="badge">兜底 {det.get("fallback_frames",0)} 帧</span><span class="badge">场景 {cov.get("covered_n",0)}/{cov.get("scene_n",0)}</span><span class="badge">质量门 {"通过" if qual.get("ok") else "降级"}</span><span class="badge">KG {len(catalog.get("alias_matches") or []) + len(catalog.get("entity_matches") or [])}</span><span class="badge">声纹命中 {vp.get("match_count",0)} / pending {vp.get("pending_review_count",0)}</span>{warn_badges}</div></div>
  <div class="meta">帧引用 {len(x.get("v11_frame_refs") or [])} 处 · 必含事实 {metric.get("covered_n",0)}/{metric.get("required_n",0)} · 时间阶段 {metric.get("stage_markers",0)} · 时间线事实 {x["v11_timeline_facts"]} · 越权否定结论 {len(x.get("v11_banned") or [])} · 质检 {html.escape(gate_err or "通过")} · 选中来源 {html.escape(x.get("selected_source") or "")}</div>
  <div class="compare"><section class="v11"><h3>v11 高密度时序摘要</h3><p>{v11}</p></section><section class="maas"><h3>MaaS ai_summary</h3><p>{maas}</p></section></div>
  <details open><summary>v11 时序事实（带来源/时间）</summary><ul class="timeline">{timeline}</ul></details>
  <details><summary>工程调优证据链（检测 / 质量门 / 选帧 / 完整性 / 裁剪 / 处置分层）</summary><ul>{eng_detail}{engfacts}</ul></details>
  <div class="grid2"><details><summary>YOLO 跨帧轨迹</summary><ul>{tracks or "<li>本批未形成稳定轨迹</li>"}</ul></details>
  <details><summary>品牌候选与证据状态（平台状态 + 摘要帧级依据）</summary><ul>{brands or "<li>无品牌候选</li>"}</ul></details></div>
  <details><summary>平台知识图谱实体消歧（maas-catalog，内部线索）</summary><ul>{kg or "<li>本批无命中</li>"}</ul></details>
  <details><summary>声纹 / BGM 辅助（只作二值确认，不是 ASR）</summary><ul>{vp_html or "<li>本批无命中</li>"}</ul></details>
  <details><summary>{asr_title}</summary><ul>{asr_html or "<li>本批无 ASR</li>"}</ul></details>
  <details><summary>证据缺口</summary><ul>{gaps or "<li>无</li>"}</ul></details>
  <div class="review"><label>人工 A/B 判断<select data-f="choice"><option value="待定">待定</option><option value="v11更好">v11 更好</option><option value="持平">持平</option><option value="MaaS更好">MaaS 更好</option></select></label><label>备注<textarea data-f="note" rows="2" placeholder="哪一句更好/更差，缺了什么"></textarea></label></div>
</article>""")
    js = """
const KEY="carvlm_v11_ab15_review_v1";
let saved={};try{saved=JSON.parse(localStorage.getItem(KEY)||"{}")}catch(e){}
function apply(){document.querySelectorAll(".card").forEach(c=>{const r=saved[c.dataset.id]||{};c.querySelectorAll("[data-f]").forEach(el=>{if(r[el.dataset.f]!==undefined)el.value=r[el.dataset.f]})});update();}
function update(){const all=[...document.querySelectorAll(".card")];const vis=all.filter(c=>!c.classList.contains("hidden"));document.getElementById("cnt").textContent=`显示 ${vis.length}/${all.length} · 已评 ${all.filter(c=>{const v=c.querySelector("[data-f=choice]").value;return v&&v!=="待定"}).length}`;}
document.addEventListener("input",e=>{const c=e.target.closest(".card");if(!c)return;const id=c.dataset.id;saved[id]=saved[id]||{};saved[id][e.target.dataset.f]=e.target.value;localStorage.setItem(KEY,JSON.stringify(saved));update();});
function setFilter(f){document.querySelectorAll(".fbtn").forEach(b=>b.classList.toggle("active",b.dataset.filter===f));document.querySelectorAll(".card").forEach(c=>{const ok=f==="all"||c.classList.contains(f);c.classList.toggle("hidden",!ok)});update();}
function download(){const data={generated_at:new Date().toISOString(),source:"v11-ab15",items:Object.entries(saved).map(([id,v])=>({id,...v}))};const b=new Blob([JSON.stringify(data,null,2)],{type:"application/json"});const a=document.createElement("a");a.href=URL.createObjectURL(b);a.download="v11-ab15-review.json";a.click();}
window.addEventListener("DOMContentLoaded",()=>{apply();document.querySelectorAll(".fbtn").forEach(b=>b.addEventListener("click",()=>setFilter(b.dataset.filter)));document.getElementById("download").addEventListener("click",download);document.getElementById("search").addEventListener("input",e=>{const q=e.target.value.trim().toLowerCase();document.querySelectorAll(".card").forEach(c=>c.classList.toggle("hidden",q&&!c.dataset.search.includes(q)));update();});});
"""
    eng_cases = len(report["cases"])
    det_fallback_cases = sum(1 for x in report["cases"] if ((((rows.get(x["id"]) or {}).get("event_pack") or {}).get("engineering") or {}).get("detection") or {}).get("fallback_frames"))
    shot100 = sum(1 for x in report["cases"] if (((((rows.get(x["id"]) or {}).get("event_pack") or {}).get("engineering") or {}).get("frame_selection") or {}).get("shot_coverage") or {}).get("coverage_pct") == 100.0)
    quality_pass = sum(1 for x in report["cases"] if ((((rows.get(x["id"]) or {}).get("event_pack") or {}).get("engineering") or {}).get("quality_gate") or {}).get("ok"))
    crop_cases = sum(1 for x in report["cases"] if ((((rows.get(x["id"]) or {}).get("event_pack") or {}).get("engineering") or {}).get("subject_crop") or {}).get("used"))
    risky_cases = sum(1 for x in report["cases"] if ((((rows.get(x["id"]) or {}).get("event_pack") or {}).get("engineering") or {}).get("frame_integrity") or {}).get("risky_pair_count"))
    page = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>carvlm v11 高密度时序摘要 + 工程证据 · 15 条 A/B smoke</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#0d1117;color:#c9d1d9;font:15px/1.68 -apple-system,BlinkMacSystemFont,"Segoe UI","Microsoft YaHei",sans-serif}
.wrap{max-width:1540px;margin:0 auto;padding:28px 22px 60px}h1{color:#f0f6fc;font-size:28px;margin:0 0 8px}.sub{color:#8b949e;margin:0 0 18px}
.hero{background:linear-gradient(135deg,#161b22,#1c2533);border:1px solid #30363d;border-radius:14px;padding:18px 20px;margin-bottom:16px}
.flow{display:flex;gap:8px;flex-wrap:wrap;margin:12px 0}.flow span{background:#1f6feb22;border:1px solid #388bfd66;color:#79c0ff;border-radius:999px;padding:5px 11px;font-size:13px}
.kpis{display:grid;grid-template-columns:repeat(6,1fr);gap:10px}.kpi{background:#0d1117;border:1px solid #30363d;border-radius:10px;padding:12px}.kpi b{display:block;font-size:24px;color:#58a6ff}.kpi span{color:#8b949e;font-size:12px}
.toolbar{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin:18px 0}.fbtn{background:#161b22;color:#c9d1d9;border:1px solid #30363d;border-radius:999px;padding:7px 13px;cursor:pointer}.fbtn.active{background:#1f6feb;border-color:#1f6feb;color:white}
#search{background:#0d1117;border:1px solid #30363d;border-radius:8px;padding:8px 12px;color:#c9d1d9;min-width:280px}.cnt{color:#8b949e;font-size:13px}
.card{background:#161b22;border:1px solid #30363d;border-radius:14px;padding:18px;margin:14px 0}.card.hidden{display:none}.card.problem{border-color:#f85149}.card.longer{box-shadow:inset 3px 0 #3fb950}
.chead{display:flex;justify-content:space-between;gap:12px;align-items:flex-start}.cid{color:#79c0ff;font:12px ui-monospace,Consolas,monospace;background:#1f6feb22;border:1px solid #388bfd55;border-radius:5px;padding:2px 7px}.card h2{font-size:18px;color:#f0f6fc;margin:8px 0 0;font-weight:600}
.badges{display:flex;gap:6px;flex-wrap:wrap;justify-content:flex-end}.badge{border:1px solid #30363d;border-radius:999px;padding:3px 9px;font-size:12px;color:#8b949e}.badge.ok{border-color:#238636;color:#3fb950;background:#23863622}.badge.warn{border-color:#d29922;color:#e3b341;background:#d2992222}.card.warn{border-color:#d29922}
.meta{color:#8b949e;font-size:12px;border-bottom:1px solid #21262d;padding:9px 0 12px;margin-bottom:12px}
.compare{display:grid;grid-template-columns:1.05fr .95fr;gap:14px}.compare section{border:1px solid #30363d;border-radius:10px;padding:13px 15px;background:#0d1117}.compare h3{margin:0 0 8px;font-size:14px}.compare p{margin:0;color:#c9d1d9;font-size:14.5px;line-height:1.8}.v11{border-color:#23863666}.v11 h3{color:#3fb950}.maas h3{color:#8b949e}
details{margin-top:12px;border:1px solid #21262d;border-radius:9px;padding:9px 12px;background:#0d1117}summary{cursor:pointer;color:#79c0ff;font-weight:600;font-size:13px}ul{margin:9px 0 0;padding-left:20px}li{margin:5px 0;color:#aeb8c4;font-size:13px}
.timeline .src{display:inline-block;min-width:96px;color:#79c0ff;font:11px ui-monospace,Consolas,monospace}.timeline .tm{display:inline-block;min-width:58px;color:#8b949e;font:11px ui-monospace,Consolas,monospace}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:12px}.review{display:grid;grid-template-columns:220px 1fr;gap:12px;margin-top:12px}.review label{display:flex;flex-direction:column;gap:5px;color:#8b949e;font-size:12px}select,textarea{background:#0d1117;border:1px solid #30363d;border-radius:7px;color:#c9d1d9;padding:7px 9px;font:13px inherit}
.note{color:#8b949e;font-size:12px;margin-top:12px}.note b{color:#f0f6fc}
.accept{display:flex;gap:10px;flex-wrap:wrap;align-items:center;background:#0f2a1a;border:1px solid #238636;border-radius:12px;padding:11px 14px;margin:14px 0;color:#9be9a8;font-size:13px}.accept b{color:#3fb950}.accept span{background:#23863622;border:1px solid #23863666;border-radius:999px;padding:3px 8px}
@media(max-width:980px){.kpis{grid-template-columns:repeat(2,1fr)}.compare,.grid2,.review{grid-template-columns:1fr}.chead{display:block}.badges{justify-content:flex-start;margin-top:8px}}
</style></head><body><div class="wrap">
<h1>carvlm v11 · 高密度视频时序摘要 + 工程调优证据</h1>
<p class="sub">15 条 A/B smoke：MaaS 底座 + 检测三级兜底 / 质量门 / 镜头选帧 / 主体裁剪 / YOLO 轨迹 / 帧完整性 / 处置分层。不是 45 条正式验收。</p>
<div class="hero"><div class="flow"><span>任务详情 + stages/carocr</span><span>逐帧 VLM / OCR / ASR</span><span>scenes / event_timeline</span><span>检测三级兜底</span><span>质量门 / 镜头选帧</span><span>YOLO + 主体裁剪</span><span>帧完整性 / 规则契约</span><span>v11 事件包</span><span>摘要 + 质检 + 缺项修复</span></div>
<div class="kpis"><div class="kpi"><b>__N__</b><span>smoke 条数</span></div><div class="kpi"><b>__PASS__/__N__</b><span>质检通过</span></div><div class="kpi"><b>__VP50__</b><span>v11 长度 p50</span></div><div class="kpi"><b>__MP50__</b><span>MaaS 长度 p50</span></div><div class="kpi"><b>__COV__%</b><span>必含覆盖（v11 自证题面）</span></div><div class="kpi"><b>__BANNED__</b><span>越权否定结论</span></div></div><div class="kpis" style="margin-top:10px"><div class="kpi"><b>__DETFALL__</b><span>启用检测兜底样本</span></div><div class="kpi"><b>__SHOT100__</b><span>镜头覆盖 100%</span></div><div class="kpi"><b>__QUAL__</b><span>质量门通过</span></div><div class="kpi"><b>__CROP__</b><span>使用主体裁剪</span></div><div class="kpi"><b>__RISK__</b><span>近似帧复核提示</span></div><div class="kpi"><b>0</b><span>自动处置放行</span></div></div></div>
__ACCEPT__
<div class="toolbar"><button class="fbtn active" data-filter="all">全部</button><button class="fbtn" data-filter="longer">长度≥MaaS</button><button class="fbtn" data-filter="track">有YOLO轨迹</button><button class="fbtn" data-filter="problem">质检未过</button><button class="fbtn" data-filter="warn">摘要待修（断句/ASR）</button><input id="search" placeholder="搜索 id / 标题 / 摘要"><span class="cnt" id="cnt"></span><button class="fbtn" id="download">下载人工 A/B JSON</button></div>
__CARDS__
<div class="note"><b>口径：</b>必含事实覆盖来自 v11 event pack 的 required_terms，同口径对 MaaS 摘要重算，属于 v11 自证题面，只能做诊断，不能当准确率；两臂并集再人工裁的口径见报告 §3/§11。越权否定结论是确定性扫词，仍需人工复核语境。品牌候选同时列平台状态和摘要帧级依据，摘要没有帧级依据的品牌不应点名。15 条只用于 smoke。</div>
</div><script>__JS__</script></body></html>"""
    page = (page.replace("__N__", str(report["n"])).replace("__PASS__", str(report["gate_pass"]))
            .replace("__VP50__", str(report["v11_chars_p50"])).replace("__MP50__", str(report["maas_chars_p50"]))
            .replace("__COV__", str(report["v11_req_coverage_mean"])).replace("__BANNED__", str(report["v11_banned_cases"]))
            .replace("__DETFALL__", str(det_fallback_cases)).replace("__SHOT100__", str(shot100))
            .replace("__QUAL__", str(quality_pass)).replace("__CROP__", str(crop_cases)).replace("__RISK__", str(risky_cases))
            .replace("__CARDS__", "\n".join(cards)).replace("__ACCEPT__", accept_html).replace("__JS__", js))
    open(args.out, "w", encoding="utf-8").write(page)
    print(json.dumps({"out": args.out, "bytes": os.path.getsize(args.out), "cards": len(cards)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
