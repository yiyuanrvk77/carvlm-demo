# -*- coding: utf-8 -*-
import os
import subprocess
ROOT = r'C:/Users/jinxi/Documents/deepseek-harness/default-workspace/carvlm-demo'
PY = r'C:/Users/jinxi/.dsh/dsh-runtimes/dsh-primary-runtime/dependencies/python/python.exe'
KEY = 'os.environ.get("MAAS_API_KEY", "")'
MODELS = ["doubao-seed-2-1-lite","doubao-seed-2-0-lite","glm-5.3-flash","deepseek-v4-flash","doubao-seed-2-1-pro"]
for m in MODELS:
    out = 'eval\\results_cmp_' + m.replace('.','_')
    cmd = [PY, 'eval\\run.py', '--cases', '_res_cases.json', '--frames-source', 'maas',
           '--maas-ak', KEY, '--api-key', KEY, '--model', m,
           '--base-url', 'https://maas.zhiruicx.com/token/v1', '--out', out,
           '--maas-frame-budget', '6', '--vote', '1', '--vote-threads', '1',
           '--no-summary-pass', '--no-prefilter', '--no-review-queue']
    print('=== cmp', m, flush=True)
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
    print('=== cmp', m, 'exit', r.returncode, flush=True)