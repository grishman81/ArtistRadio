PAGE = r'''<!doctype html>
<html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes">
<title>ArtistRadio</title>
<style>
*{box-sizing:border-box}
body{margin:0;color:white;background:#100b12;font:16px -apple-system,BlinkMacSystemFont,Arial,sans-serif;--accent:#ff7768}
#glow{position:fixed;inset:0;z-index:-1;background:radial-gradient(ellipse at 85% 0%,var(--tone,#b36165),transparent 74%),linear-gradient(#53233f,#100b12 82%);transition:background 1s}
main{width:min(100%,480px);margin:auto;min-height:100svh;padding:max(env(safe-area-inset-top),12px) 5% max(env(safe-area-inset-bottom),8px);padding-inline:min(5vw,24px);display:flex;flex-direction:column;justify-content:space-between;gap:12px}
header,section,nav,.row,button{display:flex;align-items:center}
header,section,nav,.row{justify-content:space-between}
header{font-weight:750;font-size:24px;letter-spacing:-.7px}
header svg:first-child{color:var(--accent)}
button{cursor:pointer;color:inherit;background:none;border:0;min-height:44px;min-width:44px;padding:0;justify-content:center;gap:5px;font:inherit}
button:active{opacity:.62}button:disabled{opacity:.35}
svg{width:25px;height:25px;flex-shrink:0;stroke:currentColor;fill:none;stroke-width:1.9;stroke-linecap:round;stroke-linejoin:round}
h1,h2,p{margin:0}h1{text-align:center;font-size:clamp(20px,5.6vw,26px)}
#live{display:block;font-size:11px;letter-spacing:2px;margin-top:7px}
#live:before{content:'● ';color:var(--accent)}
#art,.thumb{position:relative;overflow:hidden;background:linear-gradient(150deg,#6e3c67,#ff9b78 55%,#381835);border-radius:16px;display:grid;place-items:center}
#art{width:min(100%,max(235px,100svh - 430px));aspect-ratio:1;margin:0 auto;box-shadow:0 12px 30px #0004}
#art svg{width:40%;height:40%;opacity:.8}
img{position:absolute;width:100%;height:100%;object-fit:cover;inset:0;transition:opacity 1.4s}
h2{font-size:clamp(22px,6vw,29px);letter-spacing:-.7px}
p{margin-top:4px;color:#eddee7}
.clip,h1,h2,p,b{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0}
#bar{height:4px;background:#ffffff42;border-radius:4px;overflow:hidden;margin:16px 0 6px}
#fill{height:100%;background:var(--accent);transition:width 1s linear}
small{font-size:13px;color:#dbced7}
#play{background:white;color:#100b12;border-radius:50%;width:66px;height:66px}
#play svg,#next svg{width:31px;height:31px}
.active,#heart.active{color:var(--accent)}
#heart.active svg{fill:currentColor}
.thumb{width:51px;height:51px;flex-shrink:0;border-radius:8px}
#up{justify-content:flex-start;gap:13px;text-align:left}
b{display:block;margin-top:4px}
nav{border-top:1px solid #fff2;padding-top:8px;color:#c7bcc6}
nav button{flex-direction:column;font-size:12px;flex:1}
dialog{background:#211723;color:white;border:1px solid #ffffff20;border-radius:24px;width:min(94%,450px);max-height:80svh;padding:20px}
dialog::backdrop{background:#0009}
input{width:100%;padding:12px;border:0;border-radius:10px;font:inherit;margin:10px 0}
.item{padding:12px 0;border-bottom:1px solid #ffffff18;overflow-wrap:anywhere}
#msg{position:fixed;top:10%;left:50%;transform:translateX(-50%);width:min(90%,420px);text-align:center;background:#251822;padding:14px;border-radius:14px;box-shadow:0 5px 25px #0005}
#msg:empty{display:none}
@media(max-height:740px){main{gap:9px}#play{width:54px;height:54px}#bar{margin-top:10px}}
@media(min-width:900px) and (min-height:540px){
 main{display:grid;width:min(94vw,1500px);padding:clamp(18px,3vh,44px) 2vw;
 grid-template-columns:minmax(0,1.05fr) minmax(0,1fr);
 grid-template-rows:auto 1fr auto auto 1fr auto;
 grid-template-areas:"head head" "cover station" "cover details" "cover controls" "cover upcoming" "tabs tabs";
 gap:clamp(16px,3vh,44px) clamp(36px,5vw,100px);align-items:center}
 header{grid-area:head;font-size:30px}
 h1{grid-area:station;text-align:left;align-self:end;font-size:clamp(21px,1.9vw,32px)}
 #live{margin-top:12px;color:#ffb6ab;letter-spacing:3px}
 #art{grid-area:cover;width:min(100%,70vh);border-radius:24px;
 box-shadow:0 24px 70px #0006;align-self:center}
 #details{grid-area:details;min-width:0}
 #song{font-size:clamp(32px,3vw,56px);white-space:normal;display:-webkit-box;
 -webkit-line-clamp:2;-webkit-box-orient:vertical;line-height:1.1;overflow-wrap:anywhere}
 #artist{font-size:clamp(18px,1.55vw,28px);margin-top:10px}
 #bar{margin:clamp(18px,3vh,36px) 0 10px;height:6px}
 small{font-size:15px;font-variant-numeric:tabular-nums}
 main>section{grid-area:controls;width:100%;max-width:560px;justify-self:center}
 #play{width:clamp(68px,8vh,92px);height:clamp(68px,8vh,92px)}
 #up{grid-area:upcoming;align-self:start;border-top:1px solid #fff3;padding-top:18px;min-width:0}
 .thumb{width:clamp(54px,7vh,80px);height:clamp(54px,7vh,80px)}
 #upTitle{font-size:clamp(18px,1.4vw,25px)}
 nav{grid-area:tabs;justify-content:center;gap:4vw;padding-top:14px}
 nav button{flex:0 1 190px;flex-direction:row;font-size:16px;gap:12px}
 button:hover:enabled{filter:brightness(1.16);opacity:.84}
 dialog{width:min(90vw,600px)}
}
</style>
<div id="glow"></div>
<main>
<header><span class="row" style="gap:7px"><i data-i="wave"></i>ArtistRadio</span><span class="row"><button id="search" aria-label="Поиск"></button><button id="more" aria-label="Меню"></button></span></header>
<h1><span id="station">ArtistRadio</span><span id="live">ПОДКЛЮЧЕНИЕ</span></h1>
<div id="art"><i data-i="wave"></i></div>
<div id="details"><section><div class="clip"><h2 id="song">Прямой эфир</h2><p id="artist"></p></div><button id="heart" aria-label="Избранное"></button></section>
<div id="bar"><div id="fill"></div></div><small class="row"><span id="elapsed">0:00</span><span id="fade"></span><span id="left"></span></small></div>
<section><button id="output" aria-label="Аудиовыход"></button><button id="past" aria-label="История"></button><button id="play" aria-label="Слушать" disabled></button><button id="next" aria-label="Следующий трек в эфире" disabled></button><button id="queue" aria-label="Очередь"></button></section>
<button id="up"><span class="thumb"><i data-i="wave"></i></span><span class="clip"><small>Далее в эфире</small><b id="upTitle">Очередь пуста</b></span></button>
<nav><button class="active" id="air">Эфир</button><button id="stations">Станции</button><button id="library">Медиатека</button></nav>
</main>
<dialog id="panel"><section><h2 id="heading"></h2><button id="close" aria-label="Закрыть">✕</button></section><div id="list"></div></dialog>
<div id="msg" role="status"></div><audio id="audio" preload="none"></audio>
<script>
const $=id=>document.getElementById(id), audio=$('audio'), panel=$('panel')
const paths={
 wave:'M2 10v4M6 6v12M10 2v20M14 7v10M18 5v14M22 10v4',
 search:'M18 10a8 8 0 1 1-16 0 8 8 0 1 1 16 0M16 16l6 6',
 more:'M4 12h.2M12 12h.2M20 12h.2',
 heart:'M12 21 3 12C-3 4 7 0 12 7 17 0 27 4 21 12Z',
 output:'M4 16a10 10 0 1 1 16 0M7 13a6 6 0 1 1 10 0M12 14l-5 8h10Z',
 past:'M3 4v6h6M3 10a9 9 0 1 1 2 8M12 7v6l4 2',
 play:'M6 3l15 9-15 9Z',pause:'M6 4h4v16H6ZM15 4h4v16h-4Z',
 next:'M4 5l12 7-12 7ZM18 5h2v14h-2Z',queue:'M3 6h18M3 12h18M3 18h12',
 air:'M9 12a3 3 0 1 0 6 0 3 3 0 1 0-6 0M7 7q-4 5 0 10M17 7q4 5 0 10M4 4q-7 8 0 16M20 4q7 8 0 16',
 stations:'M3 3h7v7H3ZM14 3h7v7h-7ZM3 14h7v7H3ZM14 14h7v7h-7Z',
 library:'M2 9h20v12H2ZM4 6h16M6 3h12'}
function icon(k){return '<svg aria-hidden="true" viewBox="0 0 24 24"><path d="'+paths[k]+'" style="'+(['play','pause','next'].includes(k)?'fill:currentColor':k==='more'?'stroke-width:4':'')+'"/></svg>'}
document.querySelectorAll('i').forEach(e=>e.outerHTML=icon(e.dataset.i))
for(const k in paths)if($(k))$(k).insertAdjacentHTML('afterbegin',icon(k))
const token=location.hash.slice(1)||sessionStorage.arKey||localStorage.arSavedKey
if(token){sessionStorage.arKey=token;history.replaceState(null,'','/')}
let data={},favorites=JSON.parse(localStorage.arFav||'{}'),timer,stream,loading=false
function note(t){$('msg').textContent=t;clearTimeout(timer);timer=setTimeout(()=>$('msg').textContent='',4500)}
async function api(url,method='GET'){
 const r=await fetch(url,{method,headers:{Authorization:'Bearer '+token}})
 if(r.status===403){
  if(localStorage.arSavedKey===token)localStorage.removeItem('arSavedKey')
  if(sessionStorage.arKey===token)sessionStorage.removeItem('arKey')
 }
 if(!r.ok)throw Error(r.status===403?'Открой личную ссылку из окна плеера':r.status===409?'Эфир занят, повтори через пару секунд':'Нет данных ArtistRadio. Проверь запуск станции.')
 return r
}
async function art(box,id){
 if(box.dataset.key===String(id))return
 box.dataset.key=id
 const old=box.querySelector('img')
 if(old){old.style.opacity=0;setTimeout(()=>{URL.revokeObjectURL(old.src);old.remove()},1500)}
 if(!id)return
 try{
 const blob=await (await api('/cover?id='+id)).blob()
 const img=new Image();img.src=URL.createObjectURL(blob);img.style.opacity=0
 await img.decode()
 if(box.dataset.key!==String(id)){URL.revokeObjectURL(img.src);return}
 box.append(img);requestAnimationFrame(()=>requestAnimationFrame(()=>img.style.opacity=1))
 if(box.id==='art'){
 const ctx=document.createElement('canvas').getContext('2d')
 ctx.drawImage(img,0,0,1,1)
 const rgb=Array.from(ctx.getImageData(0,0,1,1).data.slice(0,3))
 $('glow').style.setProperty('--tone','rgb('+rgb.join(',')+')')
 }
 }catch{}
}
const clock=s=>Math.floor(s/60)+':'+String(Math.floor(s%60)).padStart(2,'0')
function render(d){
 const t=d.current||{},u=d.queue[0]||{},p=Math.max(0,d.position||0),n=t.duration||0
 stream='http://'+location.hostname+d.stream
 $('station').textContent=d.station||'ArtistRadio'
 $('live').textContent=d.live?'В ЭФИРЕ':(d.current?'НЕТ ОБНОВЛЕНИЙ':'ПОДКЛЮЧЕНИЕ')
 $('song').textContent=t.title||'Прямой эфир'
 $('artist').textContent=t.artist||''
 $('heart').disabled=!t.id
 $('heart').classList.toggle('active',!!favorites[t.id])
 $('elapsed').textContent=clock(p);$('left').textContent=n?'−'+clock(Math.max(0,n-p)):''
 $('fill').style.width=(n?Math.min(100,p/n*100):0)+'%'
 $('fade').textContent=d.fade?'Crossfade':''
 $('upTitle').textContent=u.title||'Очередь пуста'
 $('play').disabled=false;$('next').disabled=!d.live||d.fade
 art($('art'),t.id);art(document.querySelector('.thumb'),u.id)
 if(t.id!==data.current?.id && 'mediaSession' in navigator && window.MediaMetadata)
 navigator.mediaSession.metadata=new MediaMetadata({title:t.title||'ArtistRadio',artist:t.artist||'',album:t.album||''})
 data=d
}
async function poll(){
 if(loading||document.hidden)return
 loading=true
 try{render(await (await api('/status')).json())}
 catch(e){$('live').textContent='НЕТ СВЯЗИ';$('next').disabled=true;if(!data.error)note(e.message);data.error=true}
 finally{loading=false}
}
function playing(on){$('play').innerHTML=icon(on?'pause':'play');$('play').ariaLabel=on?'Пауза на телефоне':'Слушать'}
audio.onplaying=()=>playing(true);audio.onpause=()=>playing(false)
audio.onerror=()=>{playing(false);note('Поток недоступен. Проверь Icecast.')}
$('play').onclick=()=>{
 if(!audio.paused){audio.pause();return}
 audio.src=stream
 audio.play().catch(()=>note('Не удалось запустить поток'))
}
$('next').onclick=async()=>{
 if(!confirm('Переключить трек для всех слушателей?'))return
 try{await api('/next','POST');note('Команда отправлена')}catch(e){note(e.message)}
}
$('output').onclick=()=>audio.webkitShowPlaybackTargetPicker?audio.webkitShowPlaybackTargetPicker():note('Выбери аудиовыход на устройстве')
$('heart').onclick=()=>{
 const t=data.current
 if(favorites[t.id])delete favorites[t.id];else favorites[t.id]=t
 localStorage.arFav=JSON.stringify(favorites);render(data)
}
function show(title){
 $('heading').textContent=title;$('list').replaceChildren();panel.showModal()
}
function items(rows,box=$('list')){
 box.replaceChildren()
 if(!rows.length)box.textContent='Пока пусто'
 for(const t of rows){
 const div=document.createElement('div'),line=document.createElement('p')
 div.className='item';div.textContent=t.title;line.textContent=[t.artist,t.album].filter(Boolean).join(' · ')
 div.append(line);box.append(div)
 }
}
$('close').onclick=()=>panel.close()
$('queue').onclick=$('up').onclick=()=>{show('Очередь');items(data.queue||[])}
$('past').onclick=async()=>{
 show('История')
 try{const rows=await(await api('/history')).json();if($('heading').textContent==='История')items(rows)}
 catch(e){$('list').textContent=e.message}
}
$('more').onclick=()=>{
 show('Избранное');items(Object.values(favorites))
 if(!data.live||!token)return
 const save=document.createElement('button')
 const refresh=()=>save.textContent=localStorage.arSavedKey===token?'Забыть доступ на этом устройстве':'Запомнить доступ на этом устройстве'
 save.className='active'
 save.onclick=()=>{
  if(localStorage.arSavedKey===token)localStorage.removeItem('arSavedKey')
  else localStorage.arSavedKey=token
  refresh()
 }
 refresh();$('list').prepend(save)
}
$('air').onclick=()=>{poll();note('Эфир обновляется автоматически')}
$('stations').onclick=()=>{show('Станции');items([{title:data.station||'ArtistRadio',artist:'Текущая станция · выбор на ПК'}])}
$('library').onclick=$('search').onclick=()=>{
 show('Медиатека')
 const input=document.createElement('input'),box=document.createElement('div')
 input.placeholder='Исполнитель, альбом или трек';$('list').append(input,box)
 let delay,seq=0
 input.oninput=()=>{
 clearTimeout(delay);const current=++seq
 delay=setTimeout(async()=>{
 try{const rows=await(await api('/library?q='+encodeURIComponent(input.value))).json()
 if(seq===current)items(rows,box)}catch(e){box.textContent=e.message}
 },220)}
 input.oninput();input.focus()
}
$('heart').disabled=true
poll();setInterval(poll,900);document.addEventListener('visibilitychange',poll)
</script></html>
'''
