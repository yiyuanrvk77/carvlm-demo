const KEY='carvlm28b';
let state={};
try{state=JSON.parse(localStorage.getItem(KEY)||'{}')}catch(e){state={}}
function save(){
  const s={};
  document.querySelectorAll('.card').forEach(c=>{
    const sel=c.querySelector('select[data-id]');
    if(!sel) return;
    const id=sel.dataset.id;
    const b=c.querySelector('select[id^=b]').value;
    const r=c.querySelector('select[id^=r]').value;
    const t=c.querySelector('input[type=text]').value;
    const v=(c.querySelector('input[type=radio]:checked')||{}).value||'';
    s[id]={b:b,r:r,t:t,v:v};
  });
  state=s;
  localStorage.setItem(KEY,JSON.stringify(s));
  const done=Object.values(s).filter(x=>x.b&&x.r&&x.v).length;
  document.getElementById('stat').textContent='已完成 '+done+' / '+document.querySelectorAll('.card').length;
}
function exp(){
  save();
  const blob=new Blob([JSON.stringify(state,null,1)],{type:'application/json'});
  const a=document.createElement('a');
  a.href=URL.createObjectURL(blob); a.download='标注结果.json'; a.click();
}
function clr(){ if(confirm('清空所有标注？')){ localStorage.removeItem(KEY); location.reload(); } }
document.addEventListener('change',save);
document.addEventListener('input',save);
window.addEventListener('load',function(){
  document.querySelectorAll('.card').forEach(function(c){
    const sel=c.querySelector('select[data-id]'); if(!sel) return;
    const id=sel.dataset.id, v=state[id]; if(!v) return;
    const b=c.querySelector('select[id^=b]'), r=c.querySelector('select[id^=r]'), t=c.querySelector('input[type=text]');
    if(b&&v.b) b.value=v.b;
    if(r&&v.r) r.value=v.r;
    if(t&&v.t) t.value=v.t;
    if(v.v){ const rad=c.querySelector('input[type=radio][value="'+v.v+'"]'); if(rad) rad.checked=true; }
  });
  save();
});