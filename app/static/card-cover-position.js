/* Move the image within its cover, independently of moving the cover block. */
((root,factory)=>{const api=factory();if(typeof module==='object')module.exports=api;else api.init(root,document);})(typeof window==='object'?window:globalThis,()=>{
 const clamp=value=>Math.max(0,Math.min(100,Math.round(value)));
 function position(start,dx,dy,width,height,imageWidth,imageHeight){
  if(!width||!height||!imageWidth||!imageHeight)return {...start};
  const scale=Math.max(width/imageWidth,height/imageHeight),overflowX=imageWidth*scale-width,overflowY=imageHeight*scale-height;
  return {x:overflowX>1?clamp(start.x-dx/overflowX*100):start.x,y:overflowY>1?clamp(start.y-dy/overflowY*100):start.y};
 }
 function bindDrag(stage,image,get,set,commit,scope){
  let gesture;
  function finish(save){const g=gesture;if(!g)return;gesture=null;stage.classList.remove('is-moving');if(stage.hasPointerCapture?.(g.id))stage.releasePointerCapture(g.id);if(save)commit();else set(g.start);}
  stage.addEventListener('pointerdown',event=>{if(gesture||event.button!==0||event.isPrimary===false)return;event.preventDefault();event.stopPropagation();gesture={id:event.pointerId,x:event.clientX,y:event.clientY,start:{...get()},rect:stage.getBoundingClientRect()};stage.setPointerCapture?.(event.pointerId);stage.classList.add('is-moving');});
  scope.addEventListener('pointermove',event=>{const g=gesture;if(!g||event.pointerId!==g.id)return;event.preventDefault();set(position(g.start,event.clientX-g.x,event.clientY-g.y,g.rect.width,g.rect.height,image.naturalWidth,image.naturalHeight));},{passive:false});
  scope.addEventListener('pointerup',event=>{if(event.pointerId===gesture?.id)finish(true);});
  scope.addEventListener('pointercancel',event=>{if(event.pointerId===gesture?.id)finish(false);});
  stage.addEventListener('lostpointercapture',()=>finish(false));
  stage.addEventListener('dragstart',event=>event.preventDefault());
  scope.addEventListener('blur',()=>finish(false));
  return {cancel:()=>finish(false)};
 }
 function init(win,doc){
  const form=doc.getElementById('editor-form'),editor=form?.closest('.editor'),card=editor?.querySelector('.contact-card'),field=form?.elements.namedItem('layout_data');if(!field||!card)return;
  const node=(tag,attrs={},text)=>{const el=doc.createElement(tag);for(const [k,v]of Object.entries(attrs))el.setAttribute(k,v);if(text!==undefined)el.textContent=text;return el;};
  const button=(text,fn)=>{const el=node('button',{type:'button',class:'button secondary'},text);el.onclick=fn;return el;};
  const dialog=node('dialog',{class:'builder-dialog cover-position-dialog','aria-label':'Расположение фото в шапке'}),head=node('div',{class:'builder-dialog-head'}),stage=node('div',{class:'cover-position-stage'}),image=node('img',{alt:'Область фотографии в шапке',draggable:'false'}),help=node('p',{class:'helptext',role:'status'}),controls=node('div',{class:'cover-position-controls'});
  let current={x:50,y:50},before;
  const sliders={};
  function paint(value){current={...value};stage.style.setProperty('--cover-position-x',current.x+'%');stage.style.setProperty('--cover-position-y',current.y+'%');card.style.setProperty('--cover-position-x',current.x+'%');card.style.setProperty('--cover-position-y',current.y+'%');for(const key of ['x','y'])sliders[key].value=current[key];}
  function persist(){const layout=win.CardLayout.get(card);layout.coverPosition={...current};win.CardLayout.set(card,layout);field.value=JSON.stringify(layout);field.dispatchEvent(new Event('input',{bubbles:true}));}
  function close(){drag.cancel();dialog.close();}
  function cancel(){drag.cancel();const layout=win.CardLayout.get(card);if(before)layout.coverPosition={...before};else delete layout.coverPosition;win.CardLayout.set(card,layout);field.value=JSON.stringify(layout);field.dispatchEvent(new Event('input',{bubbles:true}));dialog.close();}
  head.append(node('h2',{},'Расположение фото в шапке'),button('Готово',close));stage.append(image);
  for(const [key,text]of [['x','По горизонтали'],['y','По вертикали']]){const label=node('label',{},text),slider=node('input',{type:'range',min:0,max:100,step:1,'aria-label':text});sliders[key]=slider;label.append(slider);controls.append(label);slider.oninput=()=>paint({...current,[key]:Number(slider.value)});slider.onchange=persist;}
  controls.append(button('По центру',()=>{paint({x:50,y:50});persist();}),button('Отмена',cancel));dialog.append(head,help,stage,controls);form.append(dialog);
  const drag=bindDrag(stage,image,()=>current,paint,persist,win);
  dialog.addEventListener('cancel',event=>{event.preventDefault();cancel();});dialog.addEventListener('close',()=>drag.cancel());
  form.addEventListener('card:restore',()=>{drag.cancel();dialog.close();});
  win.CardCoverPosition={open(){
   const cover=card.querySelector('.cover-photo'),src=cover?.getAttribute('src');before=win.CardLayout.get(card).coverPosition;before=before?{...before}:undefined;paint(before||{x:50,y:50});
   const rect=cover?.getBoundingClientRect();stage.style.aspectRatio=rect?.width&&rect?.height?`${rect.width} / ${rect.height}`:'2 / 1';stage.hidden=controls.hidden=!src;
   help.textContent=src?'Перетаскивайте фото мышью или пальцем. Рамка шапки останется на месте. Ползунки помогают настроить положение точнее.':'Сначала добавьте фотографию в шапку.';
   if(src)image.src=cover.currentSrc||src;if(!dialog.open)dialog.showModal();
  }};
 }
 return {position,bindDrag,init};
});
