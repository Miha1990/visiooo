const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const code=fs.readFileSync(path.join(__dirname,'../../static/cookie-notice.js'),'utf8'),key='visiooo-cookie-notice-v1';
function run({stored={},blocked=false,obstacles=[]}={}){
  const click={},events=[],styles={},values=new Map(Object.entries(stored));
  const storage={getItem:k=>{if(blocked)throw Error('blocked');return values.get(k)||null;},setItem:(k,v)=>{if(blocked)throw Error('blocked');values.set(k,v);}};
  const notice={hidden:true,style:{setProperty:(k,v)=>styles[k]=v},getBoundingClientRect:()=>({left:10,right:390,top:650,bottom:790}),querySelector:()=>({addEventListener:(name,fn)=>click[name]=fn})};
  const document={querySelector:()=>notice,querySelectorAll:()=>obstacles,dispatchEvent:event=>events.push(event.type)};
  const window={localStorage:storage,sessionStorage:storage,addEventListener(){},removeEventListener(){}};
  vm.runInNewContext(code,{document,window,Date,Event:class{constructor(type){this.type=type;}},getComputedStyle:()=>({position:'fixed'}),requestAnimationFrame:()=>1,cancelAnimationFrame(){}});
  return {notice,click,values,events,styles};
}
test('notice appears on first visit, OK hides it and the next page remembers the choice',()=>{
  const first=run();assert.equal(first.notice.hidden,false);first.click.click();assert.equal(first.notice.hidden,true);
  const next=run({stored:Object.fromEntries(first.values)});assert.equal(next.notice.hidden,true);
  assert.ok(first.events.includes('cookie-notice:change'));
});
test('old and invalid acknowledgements do not permanently suppress the notice',()=>{
  for(const stamp of [Date.now()-181*86400000,Date.now()+86400000,'bad'])assert.equal(run({stored:{[key]:String(stamp)}}).notice.hidden,false);
});
test('blocked browser storage still allows dismissing the current notice',()=>{
  const page=run({blocked:true});page.click.click();assert.equal(page.notice.hidden,true);
});
test('notice is lifted above an overlapping fixed action',()=>{
  const obstacle={hidden:false,getClientRects:()=>[{}],getBoundingClientRect:()=>({left:0,right:400,top:720,bottom:800})};
  assert.equal(run({obstacles:[obstacle]}).styles['--cookie-lift'],'82px');
});
