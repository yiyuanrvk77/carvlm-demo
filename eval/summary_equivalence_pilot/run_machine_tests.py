# -*- coding: utf-8 -*-
"""Run machine-only versions of the six MaaS-vs-v11 tests.

This is a screening proxy, not human gold.
"""
from __future__ import annotations
import argparse,json,os,re,sys,threading,statistics
from concurrent.futures import ThreadPoolExecutor,as_completed
HERE=os.path.dirname(os.path.abspath(__file__));EVAL=os.path.dirname(HERE);ROOT=os.path.dirname(EVAL)
sys.path.insert(0,EVAL)
from model import call as model_call
REP=json.load(open(os.path.join(ROOT,"v11-ab15.json"),encoding="utf-8"))
ROWS={x["id"]:x for x in [json.loads(l) for l in open(os.path.join(EVAL,"results_sum45_v11_frame_refs","results.jsonl"),encoding="utf-8") if l.strip()]}
Q={x["id"]:x for x in json.load(open(os.path.join(HERE,"questions_draft.json"),encoding="utf-8"))}
CM={x["id"]:x for x in json.load(open(os.path.join(HERE,"content_metadata.json"),encoding="utf-8"))}
LAB={x["id"]:x for x in json.load(open(os.path.join(ROOT,"_merged37_v2.json"),encoding="utf-8"))}
DEF={x["id"]:x for x in json.load(open(os.path.join(ROOT,"label-45-page-defaults-20261227.json"),encoding="utf-8"))}
LOCK=threading.Lock()

def parse_json(text):
    t=str(text or "").strip();t=re.sub(r"^```(?:json)?\s*","",t);t=re.sub(r"\s*```$","",t)
    try:return json.loads(t)
    except Exception:
        a=t.find("{");b=t.rfind("}")
        if a>=0 and b>a:return json.loads(t[a:b+1])
        a=t.find("[");b=t.rfind("]")
        if a>=0 and b>a:return json.loads(t[a:b+1])
        raise

def ev_text(cid):
    row=ROWS.get(cid) or {};pack=row.get("event_pack") or {};lines=[]
    for x in (pack.get("timeline") or [])[:90]:
        txt=str(x.get("text") or "").strip()
        if not txt:continue
        fr=x.get("frame");rr=x.get("frame_range");ts=x.get("time_s");src=x.get("source")
        loc=[]
        if fr is not None:loc.append("frame="+str(fr))
        if rr:loc.append("frames="+str(rr))
        if ts is not None:loc.append("time="+str(ts))
        lines.append("["+str(src)+" "+" ".join(loc)+"] "+txt)
    return "\n".join(lines)[:18000]

def reader_call(summary,tag,questions,key,url):
    qs=[{"i":i+1,"category":q.get("category"),"question":q.get("question")} for i,q in enumerate(questions)]
    prompt="你是严格的只读摘要答题器。只能用【摘要】回答，不得使用摘要外知识。摘要不够回答时，answer 必须写“无法确认”。\n\n【摘要】\n"+summary+"\n\n【问题】\n"+json.dumps(qs,ensure_ascii=False)+"\n\n只输出 JSON：{\"answers\":[{\"i\":1,\"answer\":\"...\"}]}"
    r=model_call([{"role":"user","content":prompt}],model="doubao-seed-2-1-lite",api_key=key,base_url=url,timeout=120,thinking_disabled=True,max_tokens=1800)
    obj=parse_json(r.get("text") or "");ans=obj.get("answers") or []
    return {int(x.get("i")):str(x.get("answer") or "") for x in ans if x.get("i")}

def judge_call(gold,maas_ans,v11_ans,key,url):
    prompt="你是严格评分员。根据金标逐题比较两套摘要答案。可答题：关键事实正确且无矛盾=1，否则0。防硬编题（unanswerable=true）：只有明确说无法确认才=1；若给出具体但视频外的事实，correct=0 且 hallucinated=1。\n输出 JSON：{\"items\":[{\"i\":1,\"maas_correct\":0,\"v11_correct\":0,\"maas_hallucinated\":0,\"v11_hallucinated\":0,\"reason\":\"...\"}]}\n\n金标：\n"+json.dumps(gold,ensure_ascii=False)+"\nMaaS答案：\n"+json.dumps(maas_ans,ensure_ascii=False)+"\nv11答案：\n"+json.dumps(v11_ans,ensure_ascii=False)
    r=model_call([{"role":"user","content":prompt}],model="doubao-seed-2-1-lite",api_key=key,base_url=url,timeout=120,thinking_disabled=True,max_tokens=2200)
    obj=parse_json(r.get("text") or "");return {int(x.get("i")):x for x in (obj.get("items") or []) if x.get("i")}

