# -*- coding: utf-8 -*-
import json,os,re,sys
from concurrent.futures import ThreadPoolExecutor,as_completed
HERE=os.path.dirname(os.path.abspath(__file__));EVAL=os.path.dirname(HERE);ROOT=os.path.dirname(EVAL);sys.path.insert(0,EVAL)
from model import call as model_call
REP=json.load(open(os.path.join(ROOT,"v11-ab15.json"),encoding="utf-8"))
def parse(t):
 t=str(t or "").strip();t=re.sub(r"^```(?:json)?\s*","",t);t=re.sub(r"\s*```$","",t);a=t.find("{");b=t.rfind("}");return json.loads(t[a:b+1])
def analyze(c,key,url):
 prompt="""你是品牌证据审校员。只判断摘要是否把“理想”写成目标车辆的已确认品牌。规则：
1) 标题、话题标签、平台线索、疑似/可能/未经确认、举例、车主群体称呼，都不算已确认理想品牌。
2) 只有摘要明确声称目标车辆有可见理想车标/尾标/品牌标识，才记为 confirmed_visible。
3) 对 MaaS 和 v11 两段摘要分别输出 JSON：
{"maas":{"mention_ideal":true/false,"ideal_status":"confirmed_visible|suspected|title_or_metadata_only|not_mentioned","quote":"...","evidence_basis":"visible_badge|appearance_only|title_only|none"},"v11":{...}}
不要输出解释。

标题："""+c.get("title","")+"""
MaaS摘要："""+c.get("maas","")+"""
v11摘要："""+c.get("v11","")
 r=model_call([{"role":"user","content":prompt}],model="doubao-seed-2-1-lite",api_key=key,base_url=url,timeout=120,thinking_disabled=True,max_tokens=1200)
 return c["id"],parse(r.get("text") or "")
def main():
 key=os.environ.get("ARK_API_KEY","");url="https://maas.zhiruicx.com/token/v1";out={}
 with ThreadPoolExecutor(max_workers=4) as ex:
  fs=[ex.submit(analyze,c,key,url) for c in REP["cases"]]
  for f in as_completed(fs):
   cid,x=f.result();out[cid]=x;print(cid,flush=True)
 json.dump([out[c["id"]] for c in REP["cases"]],open(os.path.join(HERE,"brand_audit.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=2)
if __name__=="__main__":main()

