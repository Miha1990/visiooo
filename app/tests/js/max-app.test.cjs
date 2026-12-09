const {test}=require('node:test');
const assert=require('node:assert/strict');
const {init}=require('../../static/max-app.js');

const id='c20ba373ab7846a7b4878b9b66f407ee';
function fixture({payload='',native=true,entry=true}={}){
 const status={textContent:'',hidden:true},fallback={hidden:true},listeners={};
 const share={dataset:{maxTitle:'Анна',maxLink:'https://max.ru/TestBot?startapp=card_'+id},addEventListener:(type,fn)=>listeners.share=fn};
 const browser={href:'https://visiooo.ru/c/anna',addEventListener:(type,fn)=>listeners.browser=fn};
 const start={href:'https://max.ru/TestBot',hidden:true,addEventListener:(type,fn)=>listeners.start=fn};
 const download={href:'https://visiooo.ru/c/anna/vcard',hasAttribute:key=>key==='data-save-contact',addEventListener:(type,fn)=>listeners.download=fn};
 const calls=[],app={initData:native?'signed-data':'',initDataUnsafe:{start_param:payload},
  shareMaxContent:async data=>{calls.push(['share',data]);return {status:'shared'};},
  openLink:url=>calls.push(['open',url]),openMaxLink:url=>calls.push(['start-bot',url]),downloadFile:async(...args)=>{calls.push(['download',...args]);return {status:'downloading'};}};
 const win={WebApp:app,location:{href:'https://visiooo.ru/max/app?ignored=1#WebAppData=test',hash:'#WebAppData=test',replace:url=>calls.push(['replace',url])}};
 const doc={querySelector:key=>({'[data-max-entry]':entry?{dataset:{maxCardBase:'/max/app'},querySelector:()=>status}:null,
  '[data-max-share-status]':status,'[data-max-share-fallback]':fallback,'[data-max-start-bot]':start})[key],
  querySelectorAll:key=>({'[data-max-share]':[share],'[data-max-browser]':[browser],'[data-max-start-bot]':[start],'a[data-save-contact],a[download]':[download]})[key]||[]};
 const click=async key=>{let prevented=false;await listeners[key]?.({preventDefault:()=>prevented=true});return prevented;};
 return {win,doc,app,calls,listeners,status,fallback,download,share,start,click};
}

test('launch opens the selected stable card and preserves Bridge data without query data',()=>{
 const f=fixture({payload:'card_'+id});init(f.win,f.doc);
 assert.deepEqual(f.calls,[['replace','https://visiooo.ru/max/cards/c20ba373-ab78-46a7-b487-8b9b66f407ee#WebAppData=test']]);
});

test('missing or hostile launch data never redirects',()=>{
 for(const payload of ['', 'https://evil.test', 'card_../../app/cards', 'card_'+id+'?edit=true', {card:id}]){
  const f=fixture({payload});init(f.win,f.doc);assert.deepEqual(f.calls,[]);
 }
});

test('ordinary browsers keep working native links without invoking MAX',()=>{
 const f=fixture({native:false,entry:false});init(f.win,f.doc);assert.deepEqual(f.listeners,{});
});

test('legacy markup never sends a bare text URL through the native API',async()=>{
 const f=fixture({entry:false});init(f.win,f.doc);assert.deepEqual(f.calls,[]);
 assert.equal(await f.click('share'),false);assert.deepEqual(f.calls,[]);
});

test('failed preview forwarding offers retry without sending a bare URL',async()=>{
 const f=fixture({entry:false});f.share.dataset.maxPrepare='/max/cards/id/share';
 f.win.fetch=async()=>({ok:true,json:async()=>({mid:'mid.preview',chatType:'DIALOG'})});
 f.app.shareMaxContent=()=>{throw Error('unsupported');};init(f.win,f.doc);
 await f.click('share');await f.click('share');assert.equal(f.status.hidden,false);assert.equal(f.fallback.hidden,true);assert.deepEqual(f.calls,[]);
});

test('missing native sharing API leaves share URL usable',async()=>{
 const f=fixture({entry:false});delete f.app.shareMaxContent;init(f.win,f.doc);assert.equal(await f.click('share'),false);
});

test('browser action opens canonical card externally and vCard uses HTTPS native download',async()=>{
 const f=fixture({entry:false});init(f.win,f.doc);
 assert.equal(await f.click('browser'),true);assert.equal(await f.click('download'),true);
 assert.deepEqual(f.calls,[['open','https://visiooo.ru/c/anna'],['download','https://visiooo.ru/c/anna/vcard','contact.vcf']]);
});

