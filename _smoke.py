# -*- coding: utf-8 -*-
import subprocess
ROOT = r'C:/Users/jinxi/Documents/deepseek-harness/default-workspace/carvlm-demo'
PY = r'C:/Users/jinxi/.dsh/dsh-runtimes/dsh-primary-runtime/dependencies/python/python.exe'
KEY = 'ak_ea9d92b5-e0e0-4485-a85e-a0cbf2d91cdee9d6783b-e26a-4408-9a60-aa2c64ce0a49'
MODELS = ["doubao-seed-2-1-lite","doubao-seed-2-0-lite","doubao-seed-2-1-pro","glm-5.3-flash","deepseek-v4-flash","SenseNova-6.8-Flash-Lite"]
for m in MODELS:
    out = 'eval\\results_smoke_' + m.replace('.','_')
    cmd = [PY, 'eval\\run.py', '--cases', '_smoke_cases.json', '--frames-source', 'maas',
           '--maas-ak', KEY, '--api-key', KEY, '--model', m,
           '--base-url', 'https://maas.zhiruicx.com/token/v1', '--out', out,
           '--maas-frame-budget', '6', '--vote', '1', '--vote-threads', '2',
           '--no-summary-pass', '--no-prefilter', '--no-review-queue']
    print('=== smoke', m, flush=True)
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
    print('=== smoke', m, 'exit', r.returncode, (r.stdout or '')[-300:], (r.stderr or '')[-200:], flush=True)