const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
function fixture(preview,publicRect){
 const values={},events={},frames=[];let observer;
 const stage={isConnected:true,parentElement:{},getBoundingClientRect:()=>publicRect,closest:selector=>selector==='.phone-preview'?preview:selector==='.public-page'&&publicRect?{}:null,style:{getPropertyValue:key=>values[key]||'',setProperty:(key,value)=>values[key]=value,removeProperty:key=>delete values[key]}};
 const context={document:{querySelectorAll:()=>[stage],addEventListener:(name,fn)=>events[name]=fn},window:{addEventListener:(name,fn)=>events[name]=fn},getComputedStyle:()=>({overflowY:preview.overflow}),requestAnimationFrame:fn=>frames.push(fn),ResizeObserver:class{constructor(fn){observer=fn;}observe(){}}};
 vm.runInNewContext(fs.readFileSync(require.resolve('../../static/card-background.js'),'utf8'),context);
 return {values,events,notify:()=>observer(),flush:()=>{while(frames.length)frames.shift()();}};
}
test('background follows the preview viewport height when the phone size changes',()=>{
 const preview={overflow:'auto',clientHeight:667},f=fixture(preview);assert.equal(f.values['--card-background-height'],'667px');
 preview.clientHeight=844;f.notify();f.flush();assert.equal(f.values['--card-background-height'],'844px');
 preview.overflow='visible';f.events['card:preview-resize']();f.flush();assert.equal(f.values['--card-background-height'],undefined);
});
test('public cards use the stable CSS viewport size without constraining the content height',()=>{
 const f=fixture(null);assert.equal(f.values['--card-background-height'],undefined);
 f.events.resize();f.flush();assert.equal(f.values['--card-background-height'],undefined);
});
test('public backdrop stays aligned with the card when the viewport width changes',()=>{
 const rect={left:12,width:390},f=fixture(null,rect);assert.equal(f.values['--card-background-left'],'12px');assert.equal(f.values['--card-background-width'],'390px');
 rect.left=200;rect.width=460;f.events.resize();f.flush();assert.equal(f.values['--card-background-left'],'200px');assert.equal(f.values['--card-background-width'],'460px');
});
