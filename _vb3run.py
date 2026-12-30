# -*- coding: utf-8 -*-
import os
import subprocess, os
ROOT = r'C:/Users/jinxi/Documents/deepseek-harness/default-workspace/carvlm-demo'
PY = r'C:/Users/jinxi/.dsh/dsh-runtimes/dsh-primary-runtime/dependencies/python/python.exe'
KEY = 'os.environ.get("MAAS_API_KEY", "")'
MODELS = ['doubao-seed-2-1-lite', 'doubao-seed-2-0-lite', 'doubao-seed-2-1-pro']
env = dict(os.environ); env['CARVLM_MAX_TOKENS']='3000'; env['PYTHONUTF8']='1'
for m in MODELS:
    out = 'eval\\results_vb3_' + m.replace('.','_')
    cmd = [PY, 'eval\\run.py', '--cases', '_vb_cases.json', '--frames-source', 'maas',
           '--maas-ak', KEY, '--api-key', KEY, '--model', m,
           '--base-url', 'https://maas.zhiruicx.com/token/v1', '--out', out,
           '--maas-frame-budget', '6', '--vote', '3', '--vote-threads', '3',
           '--no-summary-pass', '--no-prefilter', '--no-review-queue']
    print('=== vb3', m, flush=True)
    r = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace')
    print('=== vb3', m, 'exit', r.returncode, flush=True)