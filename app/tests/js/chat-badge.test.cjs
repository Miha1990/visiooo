const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const code=fs.readFileSync(path.join(__dirname,'../../static/card-chat-badge.js'),'utf8');
async function setup(){
  const badge={hidden:true,textContent:''},attrs={},handlers={},windowHandlers={};
  const link={dataset:{chatWaiting:'/app/chats/data?summary=1'},querySelector:()=>badge,getAttribute:()=>'/app/chats',setAttribute:(k,v)=>attrs[k]=v};
  let response={unreadCount:3,attentionCount:5},status=200,calls=0,poll;
  const document={hidden:false,querySelector:()=>link,addEventListener:(k,fn)=>handlers[k]=fn};
  vm.runInNewContext(code,{document,window:{addEventListener:(k,fn)=>windowHandlers[k]=fn},fetch:async()=>{calls++;return {ok:status===200,status,json:async()=>response};},setInterval:fn=>{poll=fn;}});
  await new Promise(resolve=>setImmediate(resolve));
  return {badge,attrs,link,document,handlers,windowHandlers,get calls(){return calls;},async update(count,nextStatus=200){response={unreadCount:count,attentionCount:5};status=nextStatus;await poll();}};
}
test('badge counts unread messages, links to them and clears even if replies are still pending',async()=>{
  const s=await setup();assert.equal(s.badge.textContent,'3');assert.equal(s.badge.hidden,false);
  assert.equal(s.attrs.href,'/app/chats?status=UNREAD');
  await s.update(0);assert.equal(s.badge.hidden,true);assert.equal(s.attrs['aria-label'],'Диалоги аккаунта');assert.equal(s.attrs.href,'/app/chats');
  await s.update(2);assert.equal(s.badge.textContent,'2');assert.equal(s.badge.hidden,false);
});
test('large counts fit the tile while the accessible label keeps the full number',async()=>{
  const s=await setup();await s.update(102);assert.equal(s.badge.textContent,'99+');assert.match(s.attrs['aria-label'],/102/);
});
test('polling pauses in background and permission removal hides the tile',async()=>{
  const s=await setup();s.document.hidden=true;await s.update(5);assert.equal(s.calls,1);
  s.document.hidden=false;await s.update(0,404);assert.equal(s.link.hidden,true);
  assert.equal(typeof s.windowHandlers.pageshow,'function');assert.equal(typeof s.windowHandlers.online,'function');
});
