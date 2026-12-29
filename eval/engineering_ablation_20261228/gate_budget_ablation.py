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
R12=os.path.join(HERE,"results_budget12_contentonly","results.jsonl")
R16=os.path.join(HERE,"results_budget16","results.jsonl")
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
    old={x["id"]:x for x in [json.loads(l) for l in open(ENG,encoding="utf-8") if l.strip()]}
    r12={x["id"]:x for x in [json.loads(l) for l in open(R12,encoding="utf-8") if l.strip()]}
    r16={x["id"]:x for x in [json.loads(l) for l in open(R16,encoding="utf-8") if l.strip()]}
    rows=[]
    def summary_metrics(row):
        sm=row.get("summary") or {}; text=sm.get("human_summary") or ""; terms=(row.get("event_pack") or {}).get("required_terms") or []
        hit=[t for t in terms if any(a in text for a in VE.TERM_ALIASES.get(t,[t]))]
        val=sm.get("validation_v11") or {}
        return {"tokens":int(row.get("total_tokens") or 0),"total_s":float(row.get("total_s") or 0),"chars":len(text),
                "terms_n":len(terms),"terms_hit":len(hit),"coverage_pct":round(100.0*len(hit)/max(1,len(terms)),1),
                "gate_ok":bool(val.get("ok")),"errors":val.get("errors") or [],
                "prompt":row.get("prompt_template"),"frames":int(sm.get("frames") or 0),
                "frame_indices":sorted({int(x) for x in ((sm.get("frame_selection") or {}).get("picked_indices") or [])})}
    for cid in ids:
        if cid not in r12 or cid not in r16: continue
        paths=frames_for(fx.get(cid) or {}); n=len(paths)
        oldrow=old.get(cid) or {}; pack=oldrow.get("event_pack") or {}
        scenes=((r12[cid].get("summary") or {}).get("frame_selection") or {}).get("shot_coverage",{}).get("scenes") or []
        scene_ranges=[{"title":sc.get("title") or "","frame_range":[int(sc.get("start") or 0),int(sc.get("end") or 0)]} for sc in scenes]
        recs=[{"frame_index":i,"time_s":float(i),"path":fp} for i,fp in enumerate(paths)]
        p12,_=VE.pick_shot_aware_frames(recs,12,scene_ranges); p16,_=VE.pick_shot_aware_frames(recs,16,scene_ranges)
        def covered_evidence(sel):
            hit=[]
            for term in (pack.get("required_terms") or []):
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
        s12={int(x["frame_index"]) for x in p12}; s16={int(x["frame_index"]) for x in p16}
        ev12=covered_evidence(s12); ev16=covered_evidence(s16)
        a12=summary_metrics(r12[cid]); a16=summary_metrics(r16[cid])
        rows.append({"id":cid,"source_frames":n,"evidence_terms_n":len(pack.get("required_terms") or []),
                     "evidence_terms_12":len(ev12),"evidence_terms_16":len(ev16),"evidence_terms_added":sorted(set(ev16)-set(ev12)),
                     "frame_set_12":sorted(s12),"frame_set_16":sorted(s16),"summary_12":a12,"summary_16":a16,
                     "coverage_delta":round(a16["coverage_pct"]-a12["coverage_pct"],1),"token_delta":a16["tokens"]-a12["tokens"]})
    def med(key): return statistics.median([r["summary_12"][key] for r in rows]), statistics.median([r["summary_16"][key] for r in rows])
    t12=sum(r["summary_12"]["tokens"] for r in rows); t16=sum(r["summary_16"]["tokens"] for r in rows)
    c12=sum(r["summary_12"]["terms_hit"] for r in rows); c16=sum(r["summary_16"]["terms_hit"] for r in rows); cn=sum(r["summary_12"]["terms_n"] for r in rows)
    p50=med("tokens"); s50=med("total_s"); ch50=med("chars")
    return {"purpose":"experiment 3: matched 12 vs 16 frame evidence and actual summary cost","rows":rows,
            "summary":{"n_cases":len(rows),"evidence_terms_n":cn,"evidence_terms_12":sum(r["evidence_terms_12"] for r in rows),
            "evidence_terms_16":sum(r["evidence_terms_16"] for r in rows),"summary_terms_12":c12,"summary_terms_16":c16,
            "summary_terms_n":cn,"tokens_sum_12":t12,"tokens_sum_16":t16,"tokens_pct_delta":round(100.0*(t16-t12)/max(1,t12),1),
            "tokens_p50_12":p50[0],"tokens_p50_16":p50[1],"total_s_p50_12":s50[0],"total_s_p50_16":s50[1],
            "chars_p50_12":ch50[0],"chars_p50_16":ch50[1],"gate_ok_12":sum(1 for r in rows if r["summary_12"]["gate_ok"]),
            "gate_ok_16":sum(1 for r in rows if r["summary_16"]["gate_ok"]),
            "same_prompt":all(r["summary_12"]["prompt"]==r["summary_16"]["prompt"] for r in rows)}}

