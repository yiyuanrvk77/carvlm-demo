# -*- coding: utf-8 -*-
import json,os,re,statistics,csv,collections
HERE=os.path.dirname(os.path.abspath(__file__));EVAL=os.path.dirname(HERE);ROOT=os.path.dirname(EVAL)
raw=json.load(open(os.path.join(HERE,"machine_raw.json"),encoding="utf-8"));rep=json.load(open(os.path.join(ROOT,"v11-ab15.json"),encoding="utf-8"));ba=json.load(open(os.path.join(HERE,"brand_audit.json"),encoding="utf-8"));cm={x["id"]:x for x in json.load(open(os.path.join(HERE,"content_metadata.json"),encoding="utf-8"))};rows={x["id"]:x for x in [json.loads(l) for l in open(os.path.join(EVAL,"results_sum45_v11_frame_refs","results.jsonl"),encoding="utf-8") if l.strip()]};lab={x["id"]:x for x in json.load(open(os.path.join(ROOT,"_merged37_v2.json"),encoding="utf-8"))};defs={x["id"]:x for x in json.load(open(os.path.join(ROOT,"label-45-page-defaults-20261227.json"),encoding="utf-8"))}
QMAP={x["id"]:x for x in rep["cases"]}
qa={"maas":0,"v11":0,"maas_h":0,"v11_h":0,"maas_unans_ok":0,"v11_unans_ok":0,"unans_n":0}; per=[]
for r in raw:
 mc=vc=mh=vh=mu=vu=0
 for i in range(1,6):
  x=(r.get("judge") or {}).get(str(i)) or {}
  mc+=int(x.get("maas_correct") or 0);vc+=int(x.get("v11_correct") or 0);mh+=int(x.get("maas_hallucinated") or 0);vh+=int(x.get("v11_hallucinated") or 0)
  if i==5: mu+=int(x.get("maas_correct") or 0);vu+=int(x.get("v11_correct") or 0)
 qa["maas"]+=mc;qa["v11"]+=vc;qa["maas_h"]+=mh;qa["v11_h"]+=vh;qa["maas_unans_ok"]+=mu;qa["v11_unans_ok"]+=vu;qa["unans_n"]+=1
 per.append({"id":r["id"],"maas_correct":mc,"v11_correct":vc,"maas_hallucinated":mh,"v11_hallucinated":vh})
ev={s:collections.Counter() for s in ["maas","v11"]};title_only={s:0 for s in ["maas","v11"]};brand={s:collections.Counter() for s in ["maas","v11"]}
for r in raw:
 for s in ["maas","v11"]:
  a=(r.get("audit") or {}).get(s) or {}
  for k in ["claims_total","supported","partial","unsupported","contradicted"]:ev[s][k]+=int(a.get(k) or 0)
  title_only[s]+=len(a.get("title_only_claims") or [])
for c,x in zip(rep["cases"],ba):
 for s in ["maas","v11"]:brand[s][str((x.get(s) or {}).get("ideal_status") or "unknown")]+=1
tim={s:collections.Counter() for s in ["maas","v11"]};bad={s:[] for s in ["maas","v11"]}
for r in raw:
 evn=int((rows[r["id"]].get("event_pack") or {}).get("stats",{}).get("event_n") or 0)
 if evn<=0:continue
 for s in ["maas","v11"]:
  t=((r.get("audit") or {}).get(s) or {}).get("timeline")
  if isinstance(t,dict):ok=bool(t.get("order_ok"))
  elif isinstance(t,str):ok=t=="order_ok"
  else:ok=None
  tim[s][str(ok)]+=1
  if ok is False:bad[s].append(r["id"])
def dens(t):
 t=t or "";sents=[x for x in re.split(r"[。；!?！？\n]+",t) if x.strip()];times=re.findall(r"(?:约|大约|从|于)?\s*\d+(?:\.\d+)?\s*(?:秒|s|帧)|(?:\d{1,2}:\d{2})",t);grams=[t[i:i+8] for i in range(max(0,len(t)-7))];red=1-len(set(grams))/max(1,len(grams)) if grams else 0
 return {"chars":len(t),"sentences":len(sents),"time_markers":len(times),"frame_refs":len(re.findall(r"帧\s*\d+",t)),"uncertainty":len(re.findall(r"疑似|未经确认|无法确认|不可辨识|无法辨别",t)),"redundancy_pct":round(100*red,1)}
