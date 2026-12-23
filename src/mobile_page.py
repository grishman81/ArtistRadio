PAGE = r'''<!doctype html>
<html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="ArtistRadio">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="theme-color" content="#211723">
<link rel="manifest" href="/manifest.webmanifest">
<link rel="apple-touch-icon" sizes="180x180" href="/icon-180.png">
<link rel="icon" type="image/png" href="/icon-192.png">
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
#live{display:block;font-size:11px;letter-spacing:2px;margin-top:7px;padding-left:14px}
#live:before{content:'';display:inline-block;width:8px;height:8px;margin-right:8px;border-radius:50%;background:#a99ba5;vertical-align:1px}
#live.onair:before{background:var(--accent);animation:onair-pulse 1.65s ease-out infinite}
@keyframes onair-pulse{0%{box-shadow:0 0 0 0 #ff7768a0}80%,100%{box-shadow:0 0 0 7px #ff776800}}
@media(prefers-reduced-motion:reduce){#live.onair:before{animation:none}}
#art,.thumb{position:relative;overflow:hidden;background:linear-gradient(150deg,#6e3c67,#ff9b78 55%,#381835);border-radius:16px;display:grid;place-items:center}
#art{width:min(100%,max(235px,100svh - 430px));aspect-ratio:1;margin:0 auto;box-shadow:0 12px 30px #0004}
#art svg{width:40%;height:40%;opacity:.8}
img{position:absolute;width:100%;height:100%;object-fit:cover;inset:0;transition:opacity 1.4s}
h2{font-size:clamp(22px,6vw,29px);letter-spacing:-.7px}
p{margin-top:4px;color:#eddee7}
.clip,h1,h2,p,b{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0}
#details>section>.clip{flex:1;min-width:0}
#heart{flex-shrink:0}
#song{white-space:normal;overflow:visible;text-overflow:clip;overflow-wrap:anywhere;line-height:1.13}
#album{font-size:clamp(13px,3.8vw,15px);color:#e0d1db;margin-top:5px;white-space:normal;overflow-wrap:anywhere}
#album:empty{display:none}
#album:not(:empty):before,#artist:not(:empty):before{font-size:clamp(11.05px,3.23vw,12.75px);font-weight:600;color:#ffad9f;letter-spacing:.02em}
@media(min-width:900px) and (min-height:540px){#album:not(:empty):before,#artist:not(:empty):before{font-size:clamp(12.75px,1.02vw,17.85px)}}
#album:not(:empty):before{content:'Альбом: '}
#artist:not(:empty):before{content:'Исполнитель: '}
#bar{position:relative;height:4px;background:#ffffff42;border-radius:4px;margin:16px 0 6px}
#fill{position:relative;height:100%;max-width:100%;border-radius:4px;background:var(--accent);transition:width .25s linear}
#bar.seekable #fill:after{content:'';position:absolute;right:-5px;top:50%;transform:translateY(-50%);width:10px;height:10px;border-radius:50%;background:var(--accent)}
#bar.drafting #fill{transition:none}
#bar:focus-within{outline:2px solid #fff9;outline-offset:7px}
#seek{position:absolute;inset:auto 0;top:50%;transform:translateY(-50%);height:32px;width:100%;margin:0;padding:0;opacity:0;cursor:pointer;touch-action:none}
#seek:disabled{pointer-events:none}
body:not([data-role="admin"]) #seek,body[data-channel="mix"] #seek{display:none}
small{font-size:13px;color:#dbced7}
.timeline{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:7px}
#left{text-align:right}
.qualityControls{display:flex;align-items:center;justify-content:center;gap:6px;min-width:0}
#fade:empty{display:none}
#fade{font-size:11px;color:#e3c9c4}
.qualityWrap{position:relative;display:flex;justify-content:center}
#quality{min-width:84px;min-height:34px;padding:4px 11px;font-size:12px;font-weight:650;letter-spacing:.1px;border:1px solid #fff3;border-radius:20px;background:#ffffff0b;white-space:nowrap}
#quality:hover,#quality[aria-expanded=true]{background:#ffffff1a}
#qualityMenu{position:absolute;bottom:calc(100% + 8px);right:0;z-index:5;min-width:126px;padding:5px;border-radius:16px;border:1px solid #fff3;background:#251b29;box-shadow:0 10px 24px #0006}
#qualityMenu button{width:100%;font-size:14px;min-height:44px;border-radius:10px;padding-inline:12px;white-space:nowrap}
#qualityMenu button:hover,#qualityMenu button:focus-visible{background:#ffffff17}
#qualityMenu[hidden],#qualityMenu button[hidden]{display:none}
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
 #art{grid-area:cover;width:min(80%,56vh);border-radius:24px;
 box-shadow:0 24px 70px #0006;align-self:center}
 #details{grid-area:details;min-width:0}
 #song{font-size:clamp(32px,3vw,56px)}
 #artist{font-size:clamp(18px,1.55vw,28px);margin-top:10px}
 #album{font-size:clamp(15px,1.2vw,21px);margin-top:7px}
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
#panel.directory{width:min(96vw,1020px);max-height:90svh;padding:0 20px 20px;background:#1a141e}
.directory>section{padding:16px 0 8px}
.directory input{background:#ffffff10;color:white;border:1px solid #ffffff26;border-radius:14px}
.directory input::placeholder{color:#d8cdd5}
.directory .finder{position:sticky;top:0;background:#1a141e;z-index:2;padding:0 0 10px}
.stationFilter{width:100%;margin:8px 0;color:#fff;background:#302733;border:1px solid #fff3;border-radius:12px;padding:10px;font:inherit}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(150px,43%),1fr));gap:20px 14px}
.card{position:relative;display:block;min-width:0;text-align:left;border-radius:16px;align-self:start}
.portrait{display:grid;place-items:center;position:relative;overflow:hidden;border-radius:15px;
 aspect-ratio:1;background:linear-gradient(145deg,hsl(var(--h) 47% 47%),hsl(var(--h) 36% 16%));font-size:36px;font-weight:700}
.card b{font-size:16px;margin:9px 0 3px}
.card small{display:block;color:#cebfcb}
.card[aria-current=true] .portrait{outline:3px solid var(--accent);outline-offset:2px}
.card[aria-current=true] b{color:var(--accent)}
.badge{position:absolute;top:9px;left:8px;z-index:1;font-size:10px;font-weight:bold;letter-spacing:1px;
 padding:6px 9px;border-radius:14px;background:#261121eb;color:#ffb6ab}
.badge:empty{display:none}
.mixPortrait{color:#fff3e9;background:radial-gradient(circle at 50% 47%,#fc9e7654 0%,transparent 42%),radial-gradient(ellipse at 12% 8%,#a44865 0%,transparent 70%),linear-gradient(145deg,#50243f,#241625 85%)}
.mixPortrait svg{width:53%;height:53%;stroke-width:1.55;filter:drop-shadow(0 0 15px #ff886d99)}
.mixPortrait:after{content:'';position:absolute;inset:12%;border:1px solid #ffc8a92a;border-radius:50%;pointer-events:none}
.mixCard .badge.mixLive:before{content:'';display:inline-block;width:7px;height:7px;border-radius:50%;background:#ff7768;margin-right:6px;vertical-align:1px;animation:onair-pulse 1.65s ease-out infinite}
@media(prefers-reduced-motion:reduce){.mixCard .badge.mixLive:before{animation:none}}
.pager{display:flex;align-items:center;justify-content:space-between;margin-top:18px;border-top:1px solid #fff2;padding-top:10px}
.pager button{color:var(--accent);padding:0 6px}
@media(max-width:500px){#panel.directory{padding-inline:15px}.cards{grid-template-columns:repeat(2,minmax(0,1fr))}}
.trail{display:flex;align-items:center;gap:12px;min-width:0}
.trail button,.songActions button{color:var(--accent);font-weight:600;white-space:nowrap}
.trail b{font-size:18px;margin:0}
.songRow{display:flex;align-items:center;gap:14px;padding:12px 0;border-bottom:1px solid #fff2}
.songRow .details{flex:1;min-width:0}
.songRow b,.songRow small{display:block;white-space:normal;overflow-wrap:anywhere}
.songRow small{margin-top:5px;color:#cebfcb}
.songRow time{font-variant-numeric:tabular-nums;color:#e3dbe2;font-size:14px}
.songActions{display:flex;gap:10px}
.songActions button{padding:0 12px;border-radius:12px;font-size:14px;background:#ff796817}
.songActions button:last-child{color:#f1e7ef;background:#ffffff0e}
.songRow .thumb{width:58px;height:58px;border-radius:10px}
.catalogStatus{color:#ffd2c9;display:block;padding-bottom:4px}
@media(max-width:680px){
 .songRow{flex-wrap:wrap;gap:8px 12px}
 .songActions{width:100%}.songActions button{flex:1;padding:0 5px}
 .songRow .thumb{width:44px;height:44px}
}
.qrow,.qhead{display:flex;align-items:center;gap:4px;padding:10px 0;border-bottom:1px solid #fff2}
.qrow .clip,.qhead small{flex:1}
.qrow button{min-width:34px;font-size:19px}
.qrow small{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.handle{touch-action:none;cursor:grab;user-select:none;-webkit-user-select:none;-webkit-touch-callout:none}
.qrow.moving{background:#ff77682b}
.qrow.drop{outline:2px solid var(--accent);border-radius:8px}
.songRow.onair,.songRow.onair b{color:#69e8ad}
.onair .details:before{content:'● В ЭФИРЕ';font-size:11px;letter-spacing:1px}
.folderRow{width:100%;display:flex;align-items:center;gap:12px;padding:14px 3px;text-align:left;border-bottom:1px solid #fff2}
.folderRow b{flex:1;min-width:0;white-space:normal;overflow-wrap:anywhere}
.folderGlyph{font-size:25px;flex-shrink:0}
.pathLine{display:block;color:#cebfcb;font-size:13px;overflow-wrap:anywhere;width:100%}
.trail{flex-wrap:wrap}
.trail b{max-width:100%}
.albumAdd{width:100%;border-radius:12px;background:#ff776817;margin:4px 0 12px}
body:not([data-role="admin"]) :is(#heart,#next,#queue,#up,#past,#repeat,#stations,.albumAdd,.songActions button.playNow),
body:not([data-role]) :is(#library,#search,#more),body[data-role="guest"] :is(#library,#search){display:none}
body[data-channel="mix"] :is(#heart,#next,#queue,#up,#past,#repeat,#stations,#library,#search){display:none}
body[data-station-picker="true"] #stations{display:flex}
body:not([data-role="admin"]) main>section{justify-content:center;gap:0}
main>section{display:grid;grid-template-columns:1fr 1fr 1fr 1fr 1fr;justify-items:center;gap:0}
main>section #repeat{grid-column:1;color:var(--accent)}
main>section #repeat[data-mode="off"]{color:#fff8}
main>section #past{grid-column:2}
main>section #play{grid-column:3}
main>section #next{grid-column:4}
main>section #queue{grid-column:5}
body:not([data-role="admin"]) main>section{gap:0}
nav{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr);gap:0;align-items:center}
nav>button,nav .qualityWrap{width:100%;min-width:0;margin:0;justify-content:center}
nav #quality{width:100%;min-width:0;min-height:44px;padding:0;flex:none;flex-direction:column;gap:5px;font:inherit;font-size:12px;font-weight:400;border:0;border-radius:0;background:none}
nav #quality:hover,nav #quality[aria-expanded=true]{background:none;color:var(--accent)}
nav #qualityMenu button{flex:none;flex-direction:row;justify-content:space-between}
#qualityMenu button[aria-pressed=true]:after{content:'✓';color:var(--accent)}

#qualityMenu:not([hidden]){animation:quality-in .18s ease-out}
@keyframes quality-in{from{opacity:0;transform:translateY(7px)}to{opacity:1;transform:translateY(0)}}
#glow:after{content:'';position:absolute;inset:0;background:radial-gradient(ellipse at 20% 65%,var(--tone,#b36165),transparent 65%);opacity:0;pointer-events:none}
body.playing #glow:after{animation:ambient-breathe 12s ease-in-out infinite alternate}
@keyframes ambient-breathe{from{opacity:.04}to{opacity:.22}}
#art{transform-origin:50% 50%;animation:cover-breathe 12s ease-in-out infinite;animation-play-state:paused}
body.playing #art{animation-play-state:running}
@keyframes cover-breathe{0%,100%{transform:scale(1)}50%{transform:scale(1.027)}}
#live{min-height:24px;line-height:24px}
#eq{display:none;align-items:center;gap:3px;height:24px;margin-left:10px;vertical-align:middle}
body.playing #live.onair #eq{display:inline-flex}
#eq span{display:block;width:3.5px;height:24px;border-radius:2px;background:var(--accent);transform:scaleY(.10);transition:transform .19s ease-out}
@media(min-width:900px) and (min-height:540px){#eq span{width:4px;height:26px}}
@media(prefers-reduced-motion:reduce){body.playing #glow:after,#art,#qualityMenu:not([hidden]){animation:none}#eq span{transition:none}}
@media(min-width:900px) and (min-height:540px){nav{width:min(100%,900px);justify-self:center;gap:0}nav #quality{flex-direction:row;font-size:16px;gap:12px}}

#login{width:min(92vw,440px);padding:28px;max-height:90svh;overflow:auto}
#login h2{white-space:normal;margin:0 0 12px}
#login p{white-space:normal;line-height:1.45;color:#d9cbd5}
#login label{display:block;color:#ffad9f;font-size:13px;font-weight:600;margin-top:22px}
#login input{background:#ffffff10;color:white;border:1px solid #ffffff26;min-height:48px;margin:8px 0 16px}
#login button{background:var(--accent);color:#211723;font-weight:700;width:100%;border-radius:14px;min-height:48px}
#loginError{min-height:1.4em;font-size:13px;color:#ffad9f!important;margin:12px 0 0;overflow-wrap:anywhere}
</style>
<div id="glow"></div>
<main>
<header><span class="row" style="gap:7px"><i data-i="wave"></i>ArtistRadio</span><span class="row"><button id="search" aria-label="Поиск"></button><button id="more" aria-label="Меню"></button></span></header>
<h1><span id="station">ArtistRadio</span><span id="live"><span id="liveText">ПОДКЛЮЧЕНИЕ</span><span id="eq" aria-label="Спектр звука"><span title="20 Hz"></span><span title="60 Hz"></span><span title="125 Hz"></span><span title="1 kHz"></span><span title="4 kHz"></span><span title="8 kHz"></span><span title="16 kHz"></span></span></span></h1>
<div id="art"><i data-i="wave"></i></div>
<div id="details"><section><div class="clip"><h2 id="song">Прямой эфир</h2><p id="artist"></p><p id="album"></p></div><button id="heart" aria-label="Избранное"></button></section>
<div id="bar"><div id="fill"></div><input id="seek" type="range" min="0" max="0" step="0.1" value="0" disabled aria-label="Перемотка эфира для всех слушателей"></div><div class="timeline"><small id="elapsed">0:00</small><div class="qualityControls"><small id="fade"></small></div><small id="left"></small></div></div>
<section><button id="repeat" aria-label="Повтор станции" disabled></button><button id="past" aria-label="История"></button><button id="play" aria-label="Слушать" disabled></button><button id="next" aria-label="Следующий трек в эфире" disabled></button><button id="queue" aria-label="Очередь"></button></section>
<button id="up"><span class="thumb"><i data-i="wave"></i></span><span class="clip"><small>Далее в эфире</small><b id="upTitle">Очередь пуста</b></span></button>
<nav><button class="active" id="air">Эфир</button><button id="stations">Станции</button><button id="library">Медиатека</button><div class="qualityWrap" id="qualityWrap"><button id="quality" aria-label="Качество звука" aria-expanded="false" aria-controls="qualityMenu">320 kb/s</button><div id="qualityMenu" role="group" aria-label="Выбрать качество звука" hidden><button id="quality128">128 kb/s</button><button id="quality192">192 kb/s</button><button id="quality320">320 kb/s</button><button id="bufferToggle" aria-pressed="false">Буфер 15 с</button></div></div></nav>
</main>
<dialog id="panel"><section><h2 id="heading"></h2><button id="close" aria-label="Закрыть">✕</button></section><div id="list"></div></dialog>
<dialog id="login" aria-labelledby="loginTitle">
<form id="loginForm">
<h2 id="loginTitle">Вход в ArtistRadio</h2>
<p>Вставь личную ссылку, которую выдала студия, или ключ доступа. На этом устройстве вход сохранится.</p>
<label for="loginKey">Личная ссылка или ключ доступа</label>
<input id="loginKey" type="password" autocomplete="off" autocapitalize="off" spellcheck="false" required maxlength="2048" placeholder="Вставь сюда" />
<button id="loginSubmit" type="submit">Войти и запомнить</button>
<p id="loginError" role="alert"></p>
</form>
</dialog>
<div id="msg" role="status"></div><audio id="audio" preload="none"></audio>
<script>
const $=id=>document.getElementById(id), audio=$('audio'), panel=$('panel')
const paths={
 wave:'M2 10v4M6 6v12M10 2v20M14 7v10M18 5v14M22 10v4',
 search:'M18 10a8 8 0 1 1-16 0 8 8 0 1 1 16 0M16 16l6 6',
 more:'M4 12h.2M12 12h.2M20 12h.2',
 heart:'M12 21 3 12C-3 4 7 0 12 7 17 0 27 4 21 12Z',
 repeat:'M17 2l4 4-4 4M3 11V8a2 2 0 0 1 2-2h16M7 22l-4-4 4-4M21 13v3a2 2 0 0 1-2 2H3',
 repeatOne:'M17 2l4 4-4 4M3 11V8a2 2 0 0 1 2-2h16M7 22l-4-4 4-4M21 13v3a2 2 0 0 1-2 2H3M11 11l1-1v5',
 past:'M3 4v6h6M3 10a9 9 0 1 1 2 8M12 7v6l4 2',
 play:'M6 3l15 9-15 9Z',pause:'M6 4h4v16H6ZM14 4h4v16h-4Z',
 next:'M4 5l12 7-12 7ZM18 5h2v14h-2Z',queue:'M3 6h18M3 12h18M3 18h12',
 air:'M9 12a3 3 0 1 0 6 0 3 3 0 1 0-6 0M7 7q-4 5 0 10M17 7q4 5 0 10M4 4q-7 8 0 16M20 4q7 8 0 16',
 stations:'M3 3h7v7H3ZM14 3h7v7h-7ZM3 14h7v7H3ZM14 14h7v7h-7Z',
 library:'M2 9h20v12H2ZM4 6h16M6 3h12'}
function icon(k){return '<svg aria-hidden="true" viewBox="0 0 24 24"><path d="'+paths[k]+'" style="'+(['play','pause','next'].includes(k)?'fill:currentColor':k==='more'?'stroke-width:4':'')+'"/></svg>'}
document.querySelectorAll('i').forEach(e=>e.outerHTML=icon(e.dataset.i))
for(const k in paths)if($(k))$(k).insertAdjacentHTML('afterbegin',icon(k))
window.addEventListener('hashchange',()=>{if(location.hash)location.reload()})
const localAddress=/^(localhost|127\.|10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)/.test(location.hostname)&&/^[\d.]+$|^localhost$/.test(location.hostname)
if(location.protocol!=='https:'&&!localAddress){
 $('liveText').textContent='ОТКРОЙ ССЫЛКУ HTTPS'
 throw Error('HTTPS required')
}
const query=new URLSearchParams(location.search)
function readStorage(storage,key){try{return storage[key]||''}catch{return ''}}
function writeStorage(storage,key,value){try{if(value)storage[key]=value;else storage.removeItem(key)}catch{}}
const standalone=!!navigator.standalone || !!window.matchMedia?.('(display-mode: standalone)').matches
const savedScope=readStorage(localStorage,'arScope')
let channel=query.get('channel')==='mix'||(!location.hash&&!query.has('channel')&&savedScope==='mix')?'mix':'main'
let authScope=channel==='mix'&&query.get('from')!=='main'?'mix':'main'
function keysFor(scope){return scope==='mix'?['arMixKey','arMixSavedKey']:['arKey','arSavedKey']}
let [sessionKey,savedKey]=keysFor(authScope)
let token=location.hash.slice(1)||readStorage(sessionStorage,sessionKey)||readStorage(localStorage,savedKey)
let rememberPending=!!token&&(standalone||readStorage(localStorage,savedKey)===token)
let loginShown=false
function channelPath(){return channel==='mix'?'/?channel=mix'+(authScope==='main'?'&from=main':''):'/'}
document.body.dataset.channel=channel
if(token){writeStorage(sessionStorage,sessionKey,token);history.replaceState(null,'',channelPath())}

async function saveSession(key,scope,targetChannel){
 const headers={'X-ArtistRadio':key,'X-ArtistRadio-Scope':scope}
 const response=await fetch('/auth/session',{method:'POST',headers,cache:'no-store',redirect:'error',credentials:'same-origin'})
 if(response.status===403){const error=Error('Неверный ключ доступа. Скопируй новую личную ссылку из студии.');error.invalidKey=true;throw error}
 if(!response.ok)throw Error('Не удалось сохранить вход. Проверь подключение.')
 const check=await fetch('/status'+(targetChannel==='mix'?'?channel=mix':''),{
  headers:{'X-ArtistRadio-Scope':scope},cache:'no-store',redirect:'error',credentials:'same-origin'})
 if(!check.ok)throw Error('Не удалось сохранить вход. Разреши cookie и попробуй снова.')
}
function clearKeys(scope){
 const [session,saved]=keysFor(scope)
 writeStorage(sessionStorage,session,'');writeStorage(localStorage,saved,'')
}
function rememberScope(scope){writeStorage(localStorage,'arScope',scope)}
async function rememberAccess(){
 if(!token)return
 const key=token,scope=authScope,target=channel
 await saveSession(key,scope,target)
 if(token===key&&authScope===scope){
  clearKeys(scope);rememberScope(scope);token=''
 }
}
function parseInvitation(value){
 const input=value.trim()
 if(/^[A-Za-z0-9_-]{1,256}$/.test(input))return {key:input,scope:authScope,target:channel,bare:true}
 const url=new URL(input)
 if(!['http:','https:'].includes(url.protocol)||url.username||url.password)
  throw Error('Вставь личную ссылку ArtistRadio или ключ доступа.')
 // Only the fragment is read. No request is ever sent to the pasted host.
 const key=url.hash.slice(1)
 if(!/^[A-Za-z0-9_-]{1,256}$/.test(key))
  throw Error('В ссылке нет ключа доступа. Скопируй полную ссылку из студии.')
 const target=url.searchParams.get('channel')==='mix'?'mix':'main'
 const scope=target==='mix'&&url.searchParams.get('from')!=='main'?'mix':'main'
 return {key,scope,target}
}
function showLogin(){
 if(loginShown)return
 loginShown=true
 if(panel.open)panel.close()
 resetAudio()
 anchor=null;stream=null;data={};favorites={};favVersion=''
 delete document.body.dataset.role;delete document.body.dataset.stationPicker
 $('play').disabled=true;offline()
 $('liveText').textContent='ТРЕБУЕТСЯ ВХОД'
 $('station').textContent='ArtistRadio';$('song').textContent='Прямой эфир'
 $('artist').textContent='';$('album').textContent=''
 for(const box of [$('art'),document.querySelector('.thumb')]){
  box.dataset.key='';for(const img of box.querySelectorAll('img'))img.remove()
 }
 try{navigator.mediaSession.metadata=null}catch{}
 $('login').showModal()
}
$('login').addEventListener('cancel',e=>e.preventDefault())
$('loginForm').onsubmit=async e=>{
 e.preventDefault()
 const button=$('loginSubmit'),error=$('loginError')
 button.disabled=true;error.textContent=''
 try{
  const invitation=parseInvitation($('loginKey').value)
  let {key,scope,target}=invitation
  try{await saveSession(key,scope,target)}
  catch(e){
   if(!invitation.bare||!e.invalidKey)throw e
   scope=scope==='mix'?'main':'mix';target=scope
   await saveSession(key,scope,target)
  }
  clearKeys(scope);rememberScope(scope)
  $('loginKey').value=''
  channel=target;authScope=scope
  location.replace(channelPath())
 }catch(e){error.textContent=e.message||'Не удалось войти. Проверь ссылку.'}
 finally{button.disabled=false}
}
async function logout(){
 loginShown=true
 if(activePoll)activePoll.abort()
 activePoll=null
 resetAudio()
 try{
  const response=await fetch('/auth/logout',{method:'POST',headers:{'X-ArtistRadio-Scope':authScope},cache:'no-store',redirect:'error',credentials:'same-origin'})
  if(!response.ok)throw Error('Не удалось выйти. Проверь подключение.')
  clearKeys('main');clearKeys('mix');writeStorage(localStorage,'arScope','')
  location.replace('/')
 }catch(e){loginShown=false;reconnect();throw e}
}
let data={},favorites={},favVersion='',favBusy=false,timer,stream,activePoll=null,anchor=null
let seekDraft=null,seekGesture=null,seekSending=false
let repeatSending=false,spectrumRequest=null,spectrumRetryAt=0
const qualityOptions=['320','192','128']
let quality='320',playAttempt=0
const nativeHLS=!!(audio.canPlayType?.('application/vnd.apple.mpegurl')||audio.canPlayType?.('application/x-mpegURL'))
const mseMP3=!!window.MediaSource?.isTypeSupported?.('audio/mpeg')
const canBuffer=nativeHLS||mseMP3
let bufferWanted=canBuffer&&readStorage(localStorage,'arBuffer')!=='off'
let buffered=null
const listenerId=()=>Array.from(crypto.getRandomValues(new Uint8Array(12)),n=>n.toString(16).padStart(2,'0')).join('')
function updateBufferButton(){
 const b=$('bufferToggle');b.hidden=!canBuffer
 b.setAttribute('aria-pressed',String(bufferWanted))
}
function bufferedAhead(){
 if(!buffered||!audio.buffered)return 0
 for(let i=0;i<audio.buffered.length;i++){
  if(audio.buffered.start(i)<=audio.currentTime+.1&&audio.buffered.end(i)>=audio.currentTime)
   return Math.max(0,audio.buffered.end(i)-audio.currentTime)
 }
 return 0
}
function delaySeconds(){
 if(!buffered||!Number.isFinite(audio.currentTime))return 0
 if(buffered.native){
  // Safari's HLS date mapping is available on implementations exposing
  // getStartDate; otherwise estimate from the playable live window.
  try{
   const date=audio.getStartDate?.()
   if(date&&Number.isFinite(date.getTime())){
    return Math.max(0,Math.min(60,Date.now()/1000-date.getTime()/1000-audio.currentTime))
   }
  }catch{}
  const range=audio.seekable
  if(range?.length)return Math.max(0,Math.min(60,range.end(range.length-1)-audio.currentTime+1.5))
  return 18
 }
 if(buffered.base==null)return 18
 return Math.max(0,Math.min(60,buffered.serverNow+(performance.now()-buffered.localNow)/1000-buffered.base-audio.currentTime))
}
function delayed(url){
 const delay=delaySeconds()
 return delay>0?url+(url.includes('?')?'&':'?')+'delay='+delay.toFixed(2):url
}
function bufferUrl(ctx,mode,extra=''){
 const base=ctx.stream+(mode==='hls'?'/buffer.m3u8':mode==='packed'?'/buffer.mp3':'')
 return base+'?quality='+ctx.rate+'&buffer='+mode+'&client='+ctx.client+extra
}
function disposeBuffer(){
 const ctx=buffered
 buffered=null
 if(!ctx)return
 ctx.abort.abort()
 clearTimeout(ctx.timer)
 if(ctx.objectURL)URL.revokeObjectURL(ctx.objectURL)
}
function bufferFailure(ctx){
 if(buffered!==ctx)return
 // A browser that cannot decode the buffered transport can still use
 // the original MP3 stream. Never switch modes during a network outage.
 disposeBuffer()
 resetAudio()
 playLive(true)
 note('Буфер недоступен в этом браузере · прямой эфир')
}
async function bufferFetch(ctx,url,decode){
 const request=new AbortController(),abort=()=>request.abort()
 ctx.abort.signal.addEventListener('abort',abort,{once:true})
 const timer=setTimeout(abort,10000)
 try{
  const response=await fetch(url,{credentials:'same-origin',cache:'no-store',signal:request.signal})
  if(!response.ok)throw Error('buffer temporarily unavailable')
  return await response[decode]()
 }finally{clearTimeout(timer);ctx.abort.signal.removeEventListener('abort',abort)}
}
function appendSegment(sb,bytes,ctx){
 return new Promise((resolve,reject)=>{
  const finish=err=>{
   sb.removeEventListener('updateend',done);sb.removeEventListener('error',fail)
   ctx.abort.signal.removeEventListener('abort',fail)
   err?reject(err):resolve()
  }
  const done=()=>finish(),fail=()=>finish(Error('MP3 append failed'))
  sb.addEventListener('updateend',done,{once:true});sb.addEventListener('error',fail,{once:true})
  ctx.abort.signal.addEventListener('abort',fail,{once:true})
  try{sb.appendBuffer(bytes)}catch(e){finish(e)}
 })
}
async function fillBuffer(ctx){
 if(buffered!==ctx||ctx.busy)return
 ctx.busy=true
 try{
  if(ctx.sb.updating||ctx.primed&&bufferedAhead()>=18)return
  const index=await bufferFetch(ctx,bufferUrl(ctx,'index'),'json')
  if(buffered!==ctx||!index.segments.length)return
  ctx.serverNow=index.now;ctx.localNow=performance.now()
  if(ctx.gen&&ctx.gen!==index.gen){
   // A restarted encoder has a new timeline. Restart media only, not radio.
   resetAudio();playLive();return
  }
  ctx.gen=index.gen
  if(ctx.next==null){
   const initial=index.segments.slice(-7)
   ctx.next=initial[0].seq;ctx.base=initial[0].stamp
  }
  if(ctx.next<index.segments[0].seq){resetAudio();playLive();return}
  for(const seg of index.segments){
   if(seg.seq<ctx.next)continue
   if(buffered!==ctx||bufferedAhead()>=21)break
   const bytes=await bufferFetch(ctx,bufferUrl(ctx,'segment','&gen='+ctx.gen+'&seq='+seg.seq),'arrayBuffer')
   if(buffered!==ctx)return
   try{await appendSegment(ctx.sb,bytes,ctx)}catch(e){bufferFailure(ctx);return}
   ctx.next=seg.seq+1
  }
  if(ctx.sb.buffered.length&&audio.currentTime>45&&!ctx.sb.updating){
   ctx.sb.remove(0,audio.currentTime-15)
  }
  if(bufferedAhead()>=15&&!ctx.primed){
   ctx.primed=true
   // The media element was started in the click gesture; it may already
   // have begun playing as bytes arrived. Keep a full reserve before release.
   audio.muted=false
   audio.play().catch(()=>{note('Нажми ▶ для продолжения')})
  }
 }catch{}finally{
  ctx.busy=false
  if(buffered===ctx)ctx.timer=setTimeout(()=>fillBuffer(ctx),ctx.primed?750:350)
 }
}
function startBuffered(){
 const ctx={native:nativeHLS,stream,rate:quality,client:listenerId(),
            abort:new AbortController(),base:null,primed:false}
 buffered=ctx
 if(ctx.native){
  audio.src=bufferUrl(ctx,'hls')
 }else{
  const ms=new window.MediaSource()
  ctx.objectURL=URL.createObjectURL(ms)
  ms.addEventListener('sourceopen',()=>{
   if(buffered!==ctx)return
   try{ctx.sb=ms.addSourceBuffer('audio/mpeg');ctx.sb.mode='sequence';fillBuffer(ctx)}
   catch{bufferFailure(ctx)}
  },{once:true})
  audio.src=ctx.objectURL
  audio.muted=true
 }
}
updateBufferButton()
$('bufferToggle').onclick=()=>{
 if(!canBuffer)return
 bufferWanted=!bufferWanted
 writeStorage(localStorage,'arBuffer',bufferWanted?'on':'off')
 updateBufferButton();openQuality(false)
 if(buffered||!audio.paused&&!audio.ended){resetAudio();playLive()}
 note(bufferWanted?'Буфер 15 с · звук с задержкой':'Прямой эфир · без буфера')
}

try{if(qualityOptions.includes(localStorage.arQuality))quality=localStorage.arQuality}catch{}
function displayQuality(){
 $('quality').innerHTML='<svg aria-hidden="true" viewBox="0 0 24 24"><path d="M3 6h7m4 0h7M3 12h12m4 0h2M3 18h3m4 0h11"/><circle cx="12" cy="6" r="2"/><circle cx="17" cy="12" r="2"/><circle cx="8" cy="18" r="2"/></svg><span>Качество</span>'
 $('quality').setAttribute('aria-label','Качество звука: '+quality+' kb/s')
 for(const rate of qualityOptions){$('quality'+rate).hidden=false;$('quality'+rate).setAttribute('aria-pressed',String(rate===quality))}
}
function openQuality(open){
 $('qualityMenu').hidden=!open
 $('quality').setAttribute('aria-expanded',String(open))
}
function setQuality(rate){
 if(!qualityOptions.includes(rate))return
 openQuality(false)
 if(quality===rate)return
 const wasPlaying=!!buffered||!audio.paused&&!audio.ended&&!audio.error
 quality=rate
 try{localStorage.arQuality=rate}catch{}
 displayQuality()
 if(wasPlaying){resetAudio();playLive()}
}
displayQuality();openQuality(false)
$('quality').onclick=()=>openQuality($('qualityMenu').hidden)
for(const rate of qualityOptions)$('quality'+rate).onclick=()=>setQuality(rate)
document.addEventListener('click',e=>{if(!$('qualityWrap').contains(e.target))openQuality(false)})
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!$('qualityMenu').hidden){openQuality(false);$('quality').focus()}})
let fittedTitle='',fittedWidth=0
function fitSong(force=false){
 const el=$('song'),width=el.clientWidth
 if(!width||(!force&&fittedWidth===width&&fittedTitle===el.textContent))return
 fittedTitle=el.textContent;fittedWidth=width
 el.style.removeProperty('font-size')
 const base=parseFloat(getComputedStyle(el).fontSize)
 const minimum=Math.max(16,Math.min(24,base*.62))
 let size=base
 // Fit in two lines when possible. Exceptionally long names may occupy
 // more lines at the minimum readable size, but are never truncated.
 while(size>minimum&&el.scrollHeight>parseFloat(getComputedStyle(el).lineHeight)*2+2){
  size=Math.max(minimum,size-2)
  el.style.fontSize=size+'px'
 }
}
window.addEventListener('resize',()=>fitSong(true))
function seekEnabled(d){return channel==='main'&&d.role==='admin'&&d.live&&!d.pending&&!d.fade&&!d.error&&d.seekable&&!!d.seek_id&&Number.isFinite(d.current?.duration)&&d.current.duration>0}
function updateSeek(d){
 const enabled=!!seekEnabled(d)&&!seekSending
 if(seekDraft&&(!enabled||seekDraft.id!==d.seek_id))seekDraft=null
 $('seek').max=d.current?.duration||0
 $('seek').disabled=!enabled
 $('bar').classList.toggle('seekable',enabled)
 $('bar').classList.toggle('drafting',!!seekDraft)
}
function offline(){
 $('live').classList.remove('onair')
 $('seek').disabled=true;$('repeat').disabled=true
 stopSpectrum()
 $('bar').classList.remove('seekable','drafting')
 seekDraft=null
}
function note(t){$('msg').textContent=t;clearTimeout(timer);timer=setTimeout(()=>$('msg').textContent='',4500)}
async function api(url,method='GET',signal,requestChannel=channel){
 const target=requestChannel==='mix'?url+(url.includes('?')?'&':'?')+'channel=mix':url
 const r=await fetch(target,{method,signal,cache:'no-store',redirect:'error',credentials:'same-origin',
  headers:{'X-ArtistRadio':token||'','X-ArtistRadio-Scope':authScope}})
 if(r.status===403&&url.split('?')[0]==='/status'&&!signal?.aborted&&requestChannel===channel){
  clearKeys(authScope);token='';rememberPending=false
  showLogin()
 }
 if(r.status===412)throw Error('Очередь изменилась. Повтори действие.')
 if(r.status===429)throw Error('Недостаточно места. Максимум 100 заявок.')
 if(!r.ok)throw Error(r.status===403?'Требуется вход в ArtistRadio':r.status===409?'Эфир занят, повтори через пару секунд':'Нет данных ArtistRadio. Проверь запуск станции.')
 return r
}
// Use a self-contained square image. System artwork requests cannot attach our private header.
let holdCard=false
function nowPlaying(track,img){
 if(holdCard)return
 if(!navigator.mediaSession || !window.MediaMetadata)return
 try{
  const artwork=[]
  if(img){
   const c=document.createElement('canvas'),side=Math.min(img.naturalWidth,img.naturalHeight)
   c.width=c.height=768
   c.getContext('2d').drawImage(img,(img.naturalWidth-side)/2,(img.naturalHeight-side)/2,side,side,0,0,768,768)
   artwork.push({src:c.toDataURL('image/jpeg',.9),sizes:'768x768',type:'image/jpeg'})
  }
  navigator.mediaSession.metadata=track.id?new MediaMetadata({title:track.title||'ArtistRadio',
    artist:track.artist||'',album:track.album_tag?.trim()||'Нет альбома',artwork}):null
 }catch{}
}
function syncPosition(){
 const ms=navigator.mediaSession
 if(!ms || !ms.setPositionState)return
 try{
  if(holdCard || audio.paused)return
  if(channel==='mix'){ms.setPositionState();return}
  if(!anchor?.live || !Number.isFinite(anchor.duration) || anchor.duration<=0){
   ms.setPositionState()
   return
  }
  const position=Math.min(anchor.duration,Math.max(0,anchor.start))
  ms.setPositionState({duration:anchor.duration,position,playbackRate:1})
 }catch{}
}
async function art(box,id){
 if(box.dataset.key===String(id))return
 box.dataset.key=id
 const old=box.querySelector('img')
 if(old){old.style.opacity=0;setTimeout(()=>{URL.revokeObjectURL(old.src);old.remove()},1500)}
 if(!id)return
 try{
 const blob=await (await api(delayed('/cover?id='+id))).blob()
 const img=new Image();img.dataset.track=id;img.src=URL.createObjectURL(blob);img.style.opacity=0
 await img.decode()
 if(box.dataset.key!==String(id)){URL.revokeObjectURL(img.src);return}
 box.append(img);requestAnimationFrame(()=>requestAnimationFrame(()=>img.style.opacity=1))
 if(box.id==='art'){
 if(data.current?.id===id)nowPlaying(data.current,img)
 const ctx=document.createElement('canvas').getContext('2d')
 ctx.drawImage(img,0,0,1,1)
 const rgb=Array.from(ctx.getImageData(0,0,1,1).data.slice(0,3))
 $('glow').style.setProperty('--tone','rgb('+rgb.join(',')+')')
 }
 }catch{}
}
const clock=s=>Math.floor(s/60)+':'+String(Math.floor(s%60)).padStart(2,'0')
async function refreshFavorites(){
 if(favBusy)return
 favBusy=true
 try{
  const result=await(await api('/favorites')).json()
  favorites=Object.fromEntries(result.songs.map(t=>[t.id,t]))
  favVersion=result.version
  $('heart').classList.toggle('active',!!favorites[data.current?.id])
  const box=$('favoriteRows')
  if(box&&panel.open)items(result.songs,box)
 }catch(e){note(e.message)}finally{favBusy=false}
}
function render(d){
 if(d.favorites_version&&favVersion!==d.favorites_version)refreshFavorites()
 if(d.save_error&&!data.save_error)note('Не удалось сохранить очередь на диск')
 const t=d.current||{},u=d.buffer_next||(d.repeat_next&&channel==='main'?t:(d.queue[0]||{})),p=Math.max(0,d.position||0),n=t.duration||0
 document.body.dataset.role=d.role
 document.body.dataset.stationPicker=String(!!d.station_picker)
 stream=channel==='mix'?'/listen/mix':'/listen'
 $('more').ariaLabel=d.role==='admin'?'Избранное':'Доступ'
 $('station').textContent=d.station||'ArtistRadio'
 $('liveText').textContent=d.live?'В ЭФИРЕ':(channel==='mix'&&!d.running?'ЭФИР ОСТАНОВЛЕН':d.current?'НЕТ ОБНОВЛЕНИЙ':'ПОДКЛЮЧЕНИЕ')
 $('live').classList.toggle('onair',!!d.live&&!d.pending)
 const title=t.title||'Прямой эфир',album=t.title?(t.album_tag?.trim()||'Нет альбома'):''
 if($('song').textContent!==title)$('song').textContent=title
 if($('artist').textContent!==(t.artist||''))$('artist').textContent=t.artist||''
 if($('album').textContent!==album)$('album').textContent=album
 fitSong()
 $('heart').disabled=!t.id
 $('heart').classList.toggle('active',!!favorites[t.id])
 const now=performance.now()
 const previous=anchor&&anchor.id===t.id&&anchor.revision===d.seek_revision&&p>=anchor.raw&&now-anchor.at<10000
 const estimate=previous?anchor.start+(now-anchor.at)/1000:p
 anchor={at:now,id:t.id,revision:d.seek_revision,raw:p,start:d.live&&Math.abs(estimate-p)<1.5?Math.max(p,estimate):p,
         duration:n,live:d.live}
 updateSeek(d)
 drawClock()
 $('fade').textContent=d.fade?'Crossfade':''
 $('upTitle').textContent=(!buffered&&d.next_station?'Станция: '+d.next_station:u.title)||'Очередь пуста'
 updateRepeat(d)
 $('play').disabled=channel==='mix'&&!d.live&&audio.paused;$('next').disabled=channel==='mix'||!d.live||d.fade||!!d.pending
 if(d.pending)$('liveText').textContent='СМЕНА СТАНЦИИ'
 if(buffered&&d.live&&!d.pending)$('liveText').textContent='В ЭФИРЕ · '+Math.floor(bufferedAhead())+' С БУФЕР'
 if((d.failed_requests||0)>(data.failed_requests??d.failed_requests))note('Не удалось прочитать заказанную песню.')
 if(panel.open&&$('heading').textContent==='Очередь'&&!dragging&&queueStamp!==stamp(d))drawQueue(d)
 if(panel.open&&$('heading').textContent==='Медиатека')syncSongs(d)
 if(d.switch_error&&d.switch_error!==data.switch_error)note('Не удалось прочитать треки. Продолжаем прежнюю станцию.')
 if(panel.open&&$('heading').textContent==='Станции')markStations(d)
 art($('art'),t.id);art(document.querySelector('.thumb'),!buffered&&d.next_station?null:u.id)
 if(t.id!==data.current?.id)nowPlaying(t)
 syncPosition()
 data=d
}
function drawClock(){
 if(!anchor||document.hidden)return
 const age=(performance.now()-anchor.at)/1000
 const n=anchor.duration
 const reserve=buffered&&!audio.paused&&!audio.error&&bufferedAhead()>0
 const p=seekDraft?seekDraft.position:Math.min(n||Infinity,anchor.start+(anchor.live?Math.min(age,reserve?60:10):0))
 if(!seekDraft)$('seek').value=p
 $('elapsed').textContent=clock(p)
 $('left').textContent=n?'−'+clock(Math.max(0,n-Math.floor(p))):''
 $('fill').style.width=(n?Math.min(100,p/n*100):0)+'%'
 if(age>=10&&anchor.live&&!reserve){
  offline()
  $('liveText').textContent='НЕТ ДАННЫХ ЭФИРА'
  $('next').disabled=true
 }
}
let lastBackgroundPoll=-Infinity
async function poll(){
 if(activePoll||loginShown)return
 if(document.hidden){
  if(audio.paused||performance.now()-lastBackgroundPoll<3000)return
  lastBackgroundPoll=performance.now()
 }
 const request=new AbortController()
 activePoll=request
 const timeout=setTimeout(()=>request.abort(),4500)
 try{
  const fresh=await (await api(delayed('/status'),'GET',request.signal)).json()
  if(activePoll===request&&!request.signal.aborted){
   render(fresh)
   if(buffered&&fresh.live&&(audio.error||audio.ended||(buffered.lastPlaybackAt&&!audio.paused&&bufferedAhead()<.1&&performance.now()-buffered.lastPlaybackAt>20000))&&performance.now()>(buffered.retryAt||0)){
    resetAudio();playLive()
    if(buffered)buffered.retryAt=performance.now()+8000
   }
   if(rememberPending){
    rememberPending=false
    rememberAccess().catch(e=>note(e.message))
   }else if(!token)rememberScope(authScope)
  }
 }catch(e){
  if(activePoll!==request||loginShown)return
  offline()
  $('liveText').textContent=buffered&&!audio.paused&&bufferedAhead()>0?'БУФЕР · НЕТ СВЯЗИ':'СИНХРОНИЗАЦИЯ'
  $('next').disabled=true
  if(!data.error&&!request.signal.aborted)note(e.message)
  data.error=true
 }finally{
  clearTimeout(timeout)
  if(activePoll===request)activePoll=null
 }
}
function reconnect(){
 if(activePoll)activePoll.abort()
 activePoll=null
 poll()
}
function updateRepeat(d){
 const one=d.repeat==='one',button=$('repeat')
 const mode=one?'one':d.repeat==='off'?'off':'station'
 if(button.dataset.mode!==mode){button.innerHTML=icon(one?'repeatOne':'repeat');button.dataset.mode=mode}
 const label=one?'Повтор трека · нажми для повтора станции':mode==='off'?'Повтор выключен · следующая станция · нажми для повтора трека':'Повтор станции · нажми для перехода к следующей станции'
 button.setAttribute('aria-label',label)
 button.title=label
 button.disabled=repeatSending||channel!=='main'||d.role!=='admin'||!d.live||!d.current||!!d.pending||!!d.error
}
function drawSpectrum(levels=[]){
 const bars=$('eq').children
 for(let i=0;i<bars.length;i++){
  const level=Number(levels[i])
  bars[i].style.transform='scaleY('+(.10+.90*(Number.isFinite(level)?Math.max(0,Math.min(1,level)):0))+')'
 }
}
function stopSpectrum(){
 if(spectrumRequest)spectrumRequest.abort()
 spectrumRequest=null;spectrumRetryAt=0
 drawSpectrum()
}
async function pollSpectrum(){
 if(spectrumRequest||performance.now()<spectrumRetryAt||loginShown||document.hidden||audio.paused||audio.ended||audio.error||!data.live||data.error||
    window.matchMedia?.('(prefers-reduced-motion: reduce)').matches)return
 const request=new AbortController(),target=channel
 spectrumRequest=request
 const timeout=setTimeout(()=>request.abort(),1500)
 try{
  const result=await(await api(delayed('/spectrum'),'GET',request.signal,target)).json()
  if(spectrumRequest===request&&!request.signal.aborted&&target===channel&&!audio.paused&&!document.hidden)drawSpectrum(result.levels)
 }catch{if(spectrumRequest===request){drawSpectrum();spectrumRetryAt=performance.now()+2000}}
 finally{clearTimeout(timeout);if(spectrumRequest===request)spectrumRequest=null}
}
function playing(on){
 document.body.classList.toggle('playing',on);$('play').innerHTML=icon(on?'pause':'play');$('play').ariaLabel=on?'Пауза на телефоне':'Слушать'
 if(on)pollSpectrum();else stopSpectrum()
}
function playback(on){
 // Pause is local. Keep the last metadata and timing, even if the live station moves on.
 holdCard=!on
 playing(on)
 try{navigator.mediaSession.playbackState=on?'playing':'paused'}catch{}
 syncPosition()
 if(on){
  const t=data.current||{},box=$('art')
  const img=Array.from(box.querySelectorAll('img')).pop()
  nowPlaying(t,img?.dataset.track===t.id?img:undefined)
  poll()
 }
}
function playLive(forceDirect=false){
 if(!stream || !audio.paused && !audio.error && !audio.ended)return
 if(buffered&&!buffered.native&&!buffered.primed)return
 try{if(navigator.audioSession)navigator.audioSession.type='playback'}catch{}
 // Rejoin the live point on an explicit Play, never while paused.
 const attempt=++playAttempt
 if(bufferWanted&&!forceDirect){try{startBuffered();$('play').innerHTML=icon('pause');$('play').ariaLabel='Отменить загрузку';note('Загрузка буфера…')}catch{disposeBuffer();audio.src=stream+'?quality='+quality}}
 else audio.src=stream+'?quality='+quality
 audio.play().catch(()=>{if(attempt!==playAttempt)return;if(buffered){disposeBuffer();audio.muted=false}if(audio.paused)playback(false);note('Не удалось запустить поток')})
}
function resetAudio(){
 playAttempt++
 disposeBuffer()
 audio.muted=false
 audio.pause()
 audio.removeAttribute('src');audio.load()
}
function pauseLocal(){
 playAttempt++
 if(buffered){disposeBuffer();audio.muted=false;audio.pause()}
 else audio.pause()
 playback(false)
}
function tune(target){
 if(channel===target)return
 const wasPlaying=!!buffered||!audio.paused&&!audio.ended&&!audio.error
 const directory=data
 if(activePoll)activePoll.abort()
 activePoll=null
 stopSpectrum()
 channel=target
 document.body.dataset.channel=channel
 history.replaceState(null,'',channelPath())
 resetAudio()
 openQuality(false)
 anchor=null;seekDraft=null;seekGesture=null
 const live=target==='mix'?directory.mix_live:directory.main_live
 render({...directory,role:target==='mix'?'guest':'admin',
         station:target==='mix'?'ArtistRadio MIX':'ArtistRadio',
         current:null,queue:[],position:0,fade:false,live,pending:null,
         active:directory.main_active,seekable:false,seek_id:null,repeat:'station',repeat_next:false,
         running:directory.mix_running,favorites_version:null})
 panel.close()
 // The admin status response already authorizes both audio URLs. Keep a
 // live player playing on the newly selected stream, without a server command.
 if(wasPlaying&&live)playLive()
 reconnect()
}
audio.onplaying=()=>{
 if(buffered&&!buffered.native&&!buffered.primed){
  audio.pause()
  note('Загрузка буфера…')
  return
 }
 if(!audio.paused){if(buffered)buffered.lastPlaybackAt=performance.now();playback(true)}
}
audio.onpause=()=>{if(audio.paused&&!holdCard&&(!buffered||buffered.native||buffered.primed))playback(false)}
audio.addEventListener('timeupdate',()=>{if(buffered&&!audio.paused&&audio.currentTime!==buffered.lastMediaTime){buffered.lastMediaTime=audio.currentTime;buffered.lastPlaybackAt=performance.now()}if(document.hidden)poll()})
if(navigator.mediaSession){
 const handlers={play:()=>playLive(),
                 pause:pauseLocal,seekbackward:null,seekforward:null,seekto:null}
 for(const [action,handler] of Object.entries(handlers)){
  try{navigator.mediaSession.setActionHandler(action,handler)}catch{}
 }
}
audio.onerror=()=>{
 if(buffered&&audio.error?.code===4){bufferFailure(buffered);return}
 if(buffered){playing(false);note('Связь потеряна · восстановление после подключения');return}
 playing(false);note('Поток недоступен. Проверь Icecast.')
}
$('play').onclick=()=>{
 if(buffered||!audio.paused&&!audio.error&&!audio.ended)pauseLocal()
 else playLive()
}
$('repeat').onclick=async()=>{
 if($('repeat').disabled)return
 const mode=data.repeat==='one'?'station':data.repeat==='station'?'off':'one'
 repeatSending=true;updateRepeat(data)
 try{
  const result=await(await api('/repeat?mode='+mode,'POST')).json()
  if(channel==='main'){
   data.repeat=result.repeat
   note(result.repeat==='one'?'Повтор одного трека в эфире':result.repeat==='off'?'После станции — следующая станция':'Повтор станции')
  }
 }catch(e){note(e.message)}
 finally{repeatSending=false;updateRepeat(data);reconnect()}
}
$('next').onclick=async()=>{
 if(!confirm('Переключить трек для всех слушателей?'))return
 try{await api('/next','POST');note('Команда отправлена')}catch(e){note(e.message)}
}
$('heart').onclick=async()=>{
 const id=data.current?.id
 if(!id||favBusy)return
 try{
  await api('/favorite?id='+id+(favorites[id]?'&remove=1':''),'POST')
  await refreshFavorites()
 }catch(e){note(e.message)}
}
function show(title){
 panel.classList.toggle('directory',title==='Станции'||title==='Медиатека')
 $('heading').textContent=title;$('list').replaceChildren();panel.showModal()
}
function items(rows,box=$('list')){
 box.replaceChildren()
 if(!rows.length)box.textContent='Пока пусто'
 for(const t of rows){
 const div=document.createElement('div'),line=document.createElement('p')
 div.className='item';div.textContent=t.title;line.textContent=[t.requested?'По заявке':'',t.artist,t.album,t.duration?clock(t.duration):''].filter(Boolean).join(' · ')
 div.append(line);box.append(div)
 }
}
$('close').onclick=()=>panel.close()
let dragging=false,queueStamp=''
function stamp(d){return JSON.stringify([d.current?.id,d.queue,d.version,d.repeat])}
function syncSongs(d){
 const queued=new Set((d.queue||[]).filter(t=>t.requested).map(t=>t.id))
 for(const row of document.querySelectorAll('.songRow')){
  row.classList.toggle('onair',row.dataset.song===d.current?.id)
  row.querySelector('.enqueue').textContent=queued.has(row.dataset.song)?'✓ В очереди':'＋ В очередь'
 }
}
function drawQueue(d){
 queueStamp=stamp(d)
 const box=$('list'),rows=(d.queue||[]).filter(t=>t.editable)
 const total=Math.round(rows.reduce((sum,t)=>sum+(t.duration||0),0))
 const duration=total>=3600?Math.floor(total/3600)+':'+clock(total%3600).padStart(5,'0'):clock(total)
 const head=make('div','qhead'),clear=make('button','active','Очистить')
 const status=make('small','active')
 status.setAttribute('role','status')
 head.append(make('small','',numberOfTracks(rows.length)+' · '+duration+' без наложений'),clear)
 clear.disabled=!rows.length
 box.replaceChildren(head,status)
 if(d.current)box.append(make('div','item onair','● В эфире · '+d.current.artist+' — '+d.current.title))
 if(d.repeat==='one')box.append(make('div','item','Повтор трека · заявки будут воспроизведены после отключения повтора'))
 async function edit(action,id='',target=''){
  try{
   await api('/'+action+'?version='+d.version+'&id='+id+'&target='+target,'POST')
   await poll()
  }catch(e){await poll();if(status.isConnected)status.textContent=e.message;else if(panel.open)$('list').prepend(make('small','active',e.message))}
 }
 clear.onclick=()=>{if(confirm('Убрать все заявки? Текущая песня продолжит играть.'))edit('clear')}
 for(const t of d.queue||[]){
  if(!t.editable){
   box.append(make('div','item',(t.requested?'Запускается':'Далее по станции')+' · '+t.artist+' — '+t.title))
   continue
  }
  const i=rows.indexOf(t),row=make('div','qrow'),desc=make('div','clip')
  row.dataset.track=t.id
  desc.append(make('b','',t.title),make('small','',t.artist+' · '+clock(t.duration||0)))
  function control(symbol,label,fn){
   const el=make('button','',symbol);el.setAttribute('aria-label',label+' · '+t.title);el.onclick=fn;return el
  }
  const handle=control('☰','Перетащить',null)
  handle.className='handle'
  handle.onpointerdown=e=>{
   if(dragging||e.button!==0)return
   handle.setPointerCapture(e.pointerId)
   dragging=true;row.classList.add('moving')
   let target=null
   function move(event){
    const y=event.clientY,r=panel.getBoundingClientRect()
    if(y<r.top+45)panel.scrollTop-=24
    else if(y>r.bottom-45)panel.scrollTop+=24
    target?.classList.remove('drop')
    target=document.elementFromPoint(r.left+r.width/2,y)?.closest('.qrow')
    if(target&&target!==row)target.classList.add('drop')
   }
   function end(event){
    if(event.pointerId!==e.pointerId)return
    dragging=false;row.classList.remove('moving');target?.classList.remove('drop')
    handle.onpointermove=handle.onpointerup=handle.onpointercancel=handle.onlostpointercapture=null
    if(event.type==='pointerup'&&target&&target!==row)edit('move',t.id,target.dataset.track)
    else if(panel.open&&queueStamp!==stamp(data))drawQueue(data)
   }
   handle.onpointermove=move
   handle.onpointerup=handle.onpointercancel=handle.onlostpointercapture=end
  }
  const up=control('↑','Выше',()=>edit('move',t.id,rows[i-1].id))
  const down=control('↓','Ниже',()=>edit('move',t.id,rows[i+1].id))
  up.disabled=i===0;down.disabled=i===rows.length-1
  row.append(handle,desc,up,down,control('×','Удалить',()=>edit('remove',t.id)))
  box.append(row)
 }
}
$('queue').onclick=$('up').onclick=()=>{show('Очередь');drawQueue(data)}
$('past').onclick=async()=>{
 show('История')
 try{const rows=await(await api('/history')).json();if($('heading').textContent==='История')items(rows)}
 catch(e){$('list').textContent=e.message}
}
$('more').onclick=()=>{
 const admin=data.role==='admin'
 show(admin?'Избранное':'Доступ')
 $('list').append(make('p','',channel==='mix'?'MIX · только прослушивание':admin?'Администратор':data.role==='friend'?'Друг · можно заказывать песни':'Гость · прослушивание'))
 if(admin){
 const rows=make('div','');rows.id='favoriteRows';$('list').append(rows)
 items(Object.values(favorites),rows);refreshFavorites()
 const legacy=Object.keys(JSON.parse(localStorage.arFav||'{}')).filter(k=>/^[a-f0-9]{24}$/.test(k))
 if(legacy.length){
  const migrate=make('button','active','Перенести избранное с этого устройства')
  migrate.onclick=async()=>{
   try{
    migrate.disabled=true
    const saved=JSON.parse(localStorage.arFav||'{}')
    let copied=0
    for(let i=0;i<legacy.length;i+=50){
     const result=await api('/favorite?'+legacy.slice(i,i+50).map(id=>'id='+id).join('&'),'POST')
     for(const id of await result.json()){delete saved[id];copied++}
    }
    localStorage.arFav=JSON.stringify(saved)
    migrate.textContent='Перенесено: '+copied+' из '+legacy.length
    await refreshFavorites()
   }catch(e){migrate.textContent=e.message}
  }
  $('list').prepend(migrate)
 }
 }
 if(token){
  const save=make('button','active','Запомнить доступ на этом устройстве')
  save.onclick=async()=>{
   save.disabled=true
   try{await rememberAccess();save.remove();note('Вход сохранён')}
   catch(e){note(e.message);save.disabled=false}
  }
  $('list').prepend(save)
 }
 const exit=make('button','active','Выйти на этом устройстве')
 exit.onclick=async()=>{
  exit.disabled=true
  try{await logout()}catch(e){note(e.message);exit.disabled=false}
 }
 $('list').prepend(exit)

}
$('air').onclick=()=>{poll();note('Эфир обновляется автоматически')}
let portraits=[],pageRun=0
function clearPortraits(){
 pageRun++
 for(const url of portraits)URL.revokeObjectURL(url)
 portraits=[]
}
panel.onclose=()=>{dragging=false;clearPortraits();panel.classList.remove('directory')}
function markStations(state){
 for(const card of document.querySelectorAll('.card')){
  if(!card.dataset.id)continue
  const id=card.dataset.id
  const badge=card.querySelector('.badge')
  if(id==='mix'){
   card.setAttribute('aria-current',String(channel==='mix'))
   badge.classList.toggle('mixLive',!!state.mix_live)
   badge.textContent=state.mix_live?'В ЭФИРЕ':state.mix_running?'ПОДКЛЮЧЕНИЕ':'НЕ В ЭФИРЕ'
  }else{
   const active=state.main_active??state.active,pending=state.main_pending??state.pending
   card.setAttribute('aria-current',String(channel==='main'&&id===active))
   badge.textContent=id===pending?'ПЕРЕХОД':id===active&&(state.main_live??state.live)?'● В ЭФИРЕ':''
  }
 }
}
async function selectStation(station,feedback){
 if(station.channel==='mix'){
  if(channel==='mix'){panel.close();return}
  if(!data.mix_live){feedback.textContent=data.mix_running?'MIX подключается. Подожди немного.':'Сначала запусти MIX в ArtistRadio Studio.';return}
  tune('mix');return
 }
 if(station.id===(data.main_active??data.active)){
  if(channel==='mix')tune('main');else panel.close()
  return
 }
 if(!(data.main_live??data.live)||(data.main_pending??data.pending)||(data.main_fade??data.fade)){
  feedback.textContent=(data.main_fade??data.fade)?'Идёт переход. Попробуй через пару секунд.':'Основной эфир занят или недоступен.'
  return
 }
 if(!confirm('Включить «'+station.name+' Radio» для всех слушателей?'))return
 try{
  const result=await api('/station?id='+encodeURIComponent(station.id),'POST',undefined,'main')
  if(channel==='mix')tune('main')
  if(feedback.isConnected)panel.close()
  if(result.status===202)note('Включаем '+station.name+' Radio')
  poll()
 }catch(e){feedback.textContent=e.message}
}
function numberOfTracks(n){
 const ending=n%100>=11&&n%100<=14?'ов':n%10===1?'':n%10>=2&&n%10<=4?'а':'ов'
 return n+' трек'+ending
}
function make(tag,cls,text=''){
 const e=document.createElement(tag);e.className=cls;e.textContent=text;return e
}
function fillPictures(jobs,run){
  async function worker(){
   while(jobs.length&&pageRun===run){
    const {pic,id,route='/portrait'}=jobs.shift()
    try{
     const blob=await(await api(route+'?id='+id)).blob()
     if(run!==pageRun)return
     const img=new Image();img.alt='';img.src=URL.createObjectURL(blob)
     portraits.push(img.src);pic.append(img)
    }catch{}
   }
  }
  for(let i=0;i<3;i++)worker()
}
$('stations').onclick=async()=>{
 show('Станции')
 const finder=make('div','finder'),search=make('input',''),feedback=make('small','','Загрузка…')
 search.type='search';search.placeholder='Найти станцию';search.setAttribute('aria-label',search.placeholder)
 feedback.setAttribute('role','status')
 finder.append(search,feedback)
 const cards=make('div','cards'),pager=make('div','pager')
 $('list').append(finder,cards,pager)
 let rows
 try{rows=await(await api('/stations')).json()}catch(e){feedback.textContent=e.message;return}
 if(!finder.isConnected||!panel.open)return
 const size=12
 const categories=[...new Set(rows.map(s=>s.category||'').filter(Boolean))].sort((a,b)=>a.localeCompare(b))
 const filter=make('select','stationFilter')
 filter.setAttribute('aria-label','Категория')
 const all=make('option','','Все категории');all.value='';filter.append(all)
 for(const name of categories){const opt=make('option','',name);opt.value=name;filter.append(opt)}
 if(categories.length){finder.insertBefore(filter,feedback);filter.onchange=()=>display()}
 function display(page=0){
  clearPortraits()
  const run=pageRun
  const term=search.value.trim().toLowerCase()
  const results=rows.filter(s=>(!filter.value||s.category===filter.value)&&[s.name,s.category].filter(Boolean).join(' ').toLowerCase().includes(term))
  const active=results.findIndex(s=>s.id===(data.main_active??data.active))
  if(active>0)results.unshift(results.splice(active,1)[0])
  const mix=results.findIndex(s=>s.channel==='mix')
  if(mix>0)results.unshift(results.splice(mix,1)[0])
  const jobs=[]
  cards.replaceChildren();pager.replaceChildren()
  feedback.textContent=results.length?'Станций: '+results.length:'Ничего не найдено'
  for(const s of results.slice(page*size,(page+1)*size)){
   const card=make('button','card'),badge=make('span','badge')
   const initials=s.name.trim().split(/\s+/).slice(0,2).map(x=>Array.from(x)[0]).join('').toUpperCase()
   const pic=make('span','portrait',initials)
   pic.setAttribute('aria-hidden','true')
   if(s.channel==='mix'){
    card.classList.add('mixCard');pic.classList.add('mixPortrait')
    pic.innerHTML=icon('air')
   }else pic.style.setProperty('--h',String(parseInt(s.id.slice(0,4),16)%360))
   card.dataset.id=s.id;card.title=[s.category,s.name].filter(Boolean).join(' / ')
   card.append(pic,badge,make('b','',s.name))
   if(s.channel!=='mix')card.append(make('small','',[s.category,numberOfTracks(s.count)].filter(Boolean).join(' · ')))
   card.onclick=()=>selectStation(s,feedback)
   cards.append(card);if(s.channel!=='mix')jobs.push({pic,id:s.id})
  }
  markStations(data)
  fillPictures(jobs,run)
  if(results.length>size){
   const prev=make('button','','‹ Назад'),next=make('button','','Далее ›')
   prev.disabled=!page;next.disabled=(page+1)*size>=results.length
   prev.onclick=()=>display(page-1);next.onclick=()=>display(page+1)
   pager.append(prev,make('small','',(page+1)+' / '+Math.ceil(results.length/size)),next)
  }
  panel.scrollTop=0
 }
 search.oninput=()=>display()
 display()
}
function openCatalog(focusSearch){
 show('Медиатека')
 const finder=make('div','finder'),search=make('input',''),status=make('small','catalogStatus')
 search.type='search';search.placeholder='Поиск по папкам, файлам и тегам';search.maxLength=120
 search.setAttribute('aria-label',search.placeholder);status.setAttribute('role','status')
 const trail=make('div','trail'),box=make('div',''),pager=make('div','pager')
 finder.append(search,status);$('list').append(finder,trail,box,pager)
 const stack=[{title:'Папки',id:'root',page:0}]
 let delay,revision=0
 function enter(row){
  search.value=''
  stack.push({title:row.name,id:row.id,page:0})
  display()
 }
 function picture(row,css){
  const pic=make('span',css,row.name?.slice(0,1).toUpperCase()||'♫')
  pic.setAttribute('aria-hidden','true')
  pic.style.setProperty('--h',String(parseInt(row.id.slice(0,4),16)%360))
  return pic
 }
 function song(t,jobs){
  const line=make('div','songRow'),details=make('div','details'),actions=make('div','songActions')
  line.dataset.song=t.id
  const pic=picture(t,'thumb')
  const label=[t.artist,t.album,t.year,t.disc>1?'Диск '+t.disc:''].filter(Boolean).join(' · ')
  details.append(make('b','',t.display_name||t.title),make('small','',label))
  if(search.value.trim()&&t.location)details.append(make('small','',t.location))
  const play=make('button','playNow','В эфир сейчас'),add=make('button','enqueue','＋ В очередь')
  play.onclick=async()=>{
   if(!confirm('Включить «'+t.title+'» для всех слушателей сейчас?'))return
   play.disabled=true
   try{
    await api('/play?id='+t.id,'POST')
    if(line.isConnected)panel.close()
    note('Включаем «'+t.title+'»');poll()
   }catch(e){status.textContent=e.message}
   finally{play.disabled=false}
  }
  add.onclick=async()=>{
   add.disabled=true
   try{
    const reply=await api('/enqueue?id='+t.id,'POST')
    status.textContent=(reply.status===204?'Уже в очереди · ':'Добавлено · ')+t.title
    add.textContent='✓ В очереди';poll()
   }catch(e){status.textContent=e.message}
   finally{add.disabled=false}
  }
  if(data.role==='admin')actions.append(play)
  actions.append(add)
  line.append(pic,details,make('time','',t.duration?clock(t.duration):'—'),actions)
  box.append(line);jobs.push({pic,id:t.album_id,route:'/album-art'})
 }
 async function display(){
  const rev=++revision
  clearPortraits()
  const run=pageRun,term=search.value.trim()
  const view=term?{id:'root',title:'Результаты поиска',page:searchPage}:stack.at(-1)
  panel.scrollTop=0;trail.replaceChildren();box.replaceChildren();pager.replaceChildren()
  if(stack.length>1||term){
   const back=make('button','','‹ Назад')
   back.onclick=()=>{clearTimeout(delay);if(term)search.value='';else stack.pop();display()}
   trail.append(back)
  }
  trail.append(make('b','',view.title))
  if(!term&&stack.length>1)trail.append(make('small','pathLine',stack.map(v=>v.title).join(' / ')))
  status.textContent='Загрузка…'
  let result
  try{result=await(await api('/folders?page='+view.page+'&folder='+encodeURIComponent(view.id)+'&q='+encodeURIComponent(term))).json()}
  catch(e){if(rev===revision)status.textContent=e.message;return}
  if(rev!==revision||!finder.isConnected||run!==pageRun||!panel.open)return
  const {total,rows,page_size,songs}=result,jobs=[]
  if(data.role==='admin'&&!term&&songs){
   const all=make('button','albumAdd','＋ Треки этой папки в очередь')
   all.onclick=async()=>{
    all.disabled=true
    try{
     const reply=await(await api('/enqueue-folder?id='+view.id,'POST')).json()
     status.textContent=reply.added?'Добавлено: '+numberOfTracks(reply.added):'Треки уже в очереди'
     poll()
    }catch(e){status.textContent=e.message}
    finally{all.disabled=false}
   }
   trail.append(all)
  }
  status.textContent=!total?'Нет музыкальных файлов':'Элементов: '+total
  box.className=''
  for(const row of rows){
   if(row.kind==='song'){song(row,jobs);continue}
   const item=make('button','folderRow')
   const glyph=make('span','folderGlyph','📁')
   glyph.setAttribute('aria-hidden','true')
   item.append(glyph,make('b','',row.name),make('span','','›'))
   item.onclick=()=>enter(row)
   box.append(item)
  }
  syncSongs(data)
  fillPictures(jobs,run)
  if(total>page_size){
   const prev=make('button','','‹ Ранее'),next=make('button','','Далее ›')
   function move(delta){if(term)searchPage+=delta;else view.page+=delta;display()}
   prev.disabled=!view.page;next.disabled=(view.page+1)*page_size>=total
   prev.onclick=()=>move(-1);next.onclick=()=>move(1)
   pager.append(prev,make('small','',(view.page+1)+' / '+Math.ceil(total/page_size)),next)
  }
 }
 let searchPage=0
 search.oninput=()=>{
  revision++;clearTimeout(delay);searchPage=0
  delay=setTimeout(()=>{if(finder.isConnected&&panel.open)display()},220)
 }
 display();if(focusSearch)search.focus()
}
$('library').onclick=()=>openCatalog(false)
$('search').onclick=()=>openCatalog(true)
$('heart').disabled=true
const seekInput=$('seek')
seekInput.addEventListener('pointerdown',()=>{seekGesture=data.seek_id})
seekInput.addEventListener('pointercancel',()=>{seekGesture=null;seekDraft=null;updateSeek(data);drawClock()})
seekInput.addEventListener('pointerup',()=>setTimeout(()=>{seekGesture=null;if(seekDraft&&!seekSending){seekDraft=null;updateSeek(data);drawClock()}},0))
seekInput.addEventListener('input',()=>{
 if(!seekEnabled(data)||seekInput.disabled||(seekGesture&&seekGesture!==data.seek_id))return
 seekDraft={id:data.seek_id,position:Number(seekInput.value)}
 $('bar').classList.add('drafting')
 drawClock()
})
seekInput.addEventListener('change',async()=>{
 const draft=seekDraft
 if(!draft||!seekEnabled(data)||draft.id!==data.seek_id||seekSending)return
 seekSending=true
 seekDraft=null
 updateSeek(data)
 try{
  await api('/seek?id='+encodeURIComponent(draft.id)+'&position='+encodeURIComponent(draft.position),'POST')
  note(buffered?'Перемотка эфира · услышишь после буфера':'Перемотка для всех слушателей')
 }catch(e){note(e.message)}finally{seekSending=false;reconnect()}
})
poll();setInterval(poll,900);setInterval(drawClock,250);setInterval(pollSpectrum,200)
document.addEventListener('visibilitychange',()=>{if(document.hidden)stopSpectrum();reconnect()})
window.addEventListener('online',()=>{
 if(buffered&&audio.error){resetAudio();playLive();if(buffered)buffered.retryAt=performance.now()+8000}
 reconnect()
})
window.addEventListener('pageshow',e=>{if(e.persisted)reconnect()})
</script></html>
'''


