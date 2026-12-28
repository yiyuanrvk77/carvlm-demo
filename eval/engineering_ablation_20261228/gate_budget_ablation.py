# -*- coding: utf-8 -*-
"""实验2：质量门开/关；实验3：12 vs 16 帧证据覆盖（不调模型）。"""
from __future__ import annotations
import json, os, statistics, sys, time
HERE=os.path.dirname(os.path.abspath(__file__)); EVAL=os.path.dirname(HERE); ROOT=os.path.dirname(EVAL)
sys.path.insert(0, EVAL)
import video_evidence as VE  # noqa: E402
import detector as DET  # noqa: E402
from PIL import Image  # noqa: E402
import numpy as np  # noqa: E402

IDS_FILE=os.path.join(EVAL,"v11_smoke15.json")
FX=os.path.join(ROOT,"_fx45v7.json")
ENG=os.path.join(EVAL,"results_sum45_v11_eng15","results.jsonl")
OUT=os.path.join(HERE,"gate_budget_ablation.json")
MD=os.path.join(HERE,"gate_budget_ablation.md")

def frames_for(case):
    d=os.path.join(ROOT, case.get("frames_dir") or "")
    files=sorted([x for x in os.listdir(d) if x.startswith("m_") and x.lower().endswith((".jpg",".jpeg",".png"))]) if os.path.isdir(d) else []
    return [os.path.join(d,x) for x in files]

def fq(item):
    w=int(item.get("car_width_px") or 0); sh=float(item.get("sharp_car") or 0)
    return bool((w>=110 and sh>=45.0) or (w>=300 and sh>=27.0))

def gate_experiment():
    ids=json.load(open(IDS_FILE,encoding="utf-8"))["ids"]
    eng={x["id"]:x for x in [json.loads(l) for l in open(ENG,encoding="utf-8") if l.strip()]}
    labels={x["id"]:x for x in json.load(open(os.path.join(ROOT,"_merged37_v2.json"),encoding="utf-8"))}
    defaults={x["id"]:x for x in json.load(open(os.path.join(ROOT,"label-45-page-defaults-20261227.json"),encoding="utf-8"))}
    rows=[]
    for cid in ids:
        row=eng.get(cid) or {}
        engpack=row.get("event_pack") or {}
        engdata=engpack.get("engineering") or {}
        q=engdata.get("quality_gate") or {}
        lab=labels.get(cid) or defaults.get(cid) or {}
        typ=str(lab.get("人工行为类型") or lab.get("type") or "")
        admitted=bool(q.get("ok"))
        rows.append({"id":cid,"gold_type":typ,"gate_on_admitted":admitted,"gate_off_admitted":True,
                     "gate_reason":q.get("reason") or "", "max_car_px":q.get("max_car_px"),
                     "best_sharp_car":q.get("best_sharp_car"),
                     "summary_tokens":int(row.get("total_tokens") or 0),
                     "summary_total_s":float(row.get("total_s") or 0)})
    admitted=[r for r in rows if r["gate_on_admitted"]]; rejected=[r for r in rows if not r["gate_on_admitted"]]
    out={"purpose":"experiment 2: quality gate on/off; current implementation is a post-detection quality label","rows":rows,
         "summary":{"n":len(rows),"gate_on_admitted":len(admitted),"gate_off_admitted":len(rows),
                    "gate_off_extra_low_quality":len(rejected),"rejected_ids":[r["id"] for r in rejected],
                    "detect_s_saved":None,
                    "skippable_summary_tokens":sum(r["summary_tokens"] for r in rejected),
                    "skippable_summary_total_s":round(sum(r["summary_total_s"] for r in rejected),2),
                    "note":"当前 gate 在检测完成后只打质量标签，不提前中止；没有检测耗时差。若未来把 gate 用作准入并跳过摘要，可避免被拒样本的摘要成本。"}}
    return out

