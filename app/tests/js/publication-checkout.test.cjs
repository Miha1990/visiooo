const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
function setup({active=false,payment='pending',save=true,sdk=true,renderError=false}={}){
 const events={},callbacks={},calls=[],timers=new Map(),scripts=[],dialogEvents={},documentEvents={},bodies=[];let saves=0,checked='pending',widgetOptions,observer,timerId=0;
 const control=()=>({hidden:false,disabled:false,textContent:'',addEventListener(type,fn){this[type]=fn;}});
 const submit=control(),check=control(),message=control(),container={id:'payment-form',hidden:true},plans=control(),chosen={value:'initial-token'},status=control();
 const dialog={open:true,addEventListener(name,fn){dialogEvents[name]=fn;}};
 const form={action:'/publish',dataset:{paymentRequired:active?'false':'true',checkoutUrl:'/checkout'},elements:{namedItem:()=>({value:'csrf'})},valid:true,
  checkValidity(){return this.valid;},reportValidity(){},closest:()=>dialog,addEventListener(type,fn){events[type]=fn;},querySelector:s=>({'[data-publication-submit]':submit,'[data-payment-check]':check,'[data-publication-message]':message,'[data-publication-widget]':container,'[data-publication-plans]':plans,'input[name="token"]:checked':chosen})[s]};
 const editor={saveForPublication:async()=>{saves++;return save;}};
 class Widget{constructor(options){widgetOptions=options;}on(name,fn){callbacks[name]=fn;}async render(){if(renderError)throw Error('Widget render failed');}destroy(){}}
 const document={hidden:false,head:{append:script=>scripts.push(script)},createElement:()=>({remove(){}}),addEventListener(name,fn){documentEvents[name]=fn;},querySelector:s=>s==='[data-inline-publication]'?form:s==='.editor .status'?status:null,getElementById:()=>editor};
 const window=sdk?{YooMoneyCheckoutWidget:Widget}:{};
 const fetch=async(url,options)=>{calls.push(url);bodies.push(options.body);const result=url==='/checkout'?{status:payment,confirmation_token:'ct-token',check_url:'/check',retry_token:'retry-token'}:url==='/check'?{status:checked}:{published:true,url:'/c/test'};return {ok:true,text:async()=>JSON.stringify(result)};};
 vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../../static/publication-checkout.js'),'utf8'),{document,window,fetch,MutationObserver:class{constructor(fn){observer=fn;}observe(){}},FormData:class{constructor(source){this.token=source&&!plans.disabled?chosen.value:null;}},setTimeout:fn=>{timers.set(++timerId,fn);return timerId;},clearTimeout:id=>timers.delete(id)});
 return {form,submit,check,message,plans,chosen,calls,callbacks,container,scripts,bodies,timers,window,Widget,get saves(){return saves;},get options(){return widgetOptions;},set checked(value){checked=value;},start:()=>events.submit({preventDefault(){}}),close(){dialog.open=false;dialogEvents.close();observer();},open(){dialog.open=true;observer();},visibility(hidden){document.hidden=hidden;documentEvents.visibilitychange();}};
}
test('tariff checkout stays in the dialog and widget success waits for server verification before publishing',async()=>{
 const f=setup();await f.start();assert.deepEqual(f.calls,['/checkout']);assert.equal(f.saves,1);
 assert.equal(f.options.confirmation_token,'ct-token');assert.equal(f.options.return_url,undefined);assert.equal(f.container.hidden,false);assert.equal(f.submit.disabled,true);
 await f.callbacks.success();assert.deepEqual(f.calls,['/checkout','/check']);
 f.checked='succeeded';await f.check.click();assert.deepEqual(f.calls,['/checkout','/check','/check','/publish']);
 assert.equal(f.saves,2);assert.equal(f.plans.hidden,true);assert.match(f.message.textContent,/опубликована/);
});
test('cancellation permits retry with a new token and never publishes or activates the card',async()=>{
 const f=setup();await f.start();f.checked='canceled';await f.check.click();
 assert.equal(f.calls.includes('/publish'),false);assert.equal(f.submit.disabled,false);assert.equal(f.chosen.value,'retry-token');assert.equal(f.plans.disabled,false);
});
test('active subscribers publish directly and failed draft saves never initiate a payment',async()=>{
 const active=setup({active:true});await active.start();assert.deepEqual(active.calls,['/publish']);assert.equal(active.options,undefined);
 const invalid=setup({save:false});await invalid.start();assert.deepEqual(invalid.calls,[]);assert.equal(invalid.submit.disabled,false);
});

const settle=()=>new Promise(resolve=>setImmediate(resolve));
test('closing and reopening the payment dialog verifies the same payment and publishes after confirmation',async()=>{
 const f=setup();await f.start();assert.equal(f.timers.size,1);
 f.close();assert.equal(f.timers.size,0);await f.check.click();assert.deepEqual(f.calls,['/checkout']);
 f.checked='succeeded';f.open();await settle();
 assert.deepEqual(f.calls,['/checkout','/check','/publish']);assert.equal(f.submit.disabled,false);
});

test('returning from a hidden tab resumes payment checks without making another order',async()=>{
 const f=setup();await f.start();f.visibility(true);assert.equal(f.timers.size,0);
 await f.check.click();assert.deepEqual(f.calls,['/checkout']);
 f.visibility(false);await settle();assert.deepEqual(f.calls,['/checkout','/check']);assert.equal(f.timers.size,1);
});

test('a loaded script without a widget can be retried and tariff changes are locked during SDK loading',async()=>{
 const f=setup({sdk:false});const first=f.start();await settle();
 assert.equal(f.plans.disabled,true);f.scripts[0].onload();await first;
 assert.equal(f.submit.disabled,false);assert.equal(f.plans.disabled,false);assert.deepEqual(f.calls,[]);
 const second=f.start();await settle();assert.equal(f.scripts.length,2);
 f.window.YooMoneyCheckoutWidget=f.Widget;f.scripts[1].onload();await second;
 assert.deepEqual(f.calls,['/checkout']);assert.equal(f.bodies[0].token,'initial-token');
});

test('a failed widget render keeps verifying the created payment and permits no duplicate checkout',async()=>{
 const f=setup({renderError:true});await f.start();assert.match(f.message.textContent,/render failed/);
 assert.equal(f.check.hidden,false);assert.equal(f.submit.disabled,true);assert.equal(f.timers.size,1);
 await f.start();assert.deepEqual(f.calls,['/checkout']);
 f.checked='succeeded';await f.check.click();assert.deepEqual(f.calls,['/checkout','/check','/publish']);
});