den={s:{"chars":[],"sentences":[],"time_markers":0,"frame_refs":0,"uncertainty":0,"redundancy_pct":[]} for s in ["maas","v11"]}
for c in rep["cases"]:
 for s in ["maas","v11"]:
  d=dens(c.get(s));den[s]["chars"].append(d["chars"]);den[s]["sentences"].append(d["sentences"]);den[s]["time_markers"]+=d["time_markers"];den[s]["frame_refs"]+=d["frame_refs"];den[s]["uncertainty"]+=d["uncertainty"];den[s]["redundancy_pct"].append(d["redundancy_pct"])
for s in den:
 den[s]["chars_p50"]=statistics.median(den[s]["chars"]);den[s]["sentences_p50"]=statistics.median(den[s]["sentences"]);den[s]["redundancy_p50"]=statistics.median(den[s]["redundancy_pct"]);den[s].pop("chars");den[s].pop("sentences");den[s].pop("redundancy_pct")
ct={}
for c in rep["cases"]:
 m=cm.get(c["id"]) or {};t=m.get("content_type") if m.get("content_type")!="unknown" else (m.get("unit_type") or "unknown");ct.setdefault(t,[]).append(c)
ct_sum={k:{"n":len(v),"maas_empty":sum(1 for c in v if not (c.get("maas") or "").strip()),"v11_empty":sum(1 for c in v if not (c.get("v11") or "").strip())} for k,v in ct.items()}
def rate(c,k):return round(100.0*c[k]/max(1,c["claims_total"]),1)
support={s:{"strict_supported":ev[s]["supported"],"supported_or_partial":ev[s]["supported"]+ev[s]["partial"],"unsupported":ev[s]["unsupported"],"contradicted":ev[s]["contradicted"],"claims_total":ev[s]["claims_total"],"strict_rate":rate(ev[s],"supported"),"broad_rate":round(100.0*(ev[s]["supported"]+ev[s]["partial"])/max(1,ev[s]["claims_total"]),1),"unsupported_rate":rate(ev[s],"unsupported"),"contradicted_rate":rate(ev[s],"contradicted")} for s in ["maas","v11"]}
# write brand human-review csv
with open(os.path.join(HERE,"brand_visibility_review.csv"),"w",encoding="utf-8-sig",newline="") as f:
 w=csv.writer(f);w.writerow(["case_id","title","task_url","human_brand_raw","human_brand_status","visibility_candidate","human_visibility_3level","maas_ideal_status","maas_quote","v11_ideal_status","v11_quote","note"])
 for c,x in zip(rep["cases"],ba):
  lb=lab.get(c["id"]) or defs.get(c["id"]) or {};rawb=str(lb.get("人工品牌") or lb.get("brand") or "");st=str(lb.get("人工品牌状态") or "")
  cand="不可见（待确认）" if rawb.startswith("看不清") else ("可见（待三级确认）" if st=="confirmed_target" and "认对" in rawb else "待人工")
  tid=((rows.get(c["id"]) or {}).get("platform_evidence") or {}).get("task_id") or ""; note="b5-47：MaaS称车尾有理想车标，v11称未清晰展示；需人工定三级" if c["id"]=="b5-47" else ""
  w.writerow([c["id"],c.get("title",""),"https://maas.zhiruicx.com/analyse-admin/tasks/"+tid,rawb,st,cand,"",(x.get("maas") or {}).get("ideal_status"),(x.get("maas") or {}).get("quote"),(x.get("v11") or {}).get("ideal_status"),(x.get("v11") or {}).get("quote"),note])
