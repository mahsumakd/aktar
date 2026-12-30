'use strict';
const $ = id => document.getElementById(id);
const text = (id, value) => { $(id).textContent = value; };
const fmt = n => n >= 1048576 ? (n / 1048576).toFixed(1) + ' MB' :
    n >= 1024 ? (n / 1024).toFixed(1) + ' KB' : n + ' B';
let active = false, loading = false, sending = false, revision = '', generation = 0;
function reset(msg='') {
  generation++;
  active=false; revision='';
  $('transfer').hidden=true; $('login').hidden=false; $('exit').hidden=true;
  $('pin').value=''; $('files').value=''; $('list').replaceChildren(); $('sent').replaceChildren();
  text('uploadStatus',''); text('status',msg); selection();
}
async function api(path,opts) {
  const controller=new AbortController();
  const timeout=setTimeout(()=>controller.abort(),10000);
  try {
    const r=await fetch(path,{...opts,signal:controller.signal});
    const j=await r.json();
    if(!r.ok) {
      const e=new Error(j.error||'İşlem tamamlanamadı.');e.code=r.status;throw e;
    }
    return j;
  } catch(e) {
    if(e.code && e instanceof Error && e.name==='Error') throw e;
    throw Error('Bağlantı kesildi. Ağı ve tahtadaki oturumu kontrol et.');
  } finally {clearTimeout(timeout);}
}
function node(tag,value,cls) {
  const n=document.createElement(tag); if(value)n.textContent=value; if(cls)n.className=cls; return n;
}
function render(j) {
  const key=JSON.stringify(j); if(revision===key)return;
  revision=key;
  const list=$('list'), sent=$('sent'); list.replaceChildren();sent.replaceChildren();
  if(!j.files.length)list.append(node('li','Henüz paylaşılan dosya yok.'));
  for(const f of j.files) {
    const row=node('li'), a=node('a'), line=node('span',f.name);
    a.href='download/'+f.id; a.download=f.name;line.append(node('small',fmt(f.size)));
    a.append(line,node('b','İndir ↓')); row.append(a); list.append(row);
  }
  const labels={pending:'Onay bekliyor',accepted:'Kabul edildi',rejected:'Reddedildi'};
  for(const f of [...j.receipts].reverse()) {
    const row=node('li'); row.append(node('span',f.name),node('b',labels[f.state],f.state));
    sent.append(row);
  }
}
async function refresh(initial=false) {
  if(loading)return;
  loading=true;
  const at=generation;
  try {
    const j=await api('list');if(at!==generation)return;
    active=true; $('login').hidden=true; $('transfer').hidden=false; $('exit').hidden=false;
    text('status',''); render(j);
  } catch(e) {
    if(at!==generation)return;
    if(e.code===401||e.code===410) {
      if(!(initial&&e.code===401)) reset(e.message);
    } else text('status',e.message);
  } finally {loading=false;}
}
$('pinform').addEventListener('submit',async e=>{
  e.preventDefault();const button=e.currentTarget.querySelector('button');button.disabled=true;
  try {
    await api('login',{method:'POST',headers:{'X-Aktar':'1','Content-Type':'application/json'},body:JSON.stringify({pin:$('pin').value})});
    $('pin').value='';active=true;await refresh();
  } catch(err) { text('status',err.message);$('pin').select(); }
  finally {button.disabled=false;}
});
$('exit').onclick=async()=>{
  if(sending)return;
  try {await api('logout',{method:'POST',headers:{'X-Aktar':'1'},body:''});reset();}
  catch(e){text('status',e.message);}
};
$('refresh').onclick=()=>refresh();
function selection() {
  const f=Array.from($('files').files);
  text('selection',f.length===0?'Birden fazla dosya seçebilirsin.':(f.length===1?f[0].name:f.length+' dosya')+' · '+fmt(f.reduce((n,x)=>n+x.size,0)));
  $('send').disabled=sending||!f.length;
}
$('files').onchange=selection;
function upload(file,progress) {
  return new Promise((resolve,reject)=>{
    const x=new XMLHttpRequest(); x.open('POST','upload');
    x.setRequestHeader('X-Aktar','1');x.setRequestHeader('X-Filename',encodeURIComponent(file.name));
    x.upload.onprogress=e=>progress(e.loaded);
    x.onload=()=>{
      try {const j=JSON.parse(x.responseText); if(x.status!==200)throw Error(j.error||j.message);resolve();}
      catch(e){reject(e);}
    };
    x.onerror=()=>reject(Error('Bağlantı kesildi.'));
    x.send(file);
  });
}
$('send').onclick=async()=>{
  const files=Array.from($('files').files);
  if(sending||!files.length)return;
  const total=files.reduce((n,f)=>n+f.size,0), errors=[];
  let done=0;sending=true;
  $('send').disabled=$('files').disabled=$('exit').disabled=true;
  $('progress').hidden=false;$('progress').value=0;
  try {
    for(const file of files){
      if(!active)break;
      text('send','Gönderiliyor…');text('uploadStatus','');
      try{
        if(file.size>1073741824)throw Error('1 GiB sınırını aşıyor.');
        await upload(file,n=>{$('progress').value=100*(done+n)/Math.max(1,total);});
        await refresh();
      }catch(e){errors.push(file.name+' — '+e.message);}
      done+=file.size;
    }
  } finally {
    sending=false; $('files').disabled=$('exit').disabled=false;
    $('progress').hidden=true; text('send','Gönder');$('files').value='';selection();
    text('uploadStatus',errors.join(' · '));if(active)refresh();
  }
};
setInterval(()=>{if(active&&!document.hidden)refresh();},2500);
document.addEventListener('visibilitychange',()=>{if(active&&!document.hidden)refresh();});
refresh(true);
