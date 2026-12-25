$code = @'
# -*- coding: utf-8 -*-
import io, json
cards={c['id']:c for c in json.load(io.open('_neg_cards.json',encoding='utf-8'))}
PRELIM={
 'wú': ['b3-003','b3-028','b3-054','b3-065','i-00be55cd','i-d6bcb9f5','i-066a0856','i-14a12885',
        'i-fb0173a4','i-34a7fe6a','i-42163c3c','i-4aba55a4','i-5c36aa7f','i-c2134b03','i-c94dc6a1',
        'i-d4ebaef5','i-e599bf81','i-f97a9839','b3-027'],
 'yǒu': ['i-b42da35f'],
 'dài': ['b3-007','b3-009','b3-032','b3-057','b3-059','b3-044','b3-036','i-7637e181','b3-063'],
}
WHY={
 'b3-003':'公路正常行驶，无车占道',
 'b3-028':'纯文字长文截图，无可判车辆',
 'b3-054':'夜间行车记录仪正常跟车',
 'b3-065':'车内/车身特写+聊天截图，无占道画面',
 'i-00be55cd':'车内自拍口播',
 'i-d6bcb9f5':'手机「违法处理」App 截图，不是现场车辆',
 'i-066a0856':'守望先锋游戏画面',
 'i-14a12885':'展厅提车',
 'i-fb0173a4':'行车记录仪正常行驶',
 'i-34a7fe6a':'风景航拍',
 'i-42163c3c':'行车记录仪停车场行驶',
 'i-4aba55a4':'摩托夜骑',
 'i-5c36aa7f':'刀具广告特写',
 'i-c2134b03':'儿童日常',
 'i-c94dc6a1':'展厅提车',
 'i-d4ebaef5':'App 截图+车流，无占道',
 'i-e599bf81':'演出/夜店现场',
 'i-f97a9839':'吃面口播',
 'b3-027':'黑屏+文字截图',
 'i-b42da35f':'第3帧车停在黄色网格线（禁停区）上',
 'b3-007':'地库充电位，车在框内但有黄绿线，是否压线看不清',
 'b3-009':'车停在楼前硬质铺装上，是否有车位线看不清',
 'b3-032':'车停在护栏/围挡边，是否占人行道看不清',
 'b3-057':'车停路边，是否禁停看不清',
 'b3-059':'车停路缘树旁，是否占人行道看不清',
 'b3-044':'白车贴墙停车，是否越线看不清',
 'b3-036':'蓝色理想停在充电专用位，是否跨两位看不清',
 'i-7637e181':'店门口路边停车，字幕称在等贴膜',
 'b3-063':'两车停路口/斑马线边，是否压线看不清',
}
def card(cid):
    c=cards[cid]
    th=''.join('<img src="%s">' % t for t in c['thumbs'])
    sysout = '/'.join(c['types']) if c['types'] else ('—' if c['status']=='ok' else c['status']+'/'+c['reason'])
    flag = ' class="warn"' if c['types'] else ''
    return ('<div class="card%s"><div class="hh"><b>%s</b><span class="sys">系统：%s</span>'
            '<a href="%s" target="_blank">原任务</a></div><div class="title">%s</div>'
            '<div class="thumbs">%s</div><div class="why">%s</div>'
            '<div class="pick"><label><input type="radio" name="%s" value="无">无</label>'
            '<label><input type="radio" name="%s" value="有·停禁停区">有·停禁停区</label>'
            '<label><input type="radio" name="%s" value="有·压线">有·压线</label>'
            '<label><input type="radio" name="%s" value="有·占两个车位">有·占两个车位</label>'
            '<label><input type="radio" name="%s" value="有·堵通道">有·堵通道</label>'
            '<label><input type="radio" name="%s" value="有·停人行道或黄线区">有·停人行道</label>'
            '<label><input type="radio" name="%s" value="unclear">看不清</label></div></div>') % (
        flag, cid, sysout, c['task'], c['title'], th, WHY.get(cid,''),
        cid, cid, cid, cid, cid, cid, cid)
groups=[('yǒu','① 初判：有违规（需你确认类型）',PRELIM['yǒu']),
        ('dài','② 初判：看不清 / 判不了（需你定）',PRELIM['dài']),
        ('wú','③ 初判：无违规（需你确认后计入负例）',PRELIM['wú'])]
body=''
for key,label,ids in groups:
    cardshtml=''.join(card(c) for c in ids)
    body += '<section><h2>%s <span class="n">%d 条</span></h2>%s</section>' % (label, len(ids), cardshtml)
html = '''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>负例 29 条 · 初判分堆</title>
<style>*{box-sizing:border-box}body{margin:0;background:#f5f6f8;color:#1d2129;font:13px/1.6 -apple-system,"PingFang SC","Microsoft YaHei",sans-serif}
.wrap{max-width:1500px;margin:0 auto;padding:18px}h1{font-size:24px;margin:0 0 4px}.lead{color:#4e5969;margin:0 0 10px}
section{background:#fff;border:1px solid #e3e8f0;border-radius:10px;padding:12px;margin-bottom:14px}
h2{font-size:18px;margin:0 0 10px}h2 .n{font-size:13px;color:#6b7280;font-weight:400}
.card{border:1px solid #e8ecf3;border-radius:8px;padding:8px 10px;margin-bottom:8px}
.card.warn{border-color:#ffc069;background:#fffaf3}
.hh{display:flex;gap:10px;align-items:center;flex-wrap:wrap}.hh b{font-size:14px}
.sys{background:#eef5ff;color:#165dff;border-radius:999px;padding:0 8px;font-size:12px}
.title{color:#4e5969;font-size:12.5px;margin:2px 0 4px}
.thumbs{display:flex;gap:4px;margin:4px 0}.thumbs img{height:96px;border-radius:4px;border:1px solid #e3e8f0}
.why{color:#8a4b00;font-size:12.5px;margin:2px 0 4px}
.pick label{margin-right:10px;font-size:12.5px;white-space:nowrap}
button{padding:8px 18px;border-radius:6px;border:1px solid #165dff;background:#165dff;color:#fff;font-size:14px;cursor:pointer}
textarea{width:100%;height:180px;margin-top:10px;font-family:Consolas,monospace;font-size:11px}
.bar{position:sticky;top:0;background:#f5f6f8;padding:8px 0;z-index:9}
</style></head><body><div class="wrap">
<h1>负例 29 条 · 初判分三堆</h1>
<p class="lead">我按帧看过了，先分了三堆：<b>有违规 1 条 / 判不了 9 条 / 像无违规 19 条</b>。你只需要在每张卡上点一下确认或改判，然后导出。</p>
<div class="bar"><button onclick="exp()">导出裁定 JSON</button> <span id="cnt" style="color:#6b7280;margin-left:10px"></span></div>
%s
<textarea id="out" placeholder="导出结果贴这里给我"></textarea>
</div><script>
function exp(){const o=[];document.querySelectorAll('input[type=radio]:checked').forEach(i=>o.push({id:i.name,gold:i.value}));
document.getElementById('out').value=JSON.stringify(o,null,1);
document.getElementById('cnt').textContent='已裁 '+o.length+' / 29';}
</script></body></html>''' % body
with io.open('neg-29-triage.html','w',encoding='utf-8') as f:
    f.write(html)
print('ok', len(html))
'@
Set-Content -Path '_mktriage.py' -Value $code -Encoding UTF8