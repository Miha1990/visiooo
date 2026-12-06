const {test}=require('node:test'),assert=require('node:assert/strict');
const {position,bindDrag}=require('../../static/card-cover-position.js');
test('dragging a portrait cover moves the cropped vertical area and leaves the fitted axis unchanged',()=>{
 assert.deepEqual(position({x:50,y:50},60,50,300,150,600,900),{x:50,y:33});
 assert.deepEqual(position({x:50,y:50},0,-150,300,150,600,900),{x:50,y:100});
 assert.deepEqual(position({x:50,y:50},0,1000,300,150,600,900),{x:50,y:0});
});
test('landscape covers move horizontally and percentage positions remain stable at a different preview scale',()=>{
 assert.deepEqual(position({x:50,y:50},-75,0,300,300,1200,600),{x:75,y:50});
 assert.deepEqual(position({x:50,y:50},-150,0,600,600,1200,600),{x:75,y:50});
 assert.deepEqual(position({x:20,y:80},100,100,300,150,600,300),{x:20,y:80});
 assert.deepEqual(position({x:20,y:80},100,100,300,150,0,0),{x:20,y:80});
});
function fixture(){
 const events={},stageEvents={},stage={classList:{add(){},remove(){}},addEventListener:(type,fn)=>stageEvents[type]=fn,getBoundingClientRect:()=>({width:300,height:150}),setPointerCapture(){},hasPointerCapture:()=>true,releasePointerCapture(){}};
 const scope={addEventListener:(type,fn)=>events[type]=fn};let current={x:50,y:50},commits=0;
 const drag=bindDrag(stage,{naturalWidth:600,naturalHeight:900},()=>current,value=>current=value,()=>commits++,scope);
 const down={button:0,pointerId:1,clientX:100,clientY:100,preventDefault(){},stopPropagation(){}};
 return {stageEvents,events,down,drag,get current(){return current;},get commits(){return commits;}};
}
test('pointer moves preview without saving; releasing commits exactly once',()=>{
 const f=fixture();f.stageEvents.pointerdown(f.down);f.events.pointermove({...f.down,clientY:160});
 assert.equal(f.current.y,30);assert.equal(f.commits,0);f.events.pointerup(f.down);assert.equal(f.commits,1);f.stageEvents.lostpointercapture();assert.equal(f.current.y,30);
});
test('touch cancellation, blur and lost capture restore the image position without saving',()=>{
 for(const cancel of [f=>f.events.pointercancel(f.down),f=>f.events.blur(),f=>f.stageEvents.lostpointercapture(),f=>f.drag.cancel()]){
  const f=fixture();f.stageEvents.pointerdown({...f.down,pointerType:'touch'});f.events.pointermove({...f.down,clientY:160});cancel(f);assert.deepEqual(f.current,{x:50,y:50});assert.equal(f.commits,0);
 }
 const f=fixture();f.stageEvents.pointerdown(f.down);f.events.pointermove({...f.down,pointerId:2,clientY:160});assert.equal(f.current.y,50);
});
