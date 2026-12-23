# -*- coding: utf-8 -*-
"""Compare two blind annotation exports; print agreement and Cohen kappa."""
import argparse, json, os

def kappa(pairs):
    n=len(pairs)
    if not n:return None
    po=sum(a==b for a,b in pairs)/n
    vals=sorted(set(a for a,b in pairs)|set(b for a,b in pairs))
    pe=sum((sum(a==v for a,b in pairs)/n)*(sum(b==v for a,b in pairs)/n) for v in vals)
    return {"n":n,"observed_agreement":round(po,4),"cohen_kappa":round((po-pe)/(1-pe),4) if pe<1 else None}

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("labels_a")
    ap.add_argument("labels_b")
    ap.add_argument("--out", default="")
    a=ap.parse_args()
    A=json.load(open(a.labels_a,encoding="utf-8")); B=json.load(open(a.labels_b,encoding="utf-8"))
    ids=sorted(set(A)&set(B))
    unclear=[]; manual=[]; brands=[]; details=[]
    for cid in ids:
        x,y=A[cid],B[cid]
        unclear.append((bool(x.get("unclear")),bool(y.get("unclear"))))
        mx=set(x.get("manual_types") or []); my=set(y.get("manual_types") or [])
        manual.append(("|".join(sorted(mx)),"|".join(sorted(my))))
        brands.append((x.get("human_brand_status"),y.get("human_brand_status")))
        if mx!=my or bool(x.get("unclear"))!=bool(y.get("unclear")):
            details.append({"id":cid,"a_types":sorted(mx),"b_types":sorted(my),"a_unclear":bool(x.get("unclear")),"b_unclear":bool(y.get("unclear"))})
    out={"common_cases":len(ids),"unclear":kappa(unclear),"manual_types_exact":kappa(manual),"brand_status":kappa(brands),"disagreements":details}
    print(json.dumps(out,ensure_ascii=False,indent=1))
    if a.out:json.dump(out,open(a.out,"w",encoding="utf-8"),ensure_ascii=False,indent=1)

if __name__=="__main__": main()
