const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const src=fs.readFileSync(require('node:path').join(__dirname,'../src/mobile_page.py'),'utf8').split('<script>')[1].split('</script>')[0];
function setup(search='', hash='#admin', session={}, stored={}, options={}){
 let now=1000,rafId=0;const frames=new Map();
 const calls=[],keys={...session},loc={hostname:'127.0.0.1',protocol:'http:',search,hash,href:'http://127.0.0.1/'+search};
 loc.replace=path=>{loc.href=path;loc.hash='';loc.search=path.split('?')[1]||''};
 const book={}; const cookies={...options.cookies}; let allowMix=true, mainActive='aaaa', mainFade=false,repeatMode='station';
 class El{
  constructor(tag='div'){this.tag=tag;this.children=[];this.dataset={};this.style={setProperty(){},removeProperty(k){if(k==='font-size')delete this.fontSize}};this.clientWidth=300;this._classes=new Set();this.classList={add:(...x)=>x.forEach(v=>this._classes.add(v)),remove:(...x)=>x.forEach(v=>this._classes.delete(v)),toggle:(x,on)=>on===undefined?(this._classes.has(x)?!this._classes.delete(x):(this._classes.add(x),true)):(on?(this._classes.add(x),true):(this._classes.delete(x),false)),contains:x=>this._classes.has(x)};this.value='';this.textContent='';this.paused=true;this.ended=false;this.error=null;this.isConnected=true}
  get scrollHeight(){const f=parseFloat(this.style.fontSize||'48');return Math.max(1,Math.ceil(this.textContent.length*f*.52/this.clientWidth))*f*1.13}
  set className(v){this._classes=new Set(v.split(/\s+/).filter(Boolean))} get className(){return [...this._classes].join(' ')}
  append(...x){this.children.push(...x)} prepend(...x){this.children.unshift(...x)} replaceChildren(...x){this.children=x} insertBefore(a,b){this.children.splice(this.children.indexOf(b),0,a)} insertAdjacentHTML(){} setAttribute(k,v){this[k]=v} addEventListener(){} querySelector(s){return this.children.find(x=>x.classList?.contains(s.slice(1)))||null} querySelectorAll(){return []} showModal(){this.open=true} close(){if(this.open){this.open=false;this.onclose?.()}} removeAttribute(s){delete this[s]} load(){this.paused=true} pause(){this.paused=true;this.onpause?.()} play(){this.paused=false;this.onplaying?.();return Promise.resolve()}
 }
 const get=k=>book[k]??=new El();const allCards=()=>get('list').children.find(x=>x.classList.contains('cards'))?.children||[];
 get('eq').children=Array.from({length:7},()=>new El());
 if(options.native) get('audio').canPlayType=()=> 'maybe';
 const doc={body:new El(),hidden:false,getElementById:get,querySelector:s=>get(s),querySelectorAll:s=>s==='.card'?allCards():[],createElement:t=>new El(t),addEventListener(){}};
 const rows=[{id:'mix',name:'ArtistRadio MIX',category:'Прямой эфир',channel:'mix',count:12},{id:'aaaa',name:'A',count:1},{id:'bbbb',name:'B',count:1}];
 const storage={...keys,removeItem(k){delete this[k]}};
 const status=(mix,admin)=>({role:mix?'guest':admin?'admin':'guest',station_picker:admin,live:mix?allowMix:true,running:allowMix,station:mix?'ArtistRadio MIX':mainActive==='aaaa'?'A Radio':'B Radio',repeat:mix?'station':repeatMode,repeat_next:!mix&&repeatMode==='one',current:{title:mix?'Random':'Song',artist:'Test',album_tag:mix?'Mix Album':'',duration:60},queue:[],position:10,seekable:!mix&&admin,seek_id:'seek',active:mix?undefined:mainActive,main_active:admin?mainActive:undefined,main_live:admin?true:undefined,main_pending:null,main_fade:mainFade,mix_live:admin?allowMix:undefined,mix_running:admin?allowMix:undefined});
 const local={...stored,removeItem(k){delete this[k]}};
 const ctx=vm.createContext({document:doc,location:loc,history:{replaceState(a,b,path){loc.search=path.split('?')[1]||'';loc.hash='';loc.href=path}},sessionStorage:storage,localStorage:local,getComputedStyle:e=>({fontSize:e.style.fontSize||'48px',lineHeight:(parseFloat(e.style.fontSize||'48')*1.13)+'px'}),window:{addEventListener(){}},crypto:require('node:crypto').webcrypto,navigator:{standalone:!!options.standalone},performance:{now:()=>now},requestAnimationFrame:cb=>{frames.set(++rafId,cb);return rafId},cancelAnimationFrame:id=>frames.delete(id),AbortController,URL,URLSearchParams,Math,console,TextDecoder:options.streaming?TextDecoder:undefined,confirm:()=>true,setTimeout:()=>0,clearTimeout(){},setInterval:()=>0,clearInterval(){},fetch:async(url,opt)=>{
  calls.push([url,opt.method,opt.headers['X-ArtistRadio']]);const u=new URL(url,'http://127.0.0.1'),mix=u.searchParams.get('channel')==='mix',scope=opt.headers['X-ArtistRadio-Scope'],header=opt.headers['X-ArtistRadio'],key=header||cookies[scope],admin=key==='admin';
  let body={},code=200;
  if(u.pathname==='/auth/session'){
   if(header==='admin'&&scope==='main'||header==='mix-only'&&scope==='mix'){cookies[scope]=header;code=204}else code=403
  }else if(u.pathname==='/auth/logout'){delete cookies.main;delete cookies.mix;code=204}
  else if(u.pathname==='/status'){if(!key||key==='mix-only'&&!mix||key==='invalid')code=403;else body=status(mix,admin)}else if(u.pathname==='/spectrum/live'&&options.streaming){
   const fragments=['data: {"levels":[0.1,0.2,0.3,', '0.4,0.5,0.6,0.9]}\n\n'];
   return {ok:true,status:200,body:{getReader:()=>({read:async()=>fragments.length?{done:false,value:new TextEncoder().encode(fragments.shift())}:{done:true},cancel:async()=>{}})}}
  }else if(u.pathname==='/spectrum')body={levels:[.1,.8,.2,.4,.6,.3,.9]};else if(u.pathname==='/repeat'){assert(admin&&!mix);repeatMode=u.searchParams.get('mode');body={repeat:repeatMode}}else if(u.pathname==='/seek'){assert(admin&&!mix);assert.equal(u.searchParams.get('id'),'seek');code=202}else if(u.pathname==='/history')body=[];else if(u.pathname==='/stations')body=rows;else if(u.pathname==='/station'){assert(!mix);assert(admin);mainActive=u.searchParams.get('id');code=202}else if(u.pathname==='/portrait'||u.pathname==='/cover')code=404;else if(u.pathname==='/favorites')body={songs:[],version:'1'};return {ok:code<400,status:code,json:async()=>body};
 }});
 vm.runInContext(src,ctx);const run=code=>vm.runInContext(code,ctx);
 return{frame(ms=1000/60){now+=ms;const batch=[...frames.values()];frames.clear();for(const cb of batch)cb(now)},frameCount:()=>frames.size,run,calls,loc,book,allCards,storage,local,cookies,get,doc,stopMix(){allowMix=false},startMix(){allowMix=true},setFade(v){mainFade=v}};
}
const flush=()=>new Promise(r=>setImmediate(r));
(async()=>{
 const a=setup();await flush();assert.equal(a.doc.body.dataset.stationPicker,'true');await a.get('stations').onclick();await flush();
 assert.equal(a.allCards()[0].dataset.id,'mix');assert(a.allCards()[0].classList.contains('mixCard'));assert.equal(a.allCards()[0].querySelector('.badge').textContent,'В ЭФИРЕ');assert.equal(a.allCards()[0].children.length,3);assert.equal(a.get('album').textContent,'Нет альбома');
 a.run('playLive()');await flush();assert.equal(a.get('audio').src,'/listen?quality=320');
 await a.allCards()[0].onclick();await flush();assert.equal(a.run('channel'),'mix');assert.equal(a.get('audio').src,'/listen/mix?quality=320');assert.equal(a.doc.body.dataset.role,'guest');assert.equal(a.get('seek').disabled,true);assert.equal(a.get('next').disabled,true);assert.equal(a.doc.body.dataset.stationPicker,'true');assert.equal(a.loc.href,'/?channel=mix&from=main');assert.equal(a.storage.arMixKey,undefined);assert.equal(a.storage.arKey,'admin');assert.equal(a.calls.filter(c=>c[1]==='POST').length,0);
 assert.equal(a.get('album').textContent,'Mix Album');a.get('quality').onclick();assert.equal(a.get('qualityMenu').hidden,false);assert.equal(a.get('quality320').hidden,false);assert.equal(a.get('quality320')['aria-pressed'],'true');a.get('quality192').onclick();await flush();assert.equal(a.get('qualityMenu').hidden,true);assert.equal(a.get('audio').src,'/listen/mix?quality=192');assert.equal(a.local.arQuality,'192');
 await a.get('stations').onclick();await flush();assert.equal(a.allCards()[0]['aria-current'],'true');await a.allCards().find(x=>x.dataset.id==='aaaa').onclick();await flush();assert.equal(a.run('channel'),'main');assert.equal(a.get('audio').src,'/listen?quality=192');assert.equal(a.calls.filter(c=>c[1]==='POST').length,0);assert.equal(a.doc.body.dataset.role,'admin');
 await a.get('stations').onclick();await a.allCards()[0].onclick();await flush();await a.get('stations').onclick();await a.allCards().find(x=>x.dataset.id==='bbbb').onclick();await flush();assert.equal(a.run('channel'),'main');assert.equal(a.calls.filter(c=>c[1]==='POST').length,1);assert.deepEqual(a.calls.find(c=>c[1]==='POST'),['/station?id=bbbb','POST','admin']);
 a.run('pauseLocal()');a.stopMix();a.run('reconnect()');await flush();await a.get('stations').onclick();await a.allCards()[0].onclick();assert.equal(a.run('channel'),'main');assert.equal(a.allCards()[0].querySelector('.badge').textContent,'НЕ В ЭФИРЕ');assert.equal(a.get('audio').paused,true);
 a.startMix();a.run('reconnect()');await flush();await a.allCards()[0].onclick();await flush();assert.equal(a.run('channel'),'mix');assert.equal(a.get('audio').paused,true);a.get('quality128').onclick();assert.equal(a.get('audio').paused,true);assert.equal(a.local.arQuality,'128');a.run('playLive()');await flush();assert.equal(a.get('audio').src,'/listen/mix?quality=128');
 const long='Hate It Or Love It (G-Unit Remix) (Feat. The Game And Other Artists) Extended Edition';a.run('render({...data,current:{...data.current,title:'+JSON.stringify(long)+',album_tag:"The Massacre"}})');assert.equal(a.get('song').textContent,long);assert(parseFloat(a.get('song').style.fontSize)<48);assert.equal(a.get('album').textContent,'The Massacre');
 const reload=setup('?channel=mix&from=main','',{arKey:'admin',arMixKey:'mix-only'},{arQuality:'128'});await flush();assert.equal(reload.get('quality')['aria-label'],'Качество звука: 128 kb/s');assert.equal(reload.doc.body.dataset.stationPicker,'true');assert.equal(reload.calls[0][2],'admin');
 const guest=setup('?channel=mix','#mix-only',{arKey:'admin'});await flush();assert.equal(guest.doc.body.dataset.stationPicker,'false');assert.equal(guest.calls[0][2],'mix-only');assert.equal(guest.storage.arKey,'admin');assert.equal(guest.storage.arMixKey,'mix-only');
 const home=setup('','',{}, {}, {standalone:true});await flush()
 assert.equal(home.get('login').open,true);assert.equal(home.get('play').disabled,true)
 home.get('loginKey').value='https://radio.example/#invalid'
 await home.get('loginForm').onsubmit({preventDefault(){}})
 assert.match(home.get('loginError').textContent,/Неверный ключ/)
 assert.equal(home.cookies.main,undefined)
 home.get('loginKey').value='https://radio.example/#admin'
 await home.get('loginForm').onsubmit({preventDefault(){}})
 assert.equal(home.cookies.main,'admin');assert.equal(home.loc.href,'/');assert.equal(home.local.arScope,'main')
 assert.equal(home.storage.arKey,undefined);assert.equal(home.local.arSavedKey,undefined)
 const reopened=setup('','',{},home.local,{standalone:true,cookies:home.cookies});await flush()
 assert.equal(reopened.get('login').open,undefined);assert.equal(reopened.doc.body.dataset.role,'admin')
 assert.equal(reopened.calls[0][2],'')
 await reopened.run('logout()');assert.equal(reopened.cookies.main,undefined);assert.equal(reopened.local.arScope,undefined)
 const firstLink=setup('','#admin',{}, {},{standalone:true});await flush();await flush()
 assert.equal(firstLink.cookies.main,'admin');assert.equal(firstLink.storage.arKey,undefined)
 const migrate=setup('','',{}, {arSavedKey:'admin'});await flush();await flush()
 assert.equal(migrate.cookies.main,'admin');assert.equal(migrate.local.arSavedKey,undefined)
 const mixHome=setup('','',{}, {},{standalone:true});await flush()
 mixHome.get('loginKey').value='mix-only'
 await mixHome.get('loginForm').onsubmit({preventDefault(){}})
 assert.equal(mixHome.cookies.mix,'mix-only');assert.equal(mixHome.local.arScope,'mix');assert.equal(mixHome.loc.href,'/?channel=mix')
 const mixReopened=setup('','',{},mixHome.local,{standalone:true,cookies:mixHome.cookies});await flush()
 assert.equal(mixReopened.run('channel'),'mix');assert.equal(mixReopened.doc.body.dataset.role,'guest');assert.equal(mixReopened.doc.body.dataset.stationPicker,'false')
 const repeated=setup();await flush()
 assert.equal(repeated.get('repeat').disabled,false)
 assert.match(repeated.get('repeat')['aria-label'],/Повтор станции/)
 await repeated.get('repeat').onclick();await flush()
 assert.match(repeated.get('repeat')['aria-label'],/Повтор выключен/)
 await repeated.get('repeat').onclick();await flush()
 assert.match(repeated.get('repeat')['aria-label'],/Повтор трека/)
 assert.equal(repeated.get('upTitle').textContent,'Song')
 await repeated.get('repeat').onclick();await flush()
 assert.match(repeated.get('repeat')['aria-label'],/Повтор станции/)
 repeated.run('playLive()');await flush();await repeated.run('pollSpectrum()');await flush()
 assert(repeated.doc.body.classList.contains('playing'))
 const level=(app,i)=>Number(app.get('eq').children[i].style.transform.slice(7,-1))
 assert.deepEqual(Array.from(repeated.run('Array.from({length:7},(_,i)=>meterTarget(1,i))')),[1,.17,.22,.52,1,1,1])
 assert.deepEqual(Array.from(repeated.run('Array.from({length:7},(_,i)=>meterTarget(0,i))')),[0,0,0,0,0,0,0])
 assert(repeated.run('meterTarget(.7,0)')===1)
 assert(repeated.run('meterTarget(.55,6)')===1)
 assert.equal(repeated.frameCount(),1)
 repeated.run('drawSpectrum([.4,.8,.2,.4,.6,.3,.9])')
 repeated.frame();const first=level(repeated,0)
 assert(first>.50&&first<.63)
 repeated.frame();assert(level(repeated,0)>first&&level(repeated,0)<.63)
 const high=level(repeated,0)
 repeated.run('drawSpectrum([0,0,0,0,0,0,0])')
 repeated.frame();const falling=level(repeated,0)
 assert(falling<high&&falling>.3)
 repeated.frame();assert(level(repeated,0)<falling)
 repeated.run('drawSpectrum([1,1,1,1,1,1,1])')
 for(let i=0;i<8;i++)repeated.frame(1000/120)
 for(const i of [0,4,5,6])assert(level(repeated,i)>.99)
 assert(level(repeated,1)>.24&&level(repeated,1)<=.254)
 assert(level(repeated,2)>.28&&level(repeated,2)<=.299)
 assert(level(repeated,3)>.56&&level(repeated,3)<=.569)
 for(let i=0;i<70;i++)repeated.frame(1000/120)
 assert(level(repeated,0)<.11) // a stale spectrum fades to silence
 assert.equal(repeated.frameCount(),1)
 repeated.run('pauseLocal()')
 assert.equal(repeated.get('eq').children[0].style.transform,'scaleY(0.1)')
 assert.equal(repeated.doc.body.classList.contains('playing'),false)
 assert.equal(repeated.frameCount(),0)
 const prevCount=repeated.calls.length;await repeated.run('pollSpectrum()');assert.equal(repeated.calls.length,prevCount)
 assert.equal(guest.get('repeat').disabled,true)
 assert.equal(mixReopened.get('repeat').disabled,true)
 const native=setup('', '#admin', {}, {arBuffer:'on'}, {native:true});await flush()
 native.run('playLive()');await flush()
 assert.equal(native.get('audio').src,'/listen?quality=320')
 assert.equal(native.local.arBuffer,undefined)
 native.get('quality128').onclick();await flush()
 assert.equal(native.get('audio').src,'/listen?quality=128')
 native.run('pauseLocal()');assert.equal(native.get('audio').paused,true)
 const fast=setup('', '#admin', {}, {}, {streaming:true});await flush()
 fast.run('playLive()');await flush()
 fast.frame();assert(level(fast,6)>.8&&level(fast,6)<1)
 fast.frame();assert(level(fast,6)>.95)
 assert.equal(fast.calls.filter(c=>c[0]==='/spectrum/live').length,1)
 assert.equal(fast.calls.filter(c=>c[0]==='/spectrum').length,0)
 fast.run('pauseLocal()')
 assert.equal(fast.get('eq').children[6].style.transform,'scaleY(0.1)')
 const controls=setup();await flush()
 assert.equal(controls.get('skipBack').disabled,false)
 assert.equal(controls.get('skipForward').disabled,false)
 await controls.get('skipForward').onclick();await flush()
 assert(controls.calls.some(c=>c[0]==='/seek?id=seek&position=25'&&c[1]==='POST'))
 await controls.get('skipBack').onclick();await flush()
 assert(controls.calls.some(c=>c[0]==='/seek?id=seek&position=0'&&c[1]==='POST'))
 controls.run('render({...data,position:55})')
 await controls.get('skipForward').onclick();await flush()
 assert(controls.calls.some(c=>c[0]==='/seek?id=seek&position=60'&&c[1]==='POST'))
 controls.run('render({...data,fade:true})')
 assert.equal(controls.get('skipBack').disabled,true)
 const seeks=controls.calls.filter(c=>c[0].startsWith('/seek?')).length
 await controls.get('skipForward').onclick();assert.equal(controls.calls.filter(c=>c[0].startsWith('/seek?')).length,seeks)
 assert.equal(guest.get('skipBack').disabled,true)
 assert.equal(mixReopened.get('skipForward').disabled,true)
 await mixReopened.get('skipForward').onclick()
 assert.equal(mixReopened.calls.filter(c=>c[0].startsWith('/seek?')).length,0)
 controls.get('more').onclick()
 const menu=controls.get('list').children.find(e=>e.classList.contains('menuActions'))
 assert(menu);assert.deepEqual(menu.children.map(e=>e.textContent),['История','Очередь'])
 await menu.children[0].onclick();assert.equal(controls.get('heading').textContent,'История')
 controls.get('up').onclick();assert.equal(controls.get('heading').textContent,'Очередь')
 console.log('PASS: display-clock spectrum, stale data decay, 15-second seek limits/permissions and menu')
 console.log('PASS: three repeat modes, seven-band live meter data, direct MP3 in HLS-capable browsers, pause and role restrictions')
 console.log('PASS: standalone login, saved session, invalid key, logout, legacy migration and MIX scope');
 console.log('PASS: MIX pinned and marked; two-way local tuning; main station POST only when selecting another station; pause respected; stopped MIX; scoped tokens, quality switching and persistence, full title and actual album');
})().catch(e=>{console.error(e);process.exit(1)})


