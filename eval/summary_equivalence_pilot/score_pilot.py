# -*- coding: utf-8 -*-
"""Score the 15x5 summary-equivalence pilot. Uses LLM only as a pre-scorer; human columns remain blank."""
from __future__ import annotations
import argparse,csv,json,os,re,sys,statistics
from concurrent.futures import ThreadPoolExecutor,as_completed
HERE=os.path.dirname(os.path.abspath(__file__)); EVAL=os.path.dirname(HERE); ROOT=os.path.dirname(EVAL)
sys.path.insert(0,EVAL)
from model import call as model_call

def load(p): return json.load(open(p,encoding="utf-8"))
def map_rows(rows): return {r.get("id"):r for r in rows if r.get("id")}
def parse_first_json(text):
    t=str(text or "").strip(); t=re.sub(r"^```(?:json)?\s*","",t); t=re.sub(r"\s*```$","",t)
    a=t.find("{"); b=t.rfind("}")
    if a>=0 and b>a: return json.loads(t[a:b+1])
    raise ValueError("no json")

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--gold",required=True);ap.add_argument("--summary",required=True);ap.add_argument("--video",required=True);ap.add_argument("--api-key",default=os.environ.get("ARK_API_KEY",""));ap.add_argument("--base-url",default="https://maas.zhiruicx.com/token/v1");ap.add_argument("--out",default=os.path.join(HERE,"score_review.csv"));ap.add_argument("--out-json",default=os.path.join(HERE,"score_summary.json"));args=ap.parse_args()
    if not args.api_key: raise SystemExit("缺少 ARK_API_KEY")
    gold=map_rows(load(args.gold)); summ=map_rows(load(args.summary)); video=map_rows(load(args.video))
    rows=[]; tasks=[]
    for cid,g in gold.items():
        ga=g.get("answers") or {}; sa=(summ.get(cid) or {}).get("answers") or {}; va=(video.get(cid) or {}).get("answers") or {}
        qs=[]
        for i in range(1,6):
            if str(ga.get(f"verified{i}","")).lower() not in ("yes","true","1"): continue
            qs.append({"i":i,"question":ga.get(f"question{i}",""),"gold":ga.get(f"gold{i}",""),"evidence_frame":ga.get(f"frame{i}",""),"evidence_time_s":ga.get(f"time{i}",""),"summary":sa.get(f"answer{i}",""),"video":va.get(f"answer{i}","")})
        tasks.append((cid,g.get("title",""),qs))
    def judge(task):
        cid,title,qs=task
        prompt="""你是严格但保守的视频问答评分员。下面有同一组问题的金标答案、摘要组答案、视频组答案。只判断答案是否命中金标关键事实。
输出 JSON：{"items":[{"i":1,"summary_correct":0/1,"video_correct":0/1,"summary_unsupported":0/1,"reason":"..."}]}。
若答案与金标矛盾、遗漏关键信息或引入无依据内容，正确记0；表达差异不影响。

视频："""+title+"""
数据："""+json.dumps(qs,ensure_ascii=False)
        r=model_call([{"role":"user","content":prompt}],model="doubao-seed-2-1-lite",api_key=args.api_key,base_url=args.base_url,timeout=120,thinking_disabled=True,max_tokens=2200)
        obj=parse_first_json(r.get("text") or "")
        return cid,title,qs,{int(x.get("i")):x for x in (obj.get("items") or [])}
    judged={}
    with ThreadPoolExecutor(max_workers=3) as ex:
        futs=[ex.submit(judge,t) for t in tasks]
        for f in as_completed(futs):
            cid,title,qs,ans=f.result(); judged[cid]=ans
            for q in qs:
                a=ans.get(q["i"]) or {}
                rows.append({"case_id":cid,"title":title,"q_no":q["i"],"question":q["question"],"gold":q["gold"],"evidence_frame":q["evidence_frame"],"evidence_time_s":q["evidence_time_s"],"summary_answer":q["summary"],"video_answer":q["video"],"summary_correct":int(a.get("summary_correct") or 0),"video_correct":int(a.get("video_correct") or 0),"summary_unsupported":int(a.get("summary_unsupported") or 0),"reason":a.get("reason",""),"human_summary_score":"","human_video_score":"","human_note":""})
    rows.sort(key=lambda x:(x["case_id"],x["q_no"]))
    with open(args.out,"w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0].keys()) if rows else ["case_id"]);w.writeheader();w.writerows(rows)
    n=len(rows); sc=sum(r["summary_correct"] for r in rows);vc=sum(r["video_correct"] for r in rows);uns=sum(r["summary_unsupported"] for r in rows)
    out={"n_questions":n,"summary_correct":sc,"video_correct":vc,"summary_acc":round(100*sc/max(1,n),1),"video_acc":round(100*vc/max(1,n),1),"relative_to_video":round(100*sc/max(1,vc),1),"summary_unsupported":uns,"summary_unsupported_rate":round(100*uns/max(1,n),1),"note":"LLM pre-score; human columns blank. Not final until reviewed."}
    json.dump(out,open(args.out_json,"w",encoding="utf-8"),ensure_ascii=False,indent=2);print(json.dumps(out,ensure_ascii=False,indent=2))
if __name__=="__main__": main()

