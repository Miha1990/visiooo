const {test}=require('node:test'),assert=require('node:assert/strict');
const {bind}=require('../../static/dialog-backdrop.js');

function fixture(){
 const events={},input={value:'Введённый клиентом текст'};
 const dialog={open:true,closes:0,getBoundingClientRect:()=>({left:100,right:500,top:100,bottom:400}),
  addEventListener(type,fn){(events[type]??=[]).push(fn);},close(){this.open=false;this.closes++;fire('close');}};
 const fire=(type,patch={})=>{const event={target:dialog,clientX:50,clientY:50,button:0,pointerId:1,isPrimary:true,detail:1,...patch};for(const fn of events[type]||[])fn(event);};
 bind(dialog);return {dialog,input,fire};
}

test('dragging text selection beyond an editing field and modal boundary keeps the modal and input',()=>{
 const {dialog,input,fire}=fixture();
 fire('pointerdown',{target:input,clientX:160,clientY:140});
 fire('pointermove',{clientX:40,clientY:140});
 fire('pointerup',{clientX:40,clientY:140});
 // Browsers retarget this click to the modal itself after the selection drag.
 fire('click',{clientX:40,clientY:140});
 assert.equal(dialog.open,true);assert.equal(dialog.closes,0);assert.equal(input.value,'Введённый клиентом текст');
 // Starting again inside the same field continues editing instead of recreating it.
 input.value+=' — продолжение';fire('pointerdown',{target:input,clientX:170,clientY:140});
 fire('pointerup',{target:input,clientX:230,clientY:140});fire('click',{target:input,clientX:230,clientY:140});
 assert.equal(dialog.open,true);assert.equal(input.value,'Введённый клиентом текст — продолжение');
});

test('an actual stationary backdrop click closes once; binding twice does not add duplicate handlers',()=>{
 const {dialog,fire}=fixture();bind(dialog);
 fire('pointerdown');fire('pointerup');fire('click');assert.equal(dialog.closes,1);
});

test('scrolling, canceled gestures, secondary pointers, modal padding and synthetic clicks do not dismiss',()=>{
 for(const action of ['scroll','cancel','secondary','inside','enter','synthetic']){
  const {dialog,input,fire}=fixture();
  if(action==='inside'){
   fire('pointerdown',{clientX:120,clientY:120});fire('pointerup',{clientX:120,clientY:120});fire('click',{clientX:120,clientY:120});
  }else if(action==='synthetic')fire('click',{detail:0});
  else{
   fire('pointerdown',action==='secondary'?{button:2}:{});
   if(action==='scroll')fire('pointermove',{clientY:90});
   if(action==='cancel')fire('pointercancel');
   fire('pointerup',action==='enter'?{target:input,clientX:150,clientY:150}:{});fire('click');
  }
  assert.equal(dialog.open,true,action);
 }
});