def budget_experiment():
    ids=json.load(open(IDS_FILE,encoding="utf-8"))["ids"]
    fx={x["id"]:x for x in json.load(open(FX,encoding="utf-8"))}
    eng={x["id"]:x for x in [json.loads(l) for l in open(ENG,encoding="utf-8") if l.strip()]}
    rows=[]
    for cid in ids:
        row=eng.get(cid) or {}; pack=row.get("event_pack") or {}; summary=row.get("summary") or {}
        paths=frames_for(fx.get(cid) or {}); n=len(paths)
        # Only compare cases with enough source frames for a real 16-frame budget.
        if n<16: continue
        scenes=((summary.get("frame_selection") or {}).get("shot_coverage") or {}).get("scenes") or []
        scene_ranges=[{"title":s.get("title") or "","frame_range":[int(s.get("start") or 0),int(s.get("end") or 0)]} for s in scenes]
        recs=[{"frame_index":i,"time_s":float(i),"path":p} for i,p in enumerate(paths)]
        p12,m12=VE.pick_shot_aware_frames(recs,12,scene_ranges); p16,m16=VE.pick_shot_aware_frames(recs,16,scene_ranges)
        s12={int(x["frame_index"]) for x in p12}; s16={int(x["frame_index"]) for x in p16}
        terms=pack.get("required_terms") or []
        def covered(sel):
            hit=[]
            for term in terms:
                aliases=VE.TERM_ALIASES.get(term,[term]); ok=False
                for it in pack.get("timeline") or []:
                    fr=it.get("frame"); rr=it.get("frame_range")
                    inset=(isinstance(fr,int) and fr in sel)
                    if isinstance(rr,list) and len(rr)>=2:
                        try: inset=any(int(x) in sel for x in range(min(int(rr[0]),int(rr[-1])),max(int(rr[0]),int(rr[-1]))+1))
                        except Exception: pass
                    if inset and any(a in str(it.get("text") or "") for a in aliases): ok=True; break
                if ok: hit.append(term)
            return hit
        c12=covered(s12); c16=covered(s16)
        rows.append({"id":cid,"source_frames":n,"terms_n":len(terms),"frame_set_12":sorted(s12),"frame_set_16":sorted(s16),"terms_12":len(c12),"terms_16":len(c16),"terms_added":sorted(set(c16)-set(c12)),"terms_12_list":c12,"terms_16_list":c16,"actual_12_tokens":int(row.get("total_tokens") or 0)})
    return {"purpose":"experiment 3: 12 vs 16 frame evidence coverage; token delta requires live model key","rows":rows,"summary":{"n_cases":len(rows),"terms_12":sum(r["terms_12"] for r in rows),"terms_16":sum(r["terms_16"] for r in rows),"terms_n":sum(r["terms_n"] for r in rows),"actual_12_tokens_sum":sum(r["actual_12_tokens"] for r in rows),"token_delta":None,"note":"No ARK_API_KEY; 16-frame actual summary/token not run."}}

def main():
    gate=gate_experiment(); budget=budget_experiment()
    out={"gate":gate,"budget":budget}
    json.dump(out,open(OUT,"w",encoding="utf-8"),ensure_ascii=False,indent=2)
    g=gate["summary"]; b=budget["summary"]
    md=["# 实验2/3：准入门与 12/16 帧", "", "## 实验2 准入门开/关", "", f"- 15 条已有记录的检测/质量门结果：{g["n"]} 条。", f"- 门开：{g["gate_on_admitted"]}/{g["n"]} 条通过质量门。", f"- 门关：{g["gate_off_admitted"]}/{g["n"]} 条全部进入下游；多放低质量 {g["gate_off_extra_low_quality"]} 条（{g["rejected_ids"]}）。", f"- 当前 gate 是检测后的质量标签，不是提前中止，因此没有实测检测耗时差。", f"- 若未来把门开用作准入并跳过被拒样本摘要，可避免摘要 tokens {g["skippable_summary_tokens"]}、总耗时 {g["skippable_summary_total_s"]}s（这是上限模拟，不是当前代码已实现）。", "", "## 实验3 12 / 16 帧", "", f"- 只有 {b["n_cases"]} 条源帧数 ≥16，可做严格 12 vs 16 对照；其余用例源帧不足，不能用补帧伪造。", f"- 证据要点覆盖（frame-level required terms）：12 帧 {b["terms_12"]}/{b["terms_n"]}，16 帧 {b["terms_16"]}/{b["terms_n"]}。", f"- 12 帧实际 tokens 合计（这 {b["n_cases"]} 条）：{b["actual_12_tokens_sum"]}。", "- 16 帧实际摘要 tokens：未测。当前环境没有 `ARK_API_KEY`；不能用 mock 或估算冒充。", "", "## 判读", "", "准入门开/关：当前代码的 gate 是检测后的质量标签，不是提前中止，因此没有实测检测耗时差；门关会多放 2 条无车样本。", "", "12/16 帧：只能先给出证据覆盖 pilot，不能给实际摘要 token 对比；需要 key 后跑同一 7 条的 16 帧真实摘要。"]
    open(MD,"w",encoding="utf-8").write("\n".join(md)+"\n")
    print(json.dumps({"gate":g,"budget":b},ensure_ascii=False,indent=2))

if __name__=="__main__": main()

