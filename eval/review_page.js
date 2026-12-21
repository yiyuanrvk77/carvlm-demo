const KEY='gold:'+document.title;
const store=JSON.parse(localStorage.getItem(KEY)||'{}');
function save(){localStorage.setItem(KEY,JSON.stringify(store));updateProgress()}
function st(id){return store[id]||(store[id]={has:'',type:'',correct:'',note:'',ev:[]})}
function updateProgress(){
  let n=0;document.querySelectorAll('.card').forEach(c=>{
    const d=st(c.dataset.id);const ok=d.has&&d.correct;c.classList.toggle('done',!!ok);if(ok)n++;
  });
  const el=document.getElementById('pg'); if(el) el.textContent=`已填 ${n}/${document.querySelectorAll('.card').length}`;
}
document.querySelectorAll('.card').forEach(card=>{
  const id=card.dataset.id,d=st(id);
  card.querySelectorAll('.opt').forEach(b=>{
    if(d.has===b.dataset.v)b.classList.add('on');
    b.onclick=()=>{d.has=b.dataset.v;card.querySelectorAll('.opt').forEach(x=>x.classList.toggle('on',x===b));save()};
  });
  card.querySelectorAll('select').forEach(s=>{
    const f=s.dataset.f;s.value=d[f]||'';
    s.onchange=()=>{d[f]=s.value;save()};
  });
  const note=card.querySelector('input[data-f="note"]');
  note.value=d.note||'';note.oninput=()=>{d.note=note.value;save()};
  card.querySelectorAll('.im').forEach(im=>{
    const i=+im.dataset.i;if((d.ev||[]).includes(i))im.classList.add('sel');
    im.onclick=()=>{im.classList.toggle('sel');
      d.ev=[...card.querySelectorAll('.im.sel')].map(x=>+x.dataset.i);save()};
  });
});
updateProgress();
document.getElementById('exp').onclick=()=>{
  const blob=new Blob([JSON.stringify(store,null,1)],{type:'application/json'});
  const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='gold.json';a.click();
};
document.getElementById('clr').onclick=()=>{if(confirm('清空全部标注？')){localStorage.removeItem(KEY);location.reload()}};