test('download failure falls back to original public URL, cancellation does not navigate',async()=>{
 const f=fixture({entry:false});init(f.win,f.doc);
 f.app.downloadFile=async()=>({status:'cancelled'});await f.click('download');assert.match(f.win.location.href,/\/max\/app/);
 f.app.downloadFile=()=>{throw Error('unsupported');};await f.click('download');assert.equal(f.win.location.href,f.download.href);
});

test('HTTP development download uses regular browser handling',async()=>{
 const f=fixture({entry:false});f.download.href='http://localhost/c/anna/vcard';init(f.win,f.doc);
 assert.equal(await f.click('download'),false);assert.deepEqual(f.calls,[]);
});

test('share link opens preparation view while preserving MAX session fragment',()=>{
 const f=fixture({payload:'share_'+id});init(f.win,f.doc);
 assert.deepEqual(f.calls,[['replace','https://visiooo.ru/max/cards/c20ba373-ab78-46a7-b487-8b9b66f407ee?share=1#WebAppData=test']]);
});

test('rich preparation sends signed data only; second user click forwards image message',async()=>{
 const f=fixture({entry:false});f.share.dataset.maxPrepare='/max/cards/id/share';
 let request;
 f.win.fetch=async(url,options)=>{request={url,options};return {ok:true,json:async()=>({mid:'mid.image-with-button',chatType:'DIALOG'})};};
 init(f.win,f.doc);assert.equal(request,undefined);
 await f.click('share');assert.deepEqual(f.calls,[]);
 assert.equal(request.url,'/max/cards/id/share');assert.equal(request.options.credentials,'omit');
 assert.deepEqual(JSON.parse(request.options.body),{initData:'signed-data'});
 assert.equal(f.share.textContent,'Отправить карточку');
 await f.click('share');assert.deepEqual(f.calls,[['share',{mid:'mid.image-with-button',chatType:'DIALOG'}]]);
});

test('double clicks during image preparation do not duplicate API requests',async()=>{
 const f=fixture({entry:false});f.share.dataset.maxPrepare='/max/cards/id/share';
 let finish,count=0;f.win.fetch=()=>{count++;return new Promise(resolve=>finish=resolve);};
 init(f.win,f.doc);const pending=f.click('share');await f.click('share');assert.equal(count,1);
 finish({ok:true,json:async()=>({mid:'mid.one',chatType:'DIALOG'})});await pending;assert.deepEqual(f.calls,[]);
});

test('preparation brings the send action into view and focuses it',async()=>{
 const f=fixture({entry:false});f.share.dataset.maxPrepare='/max/cards/id/share';
 let scrolled=0,focused=0;
 f.share.scrollIntoView=()=>scrolled++;f.share.focus=()=>focused++;
 f.win.fetch=async()=>({ok:true,json:async()=>({mid:'mid.ready',chatType:'DIALOG'})});
 init(f.win,f.doc);await f.click('share');
 assert.equal(scrolled,1);assert.equal(focused,1);
 assert.match(f.status.textContent,/Нажмите «Отправить карточку»/);
 assert.equal(f.calls.length,0);
});

test('send invokes Bridge in the click and reports sharing or cancellation',async()=>{
 for(const status of ['shared','cancelled']){
  const f=fixture({entry:false});f.share.dataset.maxPrepare='/max/cards/id/share';
  f.win.fetch=async()=>({ok:true,json:async()=>({mid:'mid.ready',chatType:'DIALOG'})});
  let invoked=false,finish;
  f.app.shareMaxContent=()=>{invoked=true;return new Promise(resolve=>finish=resolve);};
  init(f.win,f.doc);await f.click('share');
  const sending=f.click('share');assert.equal(invoked,true);
  finish({status});await sending;
  assert.equal(f.share.textContent,'Отправить карточку');
  assert.match(f.status.textContent,status==='shared'?/отправлена/:/отменена/);
 }
});

test('Bridge rejection without an Error still shows retry and keeps prepared photo',async()=>{
 const f=fixture({entry:false});f.share.dataset.maxPrepare='/max/cards/id/share';
 let requests=0;
 f.win.fetch=async()=>{requests++;return {ok:true,json:async()=>({mid:'mid.ready',chatType:'DIALOG'})};};
 f.app.shareMaxContent=()=>Promise.reject(null);
 init(f.win,f.doc);await f.click('share');await f.click('share');
 assert.equal(f.status.hidden,false);assert.match(f.status.textContent,/ещё раз/);
 f.app.shareMaxContent=async()=>({status:'shared'});await f.click('share');
 assert.equal(requests,1);assert.match(f.status.textContent,/отправлена/);
});

