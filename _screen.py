# -*- coding: utf-8 -*-
import os
import subprocess, sys, os
ROOT = r'C:/Users/jinxi/Documents/deepseek-harness/default-workspace/carvlm-demo'
PY = r'C:/Users/jinxi/.dsh/dsh-runtimes/dsh-primary-runtime/dependencies/python/python.exe'
KEY = 'os.environ.get("MAAS_API_KEY", "")'
ARMS = [('768', 768), ('1280', 1280), ('1600', 1600)]
for name, ms in ARMS:
    out = 'eval\\results_res%s_screen' % name
    cmd = [PY, 'eval\\run.py', '--cases', '_res_cases.json', '--frames-source', 'maas',
           '--maas-ak', KEY, '--api-key', KEY, '--model', 'doubao-seed-2-1-lite',
           '--base-url', 'https://maas.zhiruicx.com/token/v1', '--out', out,
           '--maas-frame-budget', '6', '--max-side', str(ms), '--vote', '1',
           '--vote-threads', '2', '--no-summary-pass', '--no-prefilter', '--no-review-queue']
    print('=== arm', name, flush=True)
    r = subprocess.run(cmd, cwd=ROOT)
    print('=== arm', name, 'exit', r.returncode, flush=True)