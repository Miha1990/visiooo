const test=require('node:test'), assert=require('node:assert/strict'), vm=require('node:vm'), fs=require('node:fs'), path=require('node:path');
const code=fs.readFileSync(path.join(__dirname,'../../static/push-worker.js'),'utf8');
function worker(config={workspace:'account',preferences:{visits:true,unique:true,chat:true}}) {
  const handlers={}, shown=[], opened=[], navigated=[];
  const self={location:{origin:'https://visiooo.test'},registration:{showNotification:async(...args)=>shown.push(args)},
    clients:{claim:async()=>{},matchAll:async()=>[],openWindow:async url=>opened.push(url)},skipWaiting:async()=>{},addEventListener:(name,fn)=>handlers[name]=fn};
  vm.runInNewContext(code,{self,URL,fetch:async()=>({ok:!!config,json:async()=>config})});
  async function push(data) {let wait;handlers.push({data:{json:()=>data},waitUntil:p=>wait=p});await wait;}
  async function click(url) {let wait;handlers.notificationclick({notification:{close(){},data:{url,workspace:'account'}},waitUntil:p=>wait=p});await wait;}
  return {handlers,shown,opened,self,push,click};
}
test('push displays only for the active account and selected event',async()=>{
  const w=worker();await w.push({workspace:'account',kind:'chat',title:'Message',body:'New chat',url:'/app/chats'});assert.equal(w.shown.length,1);
  await w.push({workspace:'other',kind:'chat',title:'Private'});assert.equal(w.shown.length,1);
  const off=worker({workspace:'account',preferences:{chat:false}});await off.push({workspace:'account',kind:'chat'});assert.equal(off.shown.length,0);
  const logout=worker(null);await logout.push({workspace:'account',kind:'test'});assert.equal(logout.shown.length,0);
});
test('notification opens a private account route and rejects outside navigation',async()=>{
  const w=worker();await w.click('https://evil.test/app/chats');assert.equal(w.opened.length,0);
  await w.click('/accounts/logout');assert.equal(w.opened.length,0);
  await w.click('/app/chats?thread=abc');assert.deepEqual(w.opened,['https://visiooo.test/app/chats?thread=abc']);
});
test('push worker does not intercept requests or cache private HTML',()=>{
  const w=worker();assert.equal(w.handlers.fetch,undefined);assert.equal(typeof w.handlers.install,'function');
});
test('appointment reminders expire before display and respect the reminder preference',async()=>{
  const w=worker({workspace:'account',preferences:{booking:true,reminder:true}});
  const data={workspace:'account',kind:'reminder',title:'Appointment'};
  await w.push({...data,expiresAt:new Date(Date.now()-60000).toISOString()});
  await w.push({...data,expiresAt:'invalid'});
  assert.equal(w.shown.length,0);
  await w.push({...data,expiresAt:new Date(Date.now()+60000).toISOString()});
  assert.equal(w.shown.length,1);
  const off=worker({workspace:'account',preferences:{reminder:false}});
  await off.push({...data,expiresAt:new Date(Date.now()+60000).toISOString()});
  assert.equal(off.shown.length,0);
});
test('explicit logout disconnects only this subscription and still logs out after failure',async()=>{
  const code=fs.readFileSync(path.join(__dirname,'../../static/push-session.js'),'utf8');
  for(const fails of [false,true]) {
    let handler,submitted=0,closed=0;const calls=[];
    const form={addEventListener:(name,fn)=>handler=fn,querySelector:()=>({value:'csrf'}),requestSubmit:()=>submitted++};
    const reg={pushManager:{getSubscription:async()=>({endpoint:'https://fcm.googleapis.com/device'})},getNotifications:async()=>[{close:()=>closed++}]};
    vm.runInNewContext(code,{document:{querySelectorAll:()=>[form]},navigator:{serviceWorker:{getRegistration:async()=>{if(fails)throw Error('offline');return reg;}}},
      fetch:async(...args)=>{calls.push(args);return {ok:true};},setTimeout:()=>0});
    await handler({preventDefault(){}});
    assert.equal(submitted,1);
    if(!fails){assert.equal(closed,1);assert.equal(calls[0][0],'/app/push/subscription');assert.equal(JSON.parse(calls[0][1].body).operation,'unsubscribe');}
  }
});
