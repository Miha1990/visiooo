/* Non-destructive profile framing; preview decoding uses the same server as uploads. */
((root,factory)=>{const api=factory();if(typeof module==='object')module.exports=api;else{root.CardAvatarCrop=api;api.init(root,document);}})(typeof window==='object'?window:globalThis,()=>{
 const clamp=(n,min,max)=>Math.max(min,Math.min(max,n));
 function geometry(width,height,stageWidth,crop,stageHeight=stageWidth){const fw=stageWidth*.8,fh=stageHeight*.8,scale=Math.max(fw/width,fh/height)*crop.zoom,w=width*scale,h=height*scale;return {width:w,height:h,left:stageWidth*.1-(w-fw)*crop.x/100,top:stageHeight*.1-(h-fh)*crop.y/100,overflowX:w-fw,overflowY:h-fh};}
 function pan(start,dx,dy,width,height,stageWidth,stageHeight=stageWidth){const box=geometry(width,height,stageWidth,start,stageHeight);return {...start,x:box.overflowX>.01?clamp(start.x-dx/box.overflowX*100,0,100):50,y:box.overflowY>.01?clamp(start.y-dy/box.overflowY*100,0,100):50};}
 const api={geometry,pan,init};
 function init(win,doc){
  const form=doc.getElementById('editor-form'),editor=form?.closest('.editor');if(!editor)return;
  const node=(tag,attrs={},text)=>{const el=doc.createElement(tag);for(const [k,v]of Object.entries(attrs))el.setAttribute(k,v);if(text!==undefined)el.textContent=text;return el;};
  const dialog=node('dialog',{class:'avatar-crop-dialog','aria-label':'Выберите ракурс фото'}),head=node('div',{class:'builder-dialog-head'}),stage=node('div',{class:'avatar-crop-stage',tabindex:'0',role:'group','aria-label':'Переместите фотографию внутри рамки. Можно использовать клавиши со стрелками.'}),image=node('img',{alt:'Предпросмотр фотографии',draggable:'false'}),mask=node('div',{class:'avatar-crop-mask','aria-hidden':'true'}),status=node('p',{role:'status','aria-live':'polite'}),controls=node('div',{class:'avatar-crop-controls'}),zoom=node('input',{type:'range',min:1,max:5,step:.01,value:1,'aria-label':'Масштаб фото'}),output=node('output',{},'1.00×'),actions=node('div',{class:'avatar-crop-actions'});
  const button=(text,fn)=>{const el=node('button',{type:'button',class:'button secondary'},text);el.onclick=fn;return el;};
  let state=null,serial=0,controller=null,objectUrl='',gesture=null;const pointers=new Map(),approved=new WeakMap();
  const reset=button('По центру',()=>{if(state){state.crop={x:50,y:50,zoom:1};draw();}}),cancel=button('Отмена',()=>close(true)),apply=button('Применить',accept);
  head.append(node('h2',{},'Выберите ракурс фото'),cancel);stage.append(image,mask);const label=node('label',{},'Масштаб');label.append(zoom,output);controls.append(label,reset);actions.append(apply);dialog.append(head,status,stage,controls,actions);editor.append(dialog);
  function draw(){if(!state?.ready)return;const crop=state.crop,box=geometry(image.naturalWidth,image.naturalHeight,stage.clientWidth,crop,stage.clientHeight);for(const key of ['width','height','left','top'])image.style[key]=box[key]+'px';mask.style.borderRadius=state.frame.radius*stage.clientWidth*.8/state.frame.width+'px';zoom.value=crop.zoom;output.textContent=crop.zoom.toFixed(2)+'×';}
  function close(clearFile){controller?.abort();serial++;pointers.clear();gesture=null;if(clearFile&&state?.input){state.input.value='';const field=state.upload.elements.namedItem('avatar_crop');if(field)field.value='';}state=null;if(objectUrl){URL.revokeObjectURL(objectUrl);objectUrl='';}dialog.close();}
  function avatarInput(upload){if(!upload?.matches('form[enctype="multipart/form-data"]'))return null;const target=upload.elements.namedItem('target')?.value||'avatar';return target==='avatar'?upload.querySelector('input[type=file][name=image]'):null;}
  async function begin(next){
   controller?.abort();if(objectUrl){URL.revokeObjectURL(objectUrl);objectUrl='';}const photo=editor.querySelector('.contact-avatar:not(.avatar-photo)'),rect=photo?.getBoundingClientRect(),width=rect?.width||100,height=rect?.height||100,radius=photo?win.getComputedStyle(photo).borderTopLeftRadius:'50%',frame={width,height,radius:parseFloat(radius)*(radius.endsWith('%')?width/100:width/Math.max(1,photo?.offsetWidth||width))};const job=++serial;state={...next,frame,ready:false};stage.style.aspectRatio=`${width} / ${height}`;pointers.clear();gesture=null;apply.disabled=zoom.disabled=reset.disabled=true;stage.hidden=true;status.textContent='Готовим фотографию…';if(!dialog.open)dialog.showModal();
   try{
    let src=next.src;
    if(next.input){controller=new AbortController();const body=new FormData();body.set('image',next.file);body.set('csrfmiddlewaretoken',next.upload.elements.namedItem('csrfmiddlewaretoken').value);const id=next.upload.elements.namedItem('card_id').value;
     const response=await fetch(`/app/cards/${encodeURIComponent(id)}/avatar/crop-preview`,{method:'POST',body,signal:controller.signal,headers:{Accept:'image/webp'}});if(!response.ok){const result=await response.json();throw Error(result.error||'Не удалось прочитать фотографию.');}const blob=await response.blob();if(job!==serial)return;objectUrl=URL.createObjectURL(blob);src=objectUrl;
    }
    if(job!==serial)return;image.src=src;await image.decode();if(job!==serial)return;state.ready=true;stage.hidden=false;apply.disabled=zoom.disabled=reset.disabled=false;status.textContent='Двигайте фото внутри рамки. Приближайте ползунком или двумя пальцами.';draw();
   }catch(error){if(job!==serial||error.name==='AbortError')return;status.textContent=error.message||'Не удалось открыть фото. Выберите другое изображение.';}
  }
  function accept(){
   if(!state?.ready)return;const current=state,crop={x:Number(current.crop.x.toFixed(3)),y:Number(current.crop.y.toFixed(3)),zoom:Number(current.crop.zoom.toFixed(3))};
   if(current.input){if(current.input.files[0]!==current.file)return;let field=current.upload.elements.namedItem('avatar_crop');if(!field){field=node('input',{type:'hidden',name:'avatar_crop'});current.upload.append(field);}field.value=JSON.stringify(crop);approved.set(current.input,current.file);close(false);current.upload.requestSubmit();}
   else{const card=editor.querySelector('.contact-card'),layout=win.CardLayout.get(card);layout.avatarCrop=crop;win.CardLayout.set(card,layout);const field=form.elements.namedItem('layout_data');field.value=JSON.stringify(layout);field.dispatchEvent(new Event('input',{bubbles:true}));close(false);}
  }
  function choose(input){if(!input?.files.length)return;approved.delete(input);begin({input,upload:input.form,file:input.files[0],crop:{x:50,y:50,zoom:1}});}
  doc.addEventListener('change',event=>{const input=event.target;if(input?.type!=='file'||avatarInput(input.form)!==input||!input.files.length)return;event.stopImmediatePropagation();choose(input);},true);
  doc.addEventListener('submit',event=>{const input=avatarInput(event.target);if(!input?.files.length||approved.get(input)===input.files[0])return;event.preventDefault();event.stopImmediatePropagation();choose(input);},true);
  zoom.oninput=()=>{if(state?.ready){state.crop.zoom=Number(zoom.value);draw();}};
  function rebase(){const points=[...pointers.values()];gesture=state?.ready&&points.length?{crop:{...state.crop},x:points[0].x,y:points[0].y,distance:points.length>1?Math.hypot(points[1].x-points[0].x,points[1].y-points[0].y):0}:null;}
  stage.addEventListener('pointerdown',event=>{if(!state?.ready||event.button!==0)return;event.preventDefault();pointers.set(event.pointerId,{x:event.clientX,y:event.clientY});stage.setPointerCapture(event.pointerId);rebase();});
  stage.addEventListener('pointermove',event=>{if(!gesture||!pointers.has(event.pointerId))return;event.preventDefault();pointers.set(event.pointerId,{x:event.clientX,y:event.clientY});const points=[...pointers.values()];if(points.length>1&&gesture.distance){state.crop={...gesture.crop,zoom:clamp(gesture.crop.zoom*Math.hypot(points[1].x-points[0].x,points[1].y-points[0].y)/gesture.distance,1,5)};}else state.crop=pan(gesture.crop,points[0].x-gesture.x,points[0].y-gesture.y,image.naturalWidth,image.naturalHeight,stage.clientWidth,stage.clientHeight);draw();});
  const finish=event=>{pointers.delete(event.pointerId);rebase();};for(const name of ['pointerup','pointercancel','lostpointercapture'])stage.addEventListener(name,finish);
  stage.addEventListener('keydown',event=>{if(!state?.ready||!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(event.key))return;event.preventDefault();state.crop=pan(state.crop,event.key==='ArrowRight'?8:event.key==='ArrowLeft'?-8:0,event.key==='ArrowDown'?8:event.key==='ArrowUp'?-8:0,image.naturalWidth,image.naturalHeight,stage.clientWidth,stage.clientHeight);draw();});
  stage.addEventListener('wheel',event=>{if(!state?.ready)return;event.preventDefault();state.crop.zoom=clamp(state.crop.zoom+(event.deltaY<0?.1:-.1),1,5);draw();},{passive:false});
  dialog.addEventListener('cancel',event=>{event.preventDefault();close(true);});form.addEventListener('card:restore',()=>close(true));win.addEventListener('blur',()=>{pointers.clear();gesture=null;});
  if(typeof ResizeObserver==='function')new ResizeObserver(draw).observe(stage);
  api.open=()=>{const card=editor.querySelector('.contact-card'),photo=card?.querySelector('.avatar-photo'),src=photo?.getAttribute('src');if(!src){[...editor.querySelectorAll('form[enctype="multipart/form-data"]')].map(avatarInput).find(Boolean)?.click();return;}begin({src,crop:{...(win.CardLayout.get(card).avatarCrop||{x:50,y:50,zoom:1})}});};
 }
 return api;
});
