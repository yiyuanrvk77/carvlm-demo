# -*- coding: utf-8 -*-
import os
import subprocess
ROOT = r'C:/Users/jinxi/Documents/deepseek-harness/default-workspace/carvlm-demo'
PY = r'C:/Users/jinxi/.dsh/dsh-runtimes/dsh-primary-runtime/dependencies/python/python.exe'
KEY = 'os.environ.get("MAAS_API_KEY", "")'
JOBS = [('1280', 'results_res1280_screen', '_miss1280.json'), ('1600', 'results_res1600_screen', '_miss1600.json')]
for name, out, cases in JOBS:
    cmd = [PY, 'eval\\run.py', '--cases', cases, '--frames-source', 'maas',
           '--maas-ak', KEY, '--api-key', KEY, '--model', 'doubao-seed-2-1-lite',
           '--base-url', 'https://maas.zhiruicx.com/token/v1', '--out', 'eval\\' + out,
           '--maas-frame-budget', '6', '--max-side', name, '--vote', '1',
           '--vote-threads', '2', '--no-summary-pass', '--no-prefilter', '--no-review-queue']
    print('=== fill', name, flush=True)
    r = subprocess.run(cmd, cwd=ROOT)
    print('=== fill', name, 'exit', r.returncode, flush=True)