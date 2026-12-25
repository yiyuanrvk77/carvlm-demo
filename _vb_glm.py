# -*- coding: utf-8 -*-
import subprocess, os
ROOT = r'C:/Users/jinxi/Documents/deepseek-harness/default-workspace/carvlm-demo'
PY = r'C:/Users/jinxi/.dsh/dsh-runtimes/dsh-primary-runtime/dependencies/python/python.exe'
KEY = 'ak_ea9d92b5-e0e0-4485-a85e-a0cbf2d91cdee9d6783b-e26a-4408-9a60-aa2c64ce0a49'
env = dict(os.environ); env['CARVLM_MAX_TOKENS'] = '12000'; env['PYTHONUTF8']='1'
cmd = [PY, 'eval\\run.py', '--cases', '_vb_cases.json', '--frames-source', 'maas',
       '--maas-ak', KEY, '--api-key', KEY, '--model', 'glm-5.3-flash',
       '--base-url', 'https://maas.zhiruicx.com/token/v1', '--out', 'eval\\results_vb_glm-5_3-flash',
       '--maas-frame-budget', '6', '--vote', '1', '--vote-threads', '2',
       '--no-summary-pass', '--no-prefilter', '--no-review-queue']
r = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace')
print('exit', r.returncode, flush=True)