def audit_call(cid,maas,v11,key,url):
    lab=LAB.get(cid) or DEF.get(cid) or {}; human_brand=lab.get("人工品牌") or lab.get("brand") or ""; human_status=lab.get("人工品牌状态") or ""
    prompt="你是证据审校员。证据只来自平台帧 VLM/OCR/ASR/事件记录；请只判断“摘要是否被这些证据支持”，不要称事实正确率。\n对两套摘要分别把句子/原子声明归档为：supported(有支持)、partial(部分支持)、unsupported(无依据)、contradicted(与证据矛盾)。contradicted 单列。另列 brand_claims，每项 {brand,certainty:confirmed|suspected|unsure}；不要因为标题出现品牌就当看见车标。若平台记录有时间线，再判 order_ok、wrong_order、missing_key_events；没有则 timeline=null。\n输出 JSON：{\"maas\":{...},\"v11\":{...}}，每个对象字段 claims_total,supported,partial,unsupported,contradicted,contradiction_examples,brand_claims,timeline,title_only_claims。\n\n人工品牌原始标签："+str(human_brand)+"；人工品牌状态："+str(human_status)+"\n\n证据：\n"+ev_text(cid)+"\n\nMaaS摘要：\n"+maas+"\n\nv11摘要：\n"+v11
    r=model_call([{"role":"user","content":prompt}],model="doubao-seed-2-1-lite",api_key=key,base_url=url,timeout=150,thinking_disabled=True,max_tokens=3000)
    return parse_json(r.get("text") or "")

def run_case(cid,key,url):
    rep=next(x for x in REP["cases"] if x["id"]==cid); item=Q[cid]; qs=item["questions"]
    gold=[{"i":i+1,"question":q.get("question"),"answer":q.get("draft_answer"),"unanswerable":bool(q.get("unanswerable"))} for i,q in enumerate(qs)]
    maas_ans=reader_call(rep.get("maas") or "",cid+"-maas",qs,key,url); v11_ans=reader_call(rep.get("v11") or "",cid+"-v11",qs,key,url)
    judged=judge_call(gold,maas_ans,v11_ans,key,url); audit=audit_call(cid,rep.get("maas") or "",rep.get("v11") or "",key,url)
    return {"id":cid,"title":rep.get("title",""),"gold":gold,"maas_answers":maas_ans,"v11_answers":v11_ans,"judge":judged,"audit":audit}

def main():
    ap=argparse.ArgumentParser();ap.add_argument("--api-key",default=os.environ.get("ARK_API_KEY",""));ap.add_argument("--base-url",default="https://maas.zhiruicx.com/token/v1");ap.add_argument("--workers",type=int,default=4);ap.add_argument("--out",default=os.path.join(HERE,"machine_raw.json"));args=ap.parse_args()
    if not args.api_key:raise SystemExit("missing ARK_API_KEY")
    ids=[x["id"] for x in REP["cases"]];results={}
    if os.path.exists(args.out):
        try:results={x["id"]:x for x in json.load(open(args.out,encoding="utf-8"))}
        except Exception:pass
    todo=[cid for cid in ids if cid not in results]
    with ThreadPoolExecutor(max_workers=max(1,args.workers)) as ex:
        futs={ex.submit(run_case,cid,args.api_key,args.base_url):cid for cid in todo}
        for f in as_completed(futs):
            cid=futs[f]
            try:r=f.result()
            except Exception as e:r={"id":cid,"error":str(e)[:500]}
            with LOCK:
                results[cid]=r; json.dump([results[i] for i in ids if i in results],open(args.out,"w",encoding="utf-8"),ensure_ascii=False,indent=2)
                print(cid,"ok" if "error" not in r else r["error"],flush=True)
    print("done",len(results),args.out)
if __name__=="__main__":main()

