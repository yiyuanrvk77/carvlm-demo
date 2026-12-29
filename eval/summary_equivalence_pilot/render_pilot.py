# -*- coding: utf-8 -*-
"""Render the 15x5 summary-equivalence pilot pages."""
from __future__ import annotations
import html, json, os

HERE=os.path.dirname(os.path.abspath(__file__))
ROOT=os.path.dirname(os.path.dirname(HERE))
Q=json.load(open(os.path.join(HERE,"questions_draft.json"),encoding="utf-8"))
REP=json.load(open(os.path.join(ROOT,"v11-ab15.json"),encoding="utf-8"))
CASES={x["id"]:x for x in REP.get("cases") or []}

CSS="""body{margin:0;background:#f5f7fb;color:#1d2129;font:15px/1.65 "Microsoft YaHei",Arial,sans-serif}.wrap{max-width:1120px;margin:24px auto;padding:0 20px 50px}h1{font-size:28px;margin:0 0 6px}h2{font-size:21px;margin:0 0 8px}.sub{color:#4e5969;margin:0 0 16px}.card{background:#fff;border:1px solid #d9e0ea;border-radius:14px;padding:18px;margin:16px 0;box-shadow:0 1px 2px rgba(0,0,0,.03)}.case{background:#fff;border:1px solid #d9e0ea;border-radius:14px;padding:18px;margin:18px 0}.meta{color:#6b7280;font-size:13px}.summary{background:#f8fafc;border-left:4px solid #165dff;padding:12px 14px;margin:10px 0 16px;white-space:pre-wrap}.q{border-top:1px solid #edf0f4;padding:14px 0}.cat{display:inline-block;background:#eef5ff;color:#165dff;border-radius:999px;padding:1px 9px;font-size:12px;margin-right:8px}.qt{font-weight:600;margin:6px 0 8px}.draft{color:#6b7280;font-size:13px;background:#f8fafc;border-radius:8px;padding:8px;margin:6px 0}textarea,input{width:100%;box-sizing:border-box;border:1px solid #cfd8e3;border-radius:8px;padding:8px 10px;font:14px/1.5 "Microsoft YaHei",Arial,sans-serif;margin:4px 0}textarea{min-height:76px}.row{display:grid;grid-template-columns:1fr 1fr;gap:10px}.toolbar{position:sticky;top:0;background:#f5f7fbeF;padding:10px 0;z-index:2}.btn{border:0;border-radius:9px;padding:9px 16px;background:#165dff;color:#fff;cursor:pointer;margin-right:8px}.ghost{background:#fff;color:#165dff;border:1px solid #b9cdfb}.warn{background:#fff7e6;border:1px solid #ffd591;border-radius:10px;padding:10px 12px;margin:12px 0}.ok{color:#237804}.small{font-size:12px;color:#6b7280}""",
JS="""const KEY=document.body.dataset.key;function val(el){return el.type==="checkbox"?(el.checked?"yes":""):el.value}function save(){const out={};document.querySelectorAll("[data-id]").forEach(el=>{out[el.dataset.id]=out[el.dataset.id]||{};out[el.dataset.id][el.dataset.q]=val(el)});localStorage.setItem(KEY,JSON.stringify(out))}function load(){let x={};try{x=JSON.parse(localStorage.getItem(KEY)||"{}")}catch(e){}document.querySelectorAll("[data-id]").forEach(el=>{const v=x[el.dataset.id]&&x[el.dataset.id][el.dataset.q];if(v!=null){if(el.type==="checkbox")el.checked=(v==="yes");else el.value=v}})}function dl(){save();const out=[];document.querySelectorAll(".case").forEach(c=>{const o={id:c.dataset.case,title:c.dataset.title,answers:{}};c.querySelectorAll("[data-id]").forEach(el=>{o.answers[el.dataset.q]=val(el)});out.push(o)});const b=new Blob([JSON.stringify(out,null,2)],{type:"application/json"});const a=document.createElement("a");a.href=URL.createObjectURL(b);a.download=document.body.dataset.file;a.click()}document.addEventListener("input",save);window.addEventListener("DOMContentLoaded",load);""",
def esc(x): return html.escape(str(x or ""), quote=True)

