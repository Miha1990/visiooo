const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const code=fs.readFileSync(path.join(__dirname,'../../templates/brand/page_loading_head.html'),'utf8').match(/<script>([\s\S]*?)<\/script>/)[1];
function run(){
 const timers=new Map(),events={},windowEvents={},classes=new Set();let id=0;
 const overlay={hidden:true,classList:{add:name=>classes.add(name),remove:name=>classes.delete(name)}};
 vm.runInNewContext(code,{document:{readyState:'loading',querySelector:()=>overlay,addEventListener:(name,fn)=>events[name]=fn},window:{addEventListener:(name,fn)=>windowEvents[name]=fn},setTimeout:(fn,ms)=>{timers.set(++id,{fn,ms});return id;},clearTimeout:key=>timers.delete(key),requestAnimationFrame:fn=>fn()});
 const tick=ms=>{for(const [key,timer]of [...timers])if(timer.ms===ms){timers.delete(key);timer.fn();}};
 return {overlay,classes,events,windowEvents,tick,timers};
}
test('fast pages never show a loading screen',()=>{
 const s=run();s.events.DOMContentLoaded();s.tick(200);assert.equal(s.overlay.hidden,true);assert.equal(s.classes.size,0);
});
test('slow pages animate while loading then dismiss as soon as the DOM is ready',()=>{
 const s=run();s.tick(200);assert.equal(s.overlay.hidden,false);assert(s.classes.has('is-visible'));
 s.events.DOMContentLoaded();assert.equal(s.classes.has('is-visible'),false);s.tick(160);assert.equal(s.overlay.hidden,true);
});
test('a stalled page and a back-forward cache restore never leave the screen covered',()=>{
 const s=run();s.tick(200);s.tick(4500);s.tick(160);assert.equal(s.overlay.hidden,true);
 const restored=run();restored.tick(200);restored.windowEvents.pageshow();assert.equal(restored.overlay.hidden,true);assert.equal(restored.classes.size,0);
});
