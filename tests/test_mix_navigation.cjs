const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const src=fs.readFileSync(require('node:path').join(__dirname,'../src/mobile_page.py'),'utf8').split('<script>')[1].split('</script>')[0];
function setup(search='', hash='#admin', session={}){
 const calls=[],keys={...session},loc={hostname:'127.0.0.1',protocol:'http:',search,hash,href:'http://127.0.0.1/'+search};
 const book={}; let allowMix=true, mainActive='aaaa', mainFade=false;
 class El{
  constructor(tag='div'){this.tag=tag;this.children=[];this.dataset={};this.style={setProperty(){}};this._classes=new Set();this.classList={add:(...x)=>x.forEach(v=>this._classes.add(v)),remove:(...x)=>x.forEach(v=>this._classes.delete(v)),toggle:(x,on)=>on===undefined?(this._classes.has(x)?!this._classes.delete(x):(this._classes.add(x),true)):(on?(this._classes.add(x),true):(this._classes.delete(x),false)),contains:x=>this._classes.has(x)};this.value='';this.textContent='';this.paused=true;this.ended=false;this.error=null;this.isConnected=true}
  set className(v){this._classes=new Set(v.split(/\s+/).filter(Boolean))} get className(){return [...this._classes].join(' ')}
  append(...x){this.children.push(...x)} replaceChildren(...x){this.children=x} insertBefore(a,b){this.children.splice(this.children.indexOf(b),0,a)} insertAdjacentHTML(){} setAttribute(k,v){this[k]=v} addEventListener(){} querySelector(s){return this.children.find(x=>x.classList?.contains(s.slice(1)))||null} querySelectorAll(){return []} showModal(){this.open=true} close(){if(this.open){this.open=false;this.onclose?.()}} removeAttribute(s){delete this[s]} load(){this.paused=true} pause(){this.paused=true;this.onpause?.()} play(){this.paused=false;this.onplaying?.();return Promise.resolve()}
 }
 const get=k=>book[k]??=new El();const allCards=()=>get('list').children.find(x=>x.classList.contains('cards'))?.children||[];
 const doc={body:new El(),hidden:false,getElementById:get,querySelector:s=>get(s),querySelectorAll:s=>s==='.card'?allCards():[],createElement:t=>new El(t),addEventListener(){}};
 const rows=[{id:'mix',name:'ArtistRadio MIX',category:'Прямой эфир',channel:'mix',count:12},{id:'aaaa',name:'A',count:1},{id:'bbbb',name:'B',count:1}];
 const storage={...keys,removeItem(k){delete this[k]}};
 const status=(mix,admin)=>({role:mix?'guest':admin?'admin':'guest',station_picker:admin,live:mix?allowMix:true,running:allowMix,station:mix?'ArtistRadio MIX':mainActive==='aaaa'?'A Radio':'B Radio',current:{title:mix?'Random':'Song',artist:'Test',duration:60},queue:[],position:10,seekable:!mix&&admin,seek_id:'seek',active:mix?undefined:mainActive,main_active:admin?mainActive:undefined,main_live:admin?true:undefined,main_pending:null,main_fade:mainFade,mix_live:admin?allowMix:undefined,mix_running:admin?allowMix:undefined});
 const ctx=vm.createContext({document:doc,location:loc,history:{replaceState(a,b,path){loc.search=path.split('?')[1]||'';loc.hash='';loc.href=path}},sessionStorage:storage,localStorage:{removeItem(k){delete this[k]}},window:{addEventListener(){}},navigator:{},performance,AbortController,URL,URLSearchParams,Math,console,confirm:()=>true,setTimeout:()=>0,clearTimeout(){},setInterval:()=>0,clearInterval(){},fetch:async(url,opt)=>{
  calls.push([url,opt.method,opt.headers['X-ArtistRadio']]);const u=new URL(url,'http://127.0.0.1'),mix=u.searchParams.get('channel')==='mix',admin=opt.headers['X-ArtistRadio']==='admin';
  let body={},code=200;if(u.pathname==='/status')body=status(mix,admin);else if(u.pathname==='/stations')body=rows;else if(u.pathname==='/station'){assert(!mix);assert(admin);mainActive=u.searchParams.get('id');code=202}else if(u.pathname==='/portrait'||u.pathname==='/cover')code=404;else if(u.pathname==='/favorites')body={songs:[],version:'1'};return {ok:code<400,status:code,json:async()=>body};
 }});
 vm.runInContext(src,ctx);const run=code=>vm.runInContext(code,ctx);
 return{run,calls,loc,book,allCards,storage,get,doc,stopMix(){allowMix=false},startMix(){allowMix=true},setFade(v){mainFade=v}};
}
const flush=()=>new Promise(r=>setImmediate(r));
(async()=>{
 const a=setup();await flush();assert.equal(a.doc.body.dataset.stationPicker,'true');await a.get('stations').onclick();await flush();
 assert.equal(a.allCards()[0].dataset.id,'mix');assert(a.allCards()[0].classList.contains('mixCard'));assert.equal(a.allCards()[0].querySelector('.badge').textContent,'В ЭФИРЕ');
 a.run('playLive()');await flush();assert.equal(a.get('audio').src,'/listen');
 await a.allCards()[0].onclick();await flush();assert.equal(a.run('channel'),'mix');assert.equal(a.get('audio').src,'/listen/mix');assert.equal(a.doc.body.dataset.role,'guest');assert.equal(a.get('seek').disabled,true);assert.equal(a.get('next').disabled,true);assert.equal(a.doc.body.dataset.stationPicker,'true');assert.equal(a.loc.href,'/?channel=mix&from=main');assert.equal(a.storage.arMixKey,undefined);assert.equal(a.storage.arKey,'admin');assert.equal(a.calls.filter(c=>c[1]==='POST').length,0);
 await a.get('stations').onclick();await flush();assert.equal(a.allCards()[0]['aria-current'],'true');await a.allCards().find(x=>x.dataset.id==='aaaa').onclick();await flush();assert.equal(a.run('channel'),'main');assert.equal(a.get('audio').src,'/listen');assert.equal(a.calls.filter(c=>c[1]==='POST').length,0);assert.equal(a.doc.body.dataset.role,'admin');
 await a.get('stations').onclick();await a.allCards()[0].onclick();await flush();await a.get('stations').onclick();await a.allCards().find(x=>x.dataset.id==='bbbb').onclick();await flush();assert.equal(a.run('channel'),'main');assert.equal(a.calls.filter(c=>c[1]==='POST').length,1);assert.deepEqual(a.calls.find(c=>c[1]==='POST'),['/station?id=bbbb','POST','admin']);
 a.run('pauseLocal()');a.stopMix();a.run('reconnect()');await flush();await a.get('stations').onclick();await a.allCards()[0].onclick();assert.equal(a.run('channel'),'main');assert.equal(a.allCards()[0].querySelector('.badge').textContent,'НЕ В ЭФИРЕ');assert.equal(a.get('audio').paused,true);
 a.startMix();a.run('reconnect()');await flush();await a.allCards()[0].onclick();await flush();assert.equal(a.run('channel'),'mix');assert.equal(a.get('audio').paused,true);
 const reload=setup('?channel=mix&from=main','',{arKey:'admin',arMixKey:'mix-only'});await flush();assert.equal(reload.doc.body.dataset.stationPicker,'true');assert.equal(reload.calls[0][2],'admin');
 const guest=setup('?channel=mix','#mix-only',{arKey:'admin'});await flush();assert.equal(guest.doc.body.dataset.stationPicker,'false');assert.equal(guest.calls[0][2],'mix-only');assert.equal(guest.storage.arKey,'admin');assert.equal(guest.storage.arMixKey,'mix-only');
 console.log('PASS: MIX pinned and marked; two-way local tuning; main station POST only when selecting another station; pause respected; stopped MIX; scoped tokens and reload');
})().catch(e=>{console.error(e);process.exit(1)})