test('preview preparation errors show a retry without exposing text URL fallback',async()=>{
 const f=fixture({entry:false});f.share.dataset.maxPrepare='/max/cards/id/share';
 f.win.fetch=async()=>({ok:false,json:async()=>({error:'Ошибка MAX',code:'max_http_502'})});init(f.win,f.doc);
 await f.click('share');assert.equal(f.status.textContent,'Ошибка MAX');assert.equal(f.fallback.hidden,true);
 assert.equal(f.share.textContent,'Подготовить карточку');assert.deepEqual(f.calls,[]);
});

test('first missing dialog opens bot automatically once, then preparation resumes after Start',async()=>{
 const f=fixture({entry:false});f.share.dataset.maxPrepare='/max/cards/id/share';
 let started=false;
 f.win.fetch=async()=>started?{ok:true,json:async()=>({mid:'mid.clickable',chatType:'DIALOG'})}:{ok:false,json:async()=>({code:'start_bot'})};
 init(f.win,f.doc);await f.click('share');
 assert.deepEqual(f.calls,[['start-bot','https://max.ru/TestBot']]);assert.equal(f.start.hidden,false);
 assert.equal(f.share.textContent,'Продолжить отправку');
 await f.click('share');assert.equal(f.calls.length,1,'does not repeatedly pull the user out of the card');
 started=true;await f.click('share');assert.equal(f.share.textContent,'Отправить карточку');
 await f.click('share');assert.deepEqual(f.calls[1],['share',{mid:'mid.clickable',chatType:'DIALOG'}]);
});

test('failed automatic bot opening leaves a direct bot link usable',async()=>{
 const f=fixture({entry:false});f.share.dataset.maxPrepare='/max/cards/id/share';
 f.app.openMaxLink=()=>{throw Error('unsupported');};
 f.win.fetch=async()=>({ok:false,json:async()=>({code:'start_bot'})});init(f.win,f.doc);
 await f.click('share');assert.equal(f.start.hidden,false);assert.equal(f.share.textContent,'Продолжить отправку');
});

test('opening app from bot after Start restores pending card without storing signed data',async()=>{
 const f=fixture({entry:false}),values=new Map();
 const storage={getItem:key=>values.get(key),setItem:(key,value)=>values.set(key,value),removeItem:key=>values.delete(key)};
 f.win.localStorage=storage;f.share.dataset.maxPrepare='/max/cards/c20ba373-ab78-46a7-b487-8b9b66f407ee/share';
 f.win.fetch=async()=>({ok:false,json:async()=>({code:'start_bot'})});init(f.win,f.doc);await f.click('share');
 assert.equal(values.size,1);assert.ok(![...values.values()][0].includes('signed-data'));
 const reopened=fixture();reopened.win.localStorage=storage;init(reopened.win,reopened.doc);
 assert.deepEqual(reopened.calls,[['replace','https://visiooo.ru/max/cards/c20ba373-ab78-46a7-b487-8b9b66f407ee?share=1#WebAppData=test']]);
 f.win.fetch=async()=>({ok:true,json:async()=>({mid:'mid.prepared',chatType:'DIALOG'})});await f.click('share');assert.equal(values.size,0);
});

test('expired pending card, another MAX user or malformed saved data never redirects',()=>{
 for(const saved of [{card:id,expires:Date.now()-1,user:''},{card:id,expires:Date.now()+60000,user:'another-user'},
  {card:'https://evil.test',expires:Date.now()+60000,user:''}]){
  const f=fixture();f.win.localStorage={getItem:()=>JSON.stringify(saved)};init(f.win,f.doc);assert.deepEqual(f.calls,[]);
 }
});

test('old MAX without preview sharing asks for update without sending a bare URL',async()=>{
 const f=fixture({entry:false});f.share.dataset.maxPrepare='/max/cards/id/share';delete f.app.shareMaxContent;
 f.win.fetch=()=>assert.fail('Must not prepare an unshareable message');init(f.win,f.doc);
 await f.click('share');assert.equal(f.status.hidden,false);assert.equal(f.fallback.hidden,true);
});