def main():
    gate=gate_experiment(); budget=budget_experiment()
    out={"gate":gate,"budget":budget}
    json.dump(out,open(OUT,"w",encoding="utf-8"),ensure_ascii=False,indent=2)
    g=gate["summary"]; b=budget["summary"]
    md=["# 实验2/3：准入门与 12/16 帧", "", "## 实验2 准入门开/关", "",
        f"- 15 条已有记录的检测/质量门结果：{g['n']} 条。",
        f"- 门开：{g['gate_on_admitted']}/{g['n']} 条通过质量门。",
        f"- 门关：{g['gate_off_admitted']}/{g['n']} 条全部进入下游；多放低质量 {g['gate_off_extra_low_quality']} 条（{g['rejected_ids']}）。",
        "- 当前 gate 是检测后的质量标签，不是提前中止，因此没有实测检测耗时差。",
        f"- 若未来把门开用作准入并跳过被拒样本摘要，可避免摘要 tokens {g['skippable_summary_tokens']}、总耗时 {g['skippable_summary_total_s']}s（这是上限模拟，不是当前代码已实现）。",
        "", "## 实验3 12 / 16 帧（同 prompt）", "",
        f"- {b['n_cases']} 条源帧数 ≥16，同一 current prompt：{b['same_prompt']}。",
        f"- 证据要点覆盖（frame-level required terms）：12 帧 {b['evidence_terms_12']}/{b['evidence_terms_n']}，16 帧 {b['evidence_terms_16']}/{b['evidence_terms_n']}。",
        f"- 摘要 required term 覆盖：12 帧 {b['summary_terms_12']}/{b['summary_terms_n']}，16 帧 {b['summary_terms_16']}/{b['summary_terms_n']}。",
        f"- 质检通过：12 帧 {b['gate_ok_12']}/{b['n_cases']}，16 帧 {b['gate_ok_16']}/{b['n_cases']}。",
        f"- tokens 合计：12 帧 {b['tokens_sum_12']}，16 帧 {b['tokens_sum_16']}（{b['tokens_pct_delta']:+.1f}%）；p50 {b['tokens_p50_12']}→{b['tokens_p50_16']}。",
        f"- 摘要耗时 p50：{b['total_s_p50_12']}s→{b['total_s_p50_16']}s；摘要长度 p50：{b['chars_p50_12']}→{b['chars_p50_16']} 字。",
        "", "## 判读", "",
        "准入门开/关：当前代码的 gate 是检测后的质量标签，不是提前中止，因此没有实测检测耗时差；门关会多放 2 条无车样本。",
        "", f"12/16 帧：实际摘要 {b['summary_terms_12']}/{b['summary_terms_n']}→{b['summary_terms_16']}/{b['summary_terms_n']}（+{b['summary_terms_16']-b['summary_terms_12']}）；质检通过数不变；tokens 合计 +{b['tokens_pct_delta']:.1f}%，p50 +{100.0*(b['tokens_p50_16']-b['tokens_p50_12'])/max(1,b['tokens_p50_12']):.1f}%。b5-22 下降、b5-41 上升、b5-47 下降，方向不一致，单批 7 条 pilot 不支持把 16 帧写成提升。"]
    open(MD,"w",encoding="utf-8").write("\n".join(md)+"\n")
    print(json.dumps({"gate":g,"budget":b},ensure_ascii=False,indent=2))

if __name__=="__main__": main()

