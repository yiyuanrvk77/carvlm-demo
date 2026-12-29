# -*- coding: utf-8 -*-
"""Generate 5 video-comprehension questions per smoke case from platform evidence only.

Questions are DRAFTS, not human gold. They must be checked against the video.
"""
from __future__ import annotations
import argparse, json, os, re, sys
from concurrent.futures import ThreadPoolExecutor, as_completed

HERE=os.path.dirname(os.path.abspath(__file__))
EVAL=os.path.dirname(HERE)
ROOT=os.path.dirname(EVAL)
sys.path.insert(0,EVAL)
from model import call as model_call  # noqa: E402

RESULTS=os.path.join(EVAL,"results_sum45_v11_eng15","results.jsonl")
IDS=os.path.join(EVAL,"v11_smoke15.json")
OUT=os.path.join(HERE,"questions_draft.json")

def read_rows():
    ids=json.load(open(IDS,encoding="utf-8"))["ids"]
    rows={x["id"]:x for x in [json.loads(l) for l in open(RESULTS,encoding="utf-8") if l.strip()]}
    return [rows[i] for i in ids if i in rows]

def evidence_text(row):
    pack=row.get("event_pack") or {}
    lines=[f"标题：{row.get('title','')}"]
    for x in (pack.get("timeline") or [])[:50]:
        src=x.get("source") or ""; fr=x.get("frame"); t=x.get("time_s"); txt=str(x.get("text") or "").strip()
        if not txt: continue
        loc=[]
        if fr is not None: loc.append(f"frame={fr}")
        if t is not None: loc.append(f"time={t}s")
        lines.append(f"[{src} {' '.join(loc)}] {txt}")
    return "\n".join(lines)[:16000]

def parse_json(text):
    text=str(text or "").strip()
    text=re.sub(r"^```(?:json)?\s*","",text); text=re.sub(r"\s*```$","",text)
    try: return json.loads(text)
    except Exception:
        a=text.find("["); b=text.rfind("]")
        if a>=0 and b>a: return json.loads(text[a:b+1])
        raise

def gen_one(row,api_key,base_url):
    prompt = """你是独立的视频事实标注助手。下面只有平台对完整视频的逐帧/场景/事件记录，没有任何现成摘要。请据此生成恰好5个用于检验“只读摘要≈看完视频”的高信息问题。

要求：
1. 5题分别覆盖：主事件/过程、关键对象及变化、品牌/型号的可见证据、地点或场景、时间顺序或结果。
2. 答案必须能从给定记录中核到；不把疑似品牌写成已确认。
3. 每题给 evidence_frame（没有则 null）和 evidence_time_s（没有则 null）。
4. 只输出 JSON 数组，元素字段：category, question, draft_answer, evidence_frame, evidence_time_s。
5. 不要引用 v11/MaaS 摘要，不要下违规结论。

平台记录：
""" + evidence_text(row)
    r=model_call([{"role":"user","content":prompt}],model="doubao-seed-2-1-lite",api_key=api_key,base_url=base_url,timeout=120,thinking_disabled=True,max_tokens=1600)
    arr=parse_json(r.get("text") or "")
    if not isinstance(arr,list): raise ValueError("not a list")
    qs=[]
    for x in arr:
        if not isinstance(x,dict): continue
        q=str(x.get("question") or "").strip(); a=str(x.get("draft_answer") or "").strip()
        if not q or not a: continue
        qs.append({"category":str(x.get("category") or "other"),"question":q,"draft_answer":a,
                   "evidence_frame":x.get("evidence_frame"),"evidence_time_s":x.get("evidence_time_s"),
                   "review_status":"draft_needs_video_confirmation"})
    if len(qs)!=5: raise ValueError("expected 5 questions, got %d"%len(qs))
    return {"id":row["id"],"title":row.get("title",""),"task":(row.get("platform_evidence") or {}).get("task_id",""),
            "questions":qs,"generated_with":"platform_event_pack_only","status":"ok"}

def main():
    ap=argparse.ArgumentParser();ap.add_argument("--api-key",default=os.environ.get("ARK_API_KEY",""));ap.add_argument("--base-url",default="https://maas.zhiruicx.com/token/v1");ap.add_argument("--workers",type=int,default=3);args=ap.parse_args()
    if not args.api_key: raise SystemExit("缺少 ARK_API_KEY")
    old={}
    if os.path.exists(OUT):
        old={x["id"]:x for x in json.load(open(OUT,encoding="utf-8"))}
    rows=read_rows(); todo=[r for r in rows if r["id"] not in old or old[r["id"]].get("status")!="ok"]
    results=dict(old)
    with ThreadPoolExecutor(max_workers=max(1,args.workers)) as ex:
        futs={ex.submit(gen_one,r,args.api_key,args.base_url):r for r in todo}
        for f in as_completed(futs):
            r=futs[f]
            try: got=f.result()
            except Exception as e: got={"id":r["id"],"title":r.get("title",""),"status":"error","error":str(e)[:400],"questions":[]}
            results[got["id"]]=got; print(got["id"],got["status"],len(got.get("questions") or []),flush=True)
    ordered=[results[r["id"]] for r in rows if r["id"] in results]
    json.dump(ordered,open(OUT,"w",encoding="utf-8"),ensure_ascii=False,indent=2)
    print("done",len(ordered),"->",OUT)

if __name__=="__main__": main()

