/* Dismiss a modal only for a complete backdrop click, never a text-selection drag. */
(function(root,factory){const api=factory();if(typeof module==='object')module.exports=api;else root.DialogBackdrop=api;})(typeof window==='object'?window:globalThis,function(){
 const bound=new WeakSet();
 function bind(dialog){
  if(bound.has(dialog))return;bound.add(dialog);let press=null;
  const outside=event=>{const rect=dialog.getBoundingClientRect();return event.target===dialog&&
   (event.clientX<rect.left||event.clientX>rect.right||event.clientY<rect.top||event.clientY>rect.bottom);};
  const reset=()=>{press=null;};
  dialog.addEventListener('pointerdown',event=>{
   press=event.button===0&&event.isPrimary!==false&&outside(event)?
    {id:event.pointerId,x:event.clientX,y:event.clientY,released:false}:null;
  },true);
  dialog.addEventListener('pointermove',event=>{if(press&&event.pointerId===press.id&&Math.hypot(event.clientX-press.x,event.clientY-press.y)>8)reset();},true);
  dialog.addEventListener('pointerup',event=>{if(press&&event.pointerId===press.id){
   press.released=outside(event)&&Math.hypot(event.clientX-press.x,event.clientY-press.y)<=8;
  }},true);
  dialog.addEventListener('pointercancel',reset,true);
  dialog.addEventListener('click',event=>{const dismiss=event.detail!==0&&press?.released&&outside(event);reset();if(dismiss)dialog.close();});
  dialog.addEventListener('close',reset);
 }
 return {bind};
});
