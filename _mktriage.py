# -*- coding: utf-8 -*-
import io, json
cards={c['id']:c for c in json.load(io.open('_neg_cards.json',encoding='utf-8'))}
PRELIM={
 'w煤': ['b3-003','b3-028','b3-054','b3-065','i-00be55cd','i-d6bcb9f5','i-066a0856','i-14a12885',
        'i-fb0173a4','i-34a7fe6a','i-42163c3c','i-4aba55a4','i-5c36aa7f','i-c2134b03','i-c94dc6a1',
        'i-d4ebaef5','i-e599bf81','i-f97a9839','b3-027'],
 'y菕u': ['i-b42da35f'],
 'd脿i': ['b3-007','b3-009','b3-032','b3-057','b3-059','b3-044','b3-036','i-7637e181','b3-063'],
}
WHY={
 'b3-003':'鍏矾姝ｅ父琛岄┒锛屾棤杞﹀崰閬?,
 'b3-028':'绾枃瀛楅暱鏂囨埅鍥撅紝鏃犲彲鍒よ溅杈?,
 'b3-054':'澶滈棿琛岃溅璁板綍浠甯歌窡杞?,
 'b3-065':'杞﹀唴/杞﹁韩鐗瑰啓+鑱婂ぉ鎴浘锛屾棤鍗犻亾鐢婚潰',
 'i-00be55cd':'杞﹀唴鑷媿鍙ｆ挱',
 'i-d6bcb9f5':'鎵嬫満銆岃繚娉曞鐞嗐€岮pp 鎴浘锛屼笉鏄幇鍦鸿溅杈?,
 'i-066a0856':'瀹堟湜鍏堥攱娓告垙鐢婚潰',
 'i-14a12885':'灞曞巺鎻愯溅',
 'i-fb0173a4':'琛岃溅璁板綍浠甯歌椹?,
 'i-34a7fe6a':'椋庢櫙鑸媿',
 'i-42163c3c':'琛岃溅璁板綍浠仠杞﹀満琛岄┒',
 'i-4aba55a4':'鎽╂墭澶滈獞',
 'i-5c36aa7f':'鍒€鍏峰箍鍛婄壒鍐?,
 'i-c2134b03':'鍎跨鏃ュ父',
 'i-c94dc6a1':'灞曞巺鎻愯溅',
 'i-d4ebaef5':'App 鎴浘+杞︽祦锛屾棤鍗犻亾',
 'i-e599bf81':'婕斿嚭/澶滃簵鐜板満',
 'i-f97a9839':'鍚冮潰鍙ｆ挱',
 'b3-027':'榛戝睆+鏂囧瓧鎴浘',
 'i-b42da35f':'绗?甯ц溅鍋滃湪榛勮壊缃戞牸绾匡紙绂佸仠鍖猴級涓?,
 'b3-007':'鍦板簱鍏呯數浣嶏紝杞﹀湪妗嗗唴浣嗘湁榛勭豢绾匡紝鏄惁鍘嬬嚎鐪嬩笉娓?,
 'b3-009':'杞﹀仠鍦ㄦゼ鍓嶇‖璐ㄩ摵瑁呬笂锛屾槸鍚︽湁杞︿綅绾跨湅涓嶆竻',
 'b3-032':'杞﹀仠鍦ㄦ姢鏍?鍥存尅杈癸紝鏄惁鍗犱汉琛岄亾鐪嬩笉娓?,
 'b3-057':'杞﹀仠璺竟锛屾槸鍚︾鍋滅湅涓嶆竻',
 'b3-059':'杞﹀仠璺紭鏍戞梺锛屾槸鍚﹀崰浜鸿閬撶湅涓嶆竻',
 'b3-044':'鐧借溅璐村鍋滆溅锛屾槸鍚﹁秺绾跨湅涓嶆竻',
 'b3-036':'钃濊壊鐞嗘兂鍋滃湪鍏呯數涓撶敤浣嶏紝鏄惁璺ㄤ袱浣嶇湅涓嶆竻',
 'i-7637e181':'搴楅棬鍙ｈ矾杈瑰仠杞︼紝瀛楀箷绉板湪绛夎创鑶?,
 'b3-063':'涓よ溅鍋滆矾鍙?鏂戦┈绾胯竟锛屾槸鍚﹀帇绾跨湅涓嶆竻',
}
def card(cid):
    c=cards[cid]
    th=''.join('<img src="%s">' % t for t in c['thumbs'])
    sysout = '/'.join(c['types']) if c['types'] else ('鈥? if c['status']=='ok' else c['status']+'/'+c['reason'])
    flag = ' class="warn"' if c['types'] else ''
    return ('<div class="card%s"><div class="hh"><b>%s</b><span class="sys">绯荤粺锛?s</span>'
            '<a href="%s" target="_blank">鍘熶换鍔?/a></div><div class="title">%s</div>'
            '<div class="thumbs">%s</div><div class="why">%s</div>'
            '<div class="pick"><label><input type="radio" name="%s" value="鏃?>鏃?/label>'
            '<label><input type="radio" name="%s" value="鏈壜峰仠绂佸仠鍖?>鏈壜峰仠绂佸仠鍖?/label>'
            '<label><input type="radio" name="%s" value="鏈壜峰帇绾?>鏈壜峰帇绾?/label>'
            '<label><input type="radio" name="%s" value="鏈壜峰崰涓や釜杞︿綅">鏈壜峰崰涓や釜杞︿綅</label>'
            '<label><input type="radio" name="%s" value="鏈壜峰牭閫氶亾">鏈壜峰牭閫氶亾</label>'
            '<label><input type="radio" name="%s" value="鏈壜峰仠浜鸿閬撴垨榛勭嚎鍖?>鏈壜峰仠浜鸿閬?/label>'
            '<label><input type="radio" name="%s" value="unclear">鐪嬩笉娓?/label></div></div>') % (
        flag, cid, sysout, c['task'], c['title'], th, WHY.get(cid,''),
        cid, cid, cid, cid, cid, cid, cid)
groups=[('y菕u','鈶?鍒濆垽锛氭湁杩濊锛堥渶浣犵‘璁ょ被鍨嬶級',PRELIM['y菕u']),
        ('d脿i','鈶?鍒濆垽锛氱湅涓嶆竻 / 鍒や笉浜嗭紙闇€浣犲畾锛?,PRELIM['d脿i']),
        ('w煤','鈶?鍒濆垽锛氭棤杩濊锛堥渶浣犵‘璁ゅ悗璁″叆璐熶緥锛?,PRELIM['w煤'])]
body=''
for key,label,ids in groups:
    cardshtml=''.join(card(c) for c in ids)
    body += '<section><h2>%s <span class="n">%d 鏉?/span></h2>%s</section>' % (label, len(ids), cardshtml)
html = '''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>璐熶緥 29 鏉?路 鍒濆垽鍒嗗爢</title>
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
<h1>璐熶緥 29 鏉?路 鍒濆垽鍒嗕笁鍫?/h1>
<p class="lead">鎴戞寜甯х湅杩囦簡锛屽厛鍒嗕簡涓夊爢锛?b>鏈夎繚瑙?1 鏉?/ 鍒や笉浜?9 鏉?/ 鍍忔棤杩濊 19 鏉?/b>銆備綘鍙渶瑕佸湪姣忓紶鍗′笂鐐逛竴涓嬬‘璁ゆ垨鏀瑰垽锛岀劧鍚庡鍑恒€?/p>
<div class="bar"><button onclick="exp()">瀵煎嚭瑁佸畾 JSON</button> <span id="cnt" style="color:#6b7280;margin-left:10px"></span></div>
%s
<textarea id="out" placeholder="瀵煎嚭缁撴灉璐磋繖閲岀粰鎴?></textarea>
</div><script>
function exp(){const o=[];document.querySelectorAll('input[type=radio]:checked').forEach(i=>o.push({id:i.name,gold:i.value}));
document.getElementById('out').value=JSON.stringify(o,null,1);
document.getElementById('cnt').textContent='宸茶 '+o.length+' / 29';}
</script></body></html>''' % body
with io.open('neg-29-triage.html','w',encoding='utf-8') as f:
    f.write(html)
print('ok', len(html))
