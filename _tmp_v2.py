import json, sys
sys.stdout.reconfigure(encoding='utf-8')
v2 = json.load(open('回归集-20261221-v2.json', encoding='utf-8'))
print('keys', [k for k in v2 if k != 'cases'])
print('sha', v2.get('sha256'), '| pools', v2.get('pools'))
print('case keys', list(v2['cases'][0].keys()))
g = json.load(open('金标修正-20261221.json', encoding='utf-8'))
print('goldfix keys', list(g.keys()), len(g.get('cases', {})))
print('rule baseline exists?', __import__('os').path.exists('规则层-基线.json'))