def head(title,key,file,body_class=""):
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(title)}</title><style>{CSS}</style></head><body data-key="{esc(key)}" data-file="{esc(file)}" class="{body_class}"><div class="wrap"><h1>{esc(title)}</h1>"""

def tail():
    return f"</div><script>{JS}</script></body></html>"

def task_url(item):
    task=item.get("task") or ""
    return "https://maas.zhiruicx.com/analyse-admin/tasks/"+task if task and not str(task).startswith("http") else task

def q_block(item,q,i,include_draft=False):
    rid=f"{item['id']}-q{i}"
    s=f'<div class="q"><span class="cat">{esc(q.get("category"))}</span><div class="qt">Q{i}. {esc(q.get("question"))}</div>'
    if include_draft:
        s+=f'<div class="draft">机器草案：{esc(q.get("draft_answer"))}<br>frame={esc(q.get("evidence_frame"))} · time={esc(q.get("evidence_time_s"))}</div>'
        s+=f'<textarea data-id="{esc(item["id"])}" data-q="question{i}">{esc(q.get("question"))}</textarea><textarea data-id="{esc(item["id"])}" data-q="gold{i}">{esc(q.get("draft_answer"))}</textarea><div class="row"><input data-id="{esc(item["id"])}" data-q="frame{i}" placeholder="证据 frame_index"><input data-id="{esc(item["id"])}" data-q="time{i}" placeholder="证据时间/秒"></div><label class="small"><input type="checkbox" data-id="{esc(item["id"])}" data-q="verified{i}" value="yes" style="width:auto"> 已看视频并核对</label>'
    else:
        s+=f'<textarea data-id="{esc(item["id"])}" data-q="answer{i}" placeholder="只根据你看到的材料作答"></textarea>'
    return s+"</div>"

def gold_page():
    out=[head("15×5 视频事实账本（视频组核对）","gold-review","gold_review.json"),'<div class="warn"><b>这里必须看视频。</b>下面的问题是平台证据生成的机器草案，不是金标；请逐题核对、修改，只有勾选“已看视频并核对”的题才算有效。</div><div class="toolbar"><button class="btn" onclick="dl()">导出 gold_review.json</button><span class="small">自动保存在本浏览器 localStorage</span></div>']
    for item in Q:
        if item.get("status")!="ok": continue
        case=CASES.get(item["id"]) or {}
        out.append(f'<section class="case" data-case="{esc(item["id"])}" data-title="{esc(item.get("title"))}"><h2>{esc(item["id"])} · {esc(item.get("title"))}</h2><div class="meta">先看视频/任务页：<a href="{esc(task_url(item))}" target="_blank">打开 MaaS 任务</a></div>')
        for i,q in enumerate(item.get("questions") or [],1): out.append(q_block(item,q,i,True))
        out.append("</section>")
    out.append(tail()); return "".join(out)

def summary_page():
    out=[head("15×5 只读摘要答题","summary-only","summary_answers.json"),'<div class="warn"><b>只能看本页摘要。</b>不要打开视频、MaaS 摘要或 gold_review.json。</div><div class="toolbar"><button class="btn" onclick="dl()">导出 summary_answers.json</button></div>']
    for item in Q:
        if item.get("status")!="ok": continue
        case=CASES.get(item["id"]) or {}
        out.append(f'<section class="case" data-case="{esc(item["id"])}" data-title="{esc(item.get("title"))}"><h2>{esc(item["id"])} · {esc(item.get("title"))}</h2><div class="summary">{esc(case.get("v11"))}</div>')
        for i,q in enumerate(item.get("questions") or [],1): out.append(q_block(item,q,i,False))
        out.append("</section>")
    out.append(tail()); return "".join(out)

def video_page():
    out=[head("15×5 只看视频答题","video-only","video_answers.json"),'<div class="warn"><b>只看视频，不看摘要。</b>打开任务页观看完整视频后回答；不要打开 summary_answers.json。</div><div class="toolbar"><button class="btn" onclick="dl()">导出 video_answers.json</button></div>']
    for item in Q:
        if item.get("status")!="ok": continue
        out.append(f'<section class="case" data-case="{esc(item["id"])}" data-title="{esc(item.get("title"))}"><h2>{esc(item["id"])} · {esc(item.get("title"))}</h2><div class="meta"><a href="{esc(task_url(item))}" target="_blank">打开 MaaS 任务页看视频</a> · 问题不显示任何摘要</div>')
        for i,q in enumerate(item.get("questions") or [],1): out.append(q_block(item,q,i,False))
        out.append("</section>")
    out.append(tail()); return "".join(out)

if __name__=="__main__":
    for name,fn in [("gold-review.html",gold_page),("summary-only.html",summary_page),("video-only.html",video_page)]:
        path=os.path.join(HERE,name); open(path,"w",encoding="utf-8").write(fn()); print(path)