out={"generated_at":"2026-12-29","machine_proxy":True,"qa":qa,"qa_per_case":per,"evidence_support":support,"title_only_claim_count":title_only,"brand_status":{s:dict(v) for s,v in brand.items()},"timeline":{s:{"counts":dict(v),"wrong_order_ids":bad[s]} for s,v in tim.items()},"content_types":ct_sum,"density":den,"boundaries":["机器reader和机器审校不是人工金标","题面/答案仍是平台证据生成的草案","品牌三级可见度待人工填 brand_visibility_review.csv","当前15条无article，内容类型覆盖不能代表文章类","45条固定集锁死后才可作为正式验收","必含事实覆盖率题面取自 v11 自己的 event pack，属自证，需两臂并集+人工裁后重算"]}
json.dump(out,open(os.path.join(HERE,"machine_summary.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=2)
md=["# MaaS vs v11 六项对比（机器版）","","> 机器 reader/审校，不是人工金标；只能定方向。","","## 1. 摘要-only 问答（机器 reader，75题）",f"- MaaS {qa[chr(109)+chr(97)+chr(97)+chr(115)]}/75，v11 {qa[chr(118)+chr(49)+chr(49)]}/75。",f"- 防硬编题：MaaS {qa[chr(109)+chr(97)+chr(97)+chr(115)+chr(95)+chr(117)+chr(110)+chr(97)+chr(110)+chr(115)+chr(95)+chr(111)+chr(107)]}/15，v11 {qa[chr(118)+chr(49)+chr(49)+chr(95)+chr(117)+chr(110)+chr(97)+chr(110)+chr(115)+chr(95)+chr(111)+chr(107)]}/15 明确答无法确认。",f"- 机器评分记录 answerable 幻觉条数：MaaS {qa[chr(109)+chr(97)+chr(97)+chr(115)+chr(95)+chr(104)]}，v11 {qa[chr(118)+chr(49)+chr(49)+chr(95)+chr(104)]}。","","## 2. 证据支持率（不是事实正确率）","| 系统 | 严格有支持 | 支持+部分 | 无依据 | 与证据矛盾 |","|---|---:|---:|---:|---:|"]
for s,name in [("maas","MaaS"),("v11","v11")]:
 x=support[s];md.append(f"| {name} | {x[chr(115)+chr(116)+chr(114)+chr(105)+chr(99)+chr(116)+chr(95)+chr(114)+chr(97)+chr(116)+chr(101)]}% | {x[chr(98)+chr(114)+chr(111)+chr(97)+chr(100)+chr(95)+chr(114)+chr(97)+chr(116)+chr(101)]}% | {x[chr(117)+chr(110)+chr(115)+chr(117)+chr(112)+chr(112)+chr(111)+chr(114)+chr(116)+chr(101)+chr(100)+chr(95)+chr(114)+chr(97)+chr(116)+chr(101)]}% | {x[chr(99)+chr(111)+chr(110)+chr(116)+chr(114)+chr(97)+chr(100)+chr(105)+chr(99)+chr(116)+chr(101)+chr(100)+chr(95)+chr(114)+chr(97)+chr(116)+chr(101)]}% |")
md += ["", "## 3. 时间顺序（仅有 event_timeline 的子集）", f"- MaaS: {tim[chr(109)+chr(97)+chr(97)+chr(115)]}；v11: {tim[chr(118)+chr(49)+chr(49)]}。", f"- v11 判为 wrong_order：{bad[chr(118)+chr(49)+chr(49)]}。", "", "## 4. 品牌证据（目标品牌=理想）", f"- MaaS 分布：{dict(brand[chr(109)+chr(97)+chr(97)+chr(115)])}。", f"- v11 分布：{dict(brand[chr(118)+chr(49)+chr(49)])}。", "- b5-47：MaaS=confirmed_visible，v11=title_or_metadata_only；人工三级可见度必须确认后再算最终 precision/recall。", "- 三级可见度表：brand_visibility_review.csv。", "", "## 5. 内容类型覆盖（描述）", str(ct_sum), "", "## 6. 信息密度（描述，不计总分）", f"- MaaS: {den[chr(109)+chr(97)+chr(97)+chr(115)]}", f"- v11: {den[chr(118)+chr(49)+chr(49)]}", f"- title-only claims：MaaS {title_only[chr(109)+chr(97)+chr(97)+chr(115)]}，v11 {title_only[chr(118)+chr(49)+chr(49)]}。", "", "## 结论", "- 证据支持率方向清楚：v11 更少无依据和矛盾。", "- 机器 reader 高 15/75（v11 58 vs MaaS 43），但仍是机器 reader，不能当最终；必须人工 15×5 定调。", "- 品牌校准需要人工三级可见度，当前不伪造 precision/recall。", "- 15 条只有 video/mixed，没有 article；文章类结论必须等 45 条固定集。"]
open(os.path.join(HERE,"six_tests_report.md"),"w",encoding="utf-8").write("\n".join(md)+"\n")
print(json.dumps(out,ensure_ascii=False,indent=2))

