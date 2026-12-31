# -*- coding: utf-8 -*-
"""本地失败集前后对比报告：MaaS 原分析 vs vision-only 本地新分析。

输入：cases.json（含标题/金标/MaaS 链接）、results.jsonl（本地新跑）、
      maas-detail-cache.json（原 AI 摘要/facts/tags/scene）、可选 baseline results.jsonl。
输出：单文件 HTML（内嵌证据帧缩略图）+ 可选 markdown 汇总。
"""
from __future__ import annotations

import argparse
import base64
import html
import io
import json
import os
import statistics

from PIL import Image


def esc(s):
    return html.escape(str(s or ""), quote=True)


def read_jsonl(path):
    return [json.loads(x) for x in open(path, encoding="utf-8") if x.strip()]


def parse_answer(text):
    raw = str(text or "").strip()
    i = raw.find("{")
    if i < 0:
        return {}
    try:
        obj, _ = json.JSONDecoder().raw_decode(raw[i:])
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def thumb(path, width=260):
    try:
        with Image.open(path) as src:
            im = src.convert("RGB")
            if im.width > width:
                im = im.resize((width, int(im.height * width / im.width)), Image.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=72)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        return ""


def pct(vals, p):
    vals = sorted(x for x in vals if x is not None)
    if not vals:
        return None
    k = max(0, min(len(vals) - 1, int(round(p / 100.0 * (len(vals) - 1)))))
    return vals[k]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", required=True)
    ap.add_argument("--results", required=True)
    ap.add_argument("--labels", default="")
    ap.add_argument("--maas-cache", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "maas-detail-cache.json"))
    ap.add_argument("--baseline-results", default="")
    ap.add_argument("--frames-root", default="")
    ap.add_argument("--out-html", required=True)
    ap.add_argument("--out-md", default="")
    args = ap.parse_args()
    case_data = json.load(open(args.cases, encoding="utf-8"))
    cases = case_data.get("cases") or []
    rows = {str(x.get("id")): x for x in read_jsonl(args.results)}
    labels = json.load(open(args.labels, encoding="utf-8")) if args.labels and os.path.exists(args.labels) else {}
    if isinstance(labels, dict) and isinstance(labels.get("labels"), dict):
        labels = labels["labels"]
    cache = json.load(open(args.maas_cache, encoding="utf-8")) if os.path.exists(args.maas_cache) else {}
    baseline = {str(x.get("id")): x for x in read_jsonl(args.baseline_results)} if args.baseline_results and os.path.exists(args.baseline_results) else {}
    records = []
    for c in cases:
        cid = str(c.get("id"))
        if cid not in rows:
            continue
        r = rows.get(cid) or {}
        ans = parse_answer(r.get("answer") or "")
        lab = labels.get(cid) or {}
        gold = str(lab.get("act") or "").strip()
        gold_type = str(lab.get("act_type") or "").strip()
        types = list(r.get("violation_types") or [])
        if gold == "有":
            if types and gold_type and gold_type not in types:
                outcome = "TYPE"
            elif types:
                outcome = "TP"
            else:
                outcome = "FN"
        elif gold == "无":
            outcome = "FP" if types else "TN"
        else:
            outcome = "未标"
        frames = []
        if args.frames_root:
            d = os.path.join(args.frames_root, cid)
            if os.path.isdir(d):
                for n in sorted(os.listdir(d))[:8]:
                    if n.lower().endswith((".jpg", ".jpeg", ".png")):
                        frames.append(os.path.join(d, n))
        records.append({
            "case": c, "row": r, "answer": ans, "gold": gold, "gold_type": gold_type,
            "types": types, "outcome": outcome, "old": cache.get(cid) or {},
            "baseline": baseline.get(cid) or {}, "frames": frames,
            "summary": r.get("summary") or {},
        })
    toks = [r["row"].get("total_tokens") for r in records]
    secs = [r["row"].get("total_s") for r in records]
    cnt = {k: sum(1 for r in records if r["outcome"] == k) for k in ("TP", "TYPE", "FP", "FN", "TN", "未标")}
    leak = sum(1 for r in records if ("prompt_audit" in r["summary"] and r["summary"].get("prompt_audit", {}).get("fail")) or r["row"].get("judge_prompt_audit", {}).get("fail"))
    P = []; P.append("<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\"><title>本地失败集前后对比</title>")
    P.append("<style>body{margin:0;background:#f4f6f9;color:#1d2129;font:13px/1.65 -apple-system,Microsoft YaHei,sans-serif}.wrap{max-width:1450px;margin:0 auto;padding:18px}h1{font-size:22px;margin:0 0 6px}.sub{color:#4e5969}.kpis{display:flex;gap:8px;flex-wrap:wrap;margin:12px 0}.kpi{background:#fff;border:1px solid #e1e6ee;border-radius:8px;padding:7px 11px}.kpi b{font-size:16px;color:#165dff}.case{background:#fff;border:1px solid #dfe5ee;border-radius:10px;margin:14px 0;padding:12px}.head{display:flex;gap:8px;align-items:center;flex-wrap:wrap}.cid{background:#1f4e79;color:#fff;border-radius:3px;padding:1px 6px}.tag{border-radius:3px;padding:0 6px;font-size:12px}.TP,.TN{background:#f6ffed;color:#237804;border:1px solid #b7eb8f}.FN,.TYPE{background:#fff7e8;color:#d25f00;border:1px solid #ffd591}.FP{background:#fff1f0;color:#cb2634;border:1px solid #ffccc7}.leak{background:#fff1f0;color:#cb2634;border:1px solid #ffccc7}.meta{color:#86909c;font-size:12px;margin:6px 0}.grid{display:grid;grid-template-columns:1fr 1fr;gap:10px}.pane{border:1px solid #e5e6eb;border-radius:6px;padding:9px;background:#fbfcfe;min-width:0}.pane.old{background:#f7f9ff}.pane.new{background:#f6fffa}.pane h3{font-size:13px;margin:0 0 6px}.q{white-space:pre-wrap;word-break:break-word;color:#344054;margin:4px 0}.facts{margin:4px 0;padding-left:17px}.facts li{margin:2px 0}.imgs{display:flex;gap:5px;overflow-x:auto;margin-top:8px}.imgs img{height:112px;border-radius:3px}.btns{margin:8px 0}.btns button{margin-right:4px;padding:3px 9px;border:1px solid #c9cdd4;background:#fff;border-radius:12px}.btns button.on{background:#165dff;color:#fff}.hide{display:none}.badge{background:#f2f3f5;color:#4e5969;border-radius:3px;padding:0 5px;font-size:11px}a{color:#165dff}</style></head><body><div class=\"wrap\">")
    P.append("<h1>本地失败集：MaaS 原分析 vs vision-only 新分析</h1>")
    P.append("<div class=\"sub\">本批为“历史表现差”样本，不是全量准确率；每案都显示原摘要、原结构化、新摘要、新结构化、MaaS 链接与证据帧。提示词已关闭标题/OCR/ASR/平台摘要，并做了实际提示词泄露审计。</div>")
    P.append("<div class=\"kpis\"><span class=\"kpi\">样本 <b>%d</b></span><span class=\"kpi\">TP <b>%d</b> / 类型错 <b>%d</b> / FP <b>%d</b> / FN <b>%d</b> / TN <b>%d</b></span><span class=\"kpi\">tokens p50/p95/max <b>%s / %s / %s</b></span><span class=\"kpi\">总耗时 p50/p95/max <b>%s / %s / %s s</b></span><span class=\"kpi\">提示词泄露阻断 <b>%d</b></span></div>" % (len(records), cnt["TP"], cnt["TYPE"], cnt["FP"], cnt["FN"], cnt["TN"], pct(toks,50), pct(toks,95), pct(toks,100), pct(secs,50), pct(secs,95), pct(secs,100), leak))
    P.append("<div class=\"btns\"><button data-f=\"all\" class=\"on\">全部</button><button data-f=\"FN\">漏判 FN</button><button data-f=\"FP\">过判 FP</button><button data-f=\"TN\">正确无违规 TN</button><button data-f=\"TP\">正确违规 TP</button><button data-f=\"TYPE\">类型错</button></div>")
    for r in records:
        c, row, ans, old = r["case"], r["row"], r["answer"], r["old"]
        cid = str(c.get("id"))
        old_sum = str(old.get("ai_summary") or "")
        new_sum = str(r["summary"].get("human_summary") or "")
        old_facts = old.get("facts") or []
        new_facts = ans.get("facts") or []
        new_geo = ans.get("geometry") or {}
        base_types = list((r["baseline"] or {}).get("violation_types") or [])
        audit_ok = not bool((r["summary"].get("prompt_audit") or {}).get("fail") or (row.get("judge_prompt_audit") or {}).get("fail"))
        cls = r["outcome"]
        P.append("<section class=\"case\" data-out=\"%s\">" % cls)
        P.append("<div class=\"head\"><span class=\"cid\">%s</span><b>%s</b><span class=\"tag %s\">%s</span><span class=\"badge\">金标：%s %s</span><span class=\"badge\">新判：%s</span><span class=\"badge\">基线判定：%s</span>%s</div>" % (esc(cid), esc(c.get("title")), cls, cls, esc(r["gold"] or "-"), esc(r["gold_type"]), esc("/".join(r["types"]) or "无"), esc("/".join(base_types) or "无"), ("<a href=\"%s\" target=\"_blank\">MaaS 任务</a>" % esc(c.get("maas_task"))) if c.get("maas_task") else ""))
        P.append("<div class=\"meta\">tokens %s ｜ total %s s ｜ model %s s ｜ summary %s s ｜ summary tokens %s ｜ 原facts %d / 新facts %d ｜ 判定变化 %s ｜ 提示词审计 %s</div>" % (esc(row.get("total_tokens")), esc(row.get("total_s")), esc(row.get("model_s")), esc((r["summary"] or {}).get("s")), esc((r["summary"] or {}).get("tokens")), len(old_facts), len(new_facts), "是" if base_types != r["types"] else "否", "通过" if audit_ok else "<span class=\"tag leak\">阻断</span>"))
        P.append("<div class=\"grid\">")
        P.append("<div class=\"pane old\"><h3>MaaS 原分析</h3><div class=\"q\">%s</div><h3>原结构化要素</h3><div class=\"q\">scene：%s<br>tags：%s</div><ul class=\"facts\">%s</ul></div>" % (esc(old_sum or "（未缓存到原摘要）"), esc(old.get("scene")), esc("、".join(old.get("tags") or [])), "".join("<li>%s</li>" % esc(x) for x in old_facts[:8]) or "<li>（无）</li>"))
        P.append("<div class=\"pane new\"><h3>本地新分析（vision-only）</h3><div class=\"q\">%s</div><h3>新结构化要素</h3><div class=\"q\">subject：%s<br>scene：%s<br>geometry：slot_lines=%s / wheels=%s / boundary=%s</div><ul class=\"facts\">%s</ul></div>" % (esc(new_sum or "（无摘要）"), esc(json.dumps(ans.get("subject") or {}, ensure_ascii=False)), esc(ans.get("scene")), esc(new_geo.get("slot_lines_visible")), esc(new_geo.get("wheels_visible")), esc(new_geo.get("boundary_relation")), "".join("<li>%s</li>" % esc(f.get("quote") if isinstance(f, dict) else f) for f in new_facts[:8]) or "<li>（无）</li>"))
        P.append("</div>")
        if r["frames"]:
            imgs = "".join("<img src=\"%s\">" % thumb(p) for p in r["frames"][:6] if thumb(p))
            P.append("<div class=\"imgs\">%s</div>" % imgs)
        P.append("</section>")
    P.append("</div><script>const cs=[...document.querySelectorAll('.case')];document.querySelectorAll('.btns button').forEach(b=>b.onclick=()=>{document.querySelectorAll('.btns button').forEach(x=>x.classList.remove('on'));b.classList.add('on');cs.forEach(c=>c.classList.toggle('hide',b.dataset.f!=='all'&&c.dataset.out!==b.dataset.f));});</script></body></html>")
    out = os.path.abspath(args.out_html)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, "w", encoding="utf-8").write("".join(P))
    if args.out_md:
        L = ["# 本地失败集前后对比", "", "> 本批是历史失败样本压力测试，不是全量准确率；提示词已关闭标题/OCR/ASR/平台摘要并通过实际提示词泄露审计。", "", "- 样本 %d；TP %d / 类型错 %d / FP %d / FN %d / TN %d" % (len(records), cnt["TP"], cnt["TYPE"], cnt["FP"], cnt["FN"], cnt["TN"]), "- tokens p50/p95/max：%s / %s / %s" % (pct(toks,50), pct(toks,95), pct(toks,100)), "- 总耗时 p50/p95/max：%s / %s / %s s" % (pct(secs,50), pct(secs,95), pct(secs,100)), "- 提示词泄露阻断：%d" % leak, "", "| 用例 | 金标 | MaaS | 原facts | 新facts | 原判定类型 | 新判定类型 | 结果 | tokens | total_s |", "|---|---|---|---:|---:|---|---|---|---:|---:|"]
        for r in records:
            link = "[MaaS](%s)" % r["case"].get("maas_task") if r["case"].get("maas_task") else "-"
            L.append("| %s | %s %s | %s | %d | %d | %s | %s | %s | %s | %s |" % (r["case"].get("id"), r["gold"], r["gold_type"], link, len((r["old"] or {}).get("facts") or []), len(r["answer"].get("facts") or []), "/".join((r["baseline"] or {}).get("violation_types") or []) or "无", "/".join(r["types"]) or "无", r["outcome"], r["row"].get("total_tokens"), r["row"].get("total_s")))
        open(os.path.abspath(args.out_md), "w", encoding="utf-8").write("\n".join(L) + "\n")
    print(out, "cases", len(records), "TP/TYPE/FP/FN/TN", cnt["TP"], cnt["TYPE"], cnt["FP"], cnt["FN"], cnt["TN"], "leak", leak)


if __name__ == "__main__":
    main()
