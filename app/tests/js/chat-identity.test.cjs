const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../../static/card-chat-identity.js'),'utf8');
function identity(storage){
  const window={VisioooChat:{},localStorage:storage};
  vm.runInNewContext(source,{window});
  return window.VisioooChat.visitorIdentity;
}
const store=()=>{const values=new Map();return {getItem:k=>values.get(k)||null,setItem:(k,v)=>values.set(k,v)};};

test('a later webview opening restores the same account credential from browser storage',()=>{
  const storage=store(),first=identity(storage)('account-1');
  assert.equal(first.headers()['X-Chat-Recovery'],undefined);
  first.remember('signed-recovery');
  const reopened=identity(storage)('account-1');
  assert.equal(reopened.headers()['X-Chat-Recovery'],'signed-recovery');
  assert.equal(identity(storage)('account-2').headers()['X-Chat-Recovery'],undefined);
});

test('blocked storage keeps cookie-based chat usable and credentials in memory for the opening',()=>{
  const session=identity({getItem(){throw Error('disabled');},setItem(){throw Error('disabled');}})('account');
  session.remember('signed');assert.equal(session.headers()['X-Chat-Recovery'],'signed');
  session.remember(undefined);session.remember('x'.repeat(2049));assert.equal(session.headers()['X-Chat-Recovery'],'signed');
});

test('renewal is saved but unchanged polls do not write storage repeatedly',()=>{
  let writes=0;const storage={getItem:()=>'',setItem(){writes++;}};
  const session=identity(storage)('account');
  session.remember('first');session.remember('first');assert.equal(writes,1);
  session.remember('renewed');assert.equal(writes,2);
});

test('MAX launch data comes from the live Bridge and is never persisted as a device credential',()=>{
  const saved=[],window={VisioooChat:{},WebApp:{initData:'signed-max-user'},
    localStorage:{getItem:()=>'',setItem:(key,value)=>saved.push(value)}};
  vm.runInNewContext(source,{window});
  const session=window.VisioooChat.visitorIdentity('account');
  assert.equal(session.headers()['X-Chat-Max-Init-Data'],'signed-max-user');
  window.WebApp.initData='renewed-launch';
  assert.equal(session.headers()['X-Chat-Max-Init-Data'],'renewed-launch');
  session.remember('encrypted-recovery');
  assert.deepEqual(saved,['encrypted-recovery']);
});

test('chat requests preserve recovery headers on sends and still include CSRF and same-origin credentials',async()=>{
  const calls=[],window={};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../../static/card-chat-common.js'),'utf8'),{
    window,document:{cookie:'csrftoken=csrf-value'},URL,
    fetch:async(url,options)=>{calls.push({url,options});return {ok:true,json:async()=>({ok:true})};},
  });
  await window.VisioooChat.request('/c/card/chat',undefined,{headers:{'X-Chat-Recovery':'signed'}});
  await window.VisioooChat.request('/c/card/chat',{message:'Hello'},{headers:{'X-Chat-Recovery':'signed'}});
  for(const {url,options} of calls){
    assert.equal(url,'/c/card/chat');assert.equal(options.headers['X-Chat-Recovery'],'signed');
    assert.equal(options.credentials,'same-origin');assert.equal(options.cache,'no-store');
  }
  assert.equal(calls[1].options.headers['X-CSRFToken'],'csrf-value');
  assert.equal(calls[1].options.headers['Content-Type'],'application/json');
});

test('non-JSON server errors identify rejected sessions and preserve the HTTP status',async()=>{
  const window={};let status=403,body=null;
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../../static/card-chat-common.js'),'utf8'),{
    window,document:{cookie:''},URL,fetch:async()=>({ok:false,status,json:async()=>{if(body)return body;throw Error('HTML');}}),
  });
  await assert.rejects(window.VisioooChat.request('/chat',{message:'Hello'}),e=>e.status===403&&/сеанс чата.*403/.test(e.message));
  status=502;
  await assert.rejects(window.VisioooChat.request('/chat'),e=>e.status===502&&/HTTP 502/.test(e.message));
  status=403;body={error:'Откройте визитку заново внутри MAX'};
  await assert.rejects(window.VisioooChat.request('/chat'),e=>e.message===body.error);
});

test('public widget sends saved recovery on its first load and hides the name prompt for a restored thread',async()=>{
  const storage=store();identity(storage)('42').remember('saved-recovery');
  const nodes=new Map(),calls=[];
  const element=()=>({dataset:{},events:{},hidden:false,value:'',scrollHeight:100,clientHeight:100,scrollTop:0,
    style:{setProperty(){}},classList:{toggle(){}},addEventListener(k,f){this.events[k]=f;},setAttribute(){},focus(){},
    getClientRects:()=>[{}],getBoundingClientRect:()=>({top:100,bottom:150,right:100,left:50})});
  const get=key=>{if(!nodes.has(key))nodes.set(key,element());return nodes.get(key);};
  get('[data-chat-compose]').querySelector=key=>get('compose-'+key);
  const root={...element(),dataset:{publicChat:'/c/card/chat',chatAccount:'42'},querySelector:get};
  const C={node:element,sendStatus:()=>()=>{},refreshDates(){},messages(){},error(){},statusLabels:{BOT:'Помощник'},
    pollUrl:url=>url,async request(url,body,options){
      calls.push({url,body,options});
      return {id:calls.length===1?'restored-thread':null,name:'Посетитель',status:'BOT',lastSeq:calls.length===1?2:0,messages:[],unreadCount:0,
        bot:{title:'Помощник',welcome:'Привет'},visitorRecoveryToken:'renewed-recovery'};
    }};
  const window={VisioooChat:C,localStorage:storage,innerHeight:900,addEventListener(){}};
  const context={window,document:{hidden:false,querySelector:()=>root,querySelectorAll:()=>[],addEventListener(){}},
    setTimeout(){},setInterval(){},requestAnimationFrame:()=>1,matchMedia:()=>({matches:false})};
  vm.runInNewContext(source,context);
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../../static/card-chat-public.js'),'utf8'),context);
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(calls[0].options.headers['X-Chat-Recovery'],'saved-recovery');
  assert.equal(get('[data-chat-name-label]').hidden,true);
  assert.equal(identity(storage)('42').headers()['X-Chat-Recovery'],'renewed-recovery');
  get('[data-chat-launcher]').events.click();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(get('[data-chat-name-label]').hidden,false,'a different identity must not retain the old conversation UI');
});
