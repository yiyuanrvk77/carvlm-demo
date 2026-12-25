$code = @'
import glob, io, json, os
rows=[json.loads(l) for l in io.open('eval/results_neg30/results.jsonl',encoding='utf-8') if l.strip()]
ids=[r['id'] for r in rows]
os.makedirs('_negshots', exist_ok=True)
info={}
for cid in ids:
    ps=sorted(glob.glob('eval/results_neg30/frames/' + cid + '/*.jpg'))
    info[cid]=len(ps)
with io.open('_negshots/info.json','w',encoding='utf-8') as f:
    json.dump(info, f, indent=1)
print(json.dumps(info, ensure_ascii=False))
'@
Set-Content -Path '_shotinfo.py' -Value $code -Encoding UTF8