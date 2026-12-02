const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
function setup({active=false,payment='pending',save=true}={}){
 const events={},callbacks={},calls=[],timers=[];let saves=0,checked='pending',widgetOptions;
 const control=()=>({hidden:false,disabled:false,textContent:'',addEventListener(type,fn){this[type]=fn;}});
 const submit=control(),check=control(),message=control(),container={id:'payment-form',hidden:true},plans=control(),chosen={value:'initial-token'},status=control();
 const dialog={open:true,addEventListener(){}};
 const form={action:'/publish',dataset:{paymentRequired:active?'false':'true',checkoutUrl:'/checkout'},elements:{namedItem:()=>({value:'csrf'})},valid:true,
  checkValidity(){return this.valid;},reportValidity(){},closest:()=>dialog,addEventListener(type,fn){events[type]=fn;},querySelector:s=>({'[data-publication-submit]':submit,'[data-payment-check]':check,'[data-publication-message]':message,'[data-publication-widget]':container,'[data-publication-plans]':plans,'input[name="token"]:checked':chosen})[s]};
 const editor={saveForPublication:async()=>{saves++;return save;}};
 class Widget{constructor(options){widgetOptions=options;}on(name,fn){callbacks[name]=fn;}async render(){}destroy(){}}
 const document={querySelector:s=>s==='[data-inline-publication]'?form:s==='.editor .status'?status:null,getElementById:()=>editor};
 const window={YooMoneyCheckoutWidget:Widget};
 const fetch=async(url)=>{calls.push(url);const result=url==='/checkout'?{status:payment,confirmation_token:'ct-token',check_url:'/check',retry_token:'retry-token'}:url==='/check'?{status:checked}:{published:true,url:'/c/test'};return {ok:true,text:async()=>JSON.stringify(result)};};
 vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../../static/publication-checkout.js'),'utf8'),{document,window,fetch,FormData:class{},setTimeout:fn=>{timers.push(fn);return timers.length;},clearTimeout(){}});
 return {form,submit,check,message,plans,chosen,calls,callbacks,container,get saves(){return saves;},get options(){return widgetOptions;},set checked(value){checked=value;},start:()=>events.submit({preventDefault(){}})};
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
