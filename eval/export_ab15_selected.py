# -*- coding: utf-8 -*-
import json, shutil, sys
from PIL import Image
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT/"eval"))
import frames as F
out=ROOT/"assets"/"ab15";out.mkdir(parents=True,exist_ok=True)
cases=json.load(open(ROOT/"_ab_frame_cases_15.json",encoding="utf-8"))["cases"]
held={}
def load(tag):
    d={}
    for line in open(ROOT/"eval"/("results_ab15_"+tag)/"results.jsonl",encoding="utf-8"):
        if line.strip():
            r=json.loads(line);d[r["id"]]=r
    return d
E=load("even");A=load("adaptive")
for c in cases:
    cid=c["id"];held[cid]={}
    for tag,rec in (("even",E.get(cid,{})),("adaptive",A.get(cid,{}))):
        files=sorted((ROOT/"eval"/("results_ab15_"+tag)/"frames"/cid).glob("m_*.jpg"))
        allp=[]
        for p in files:
            try:i=int(p.stem.split("_")[1])
            except:continue
            allp.append((i,str(p)))
        if not allp:held[cid][tag]=[];continue
        mb=6;n0=len(allp)
        if tag=="even":
            idx=sorted({round(j*(n0-1)/(mb-1)) for j in range(mb)}) if n0>1 else [0]
        else:
            fb=rec.get("frame_fallback_used")
            if fb=="even":idx=sorted({round(j*(n0-1)/(mb-1)) for j in range(mb)}) if n0>1 else [0]
            else:idx=sorted(F.pick_peaks(allp,mb,coverage_slots=(3 if fb=="coverage" else 0)))
        arr=[]
        for j,i in enumerate(idx):
            if 0<=i<len(allp):
                dst=out/("%s_%s_%02d.jpg"%(tag,cid,j)); im=Image.open(allp[i][1]).convert("RGB"); im.thumbnail((320,240)); im.save(dst,"JPEG",quality=78,optimize=True); arr.append("assets/ab15/"+dst.name)
        held[cid][tag]=arr
json.dump(held,open(ROOT/"_ab15_selected.json","w",encoding="utf-8"),ensure_ascii=False,indent=1)
print(json.dumps({k:{t:len(v) for t,v in x.items()} for k,x in held.items()},ensure_ascii=False,indent=1))
