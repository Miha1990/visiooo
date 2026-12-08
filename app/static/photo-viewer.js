/* Full-resolution WebP viewing; editing gestures retain priority in the editor. */
(() => {
 const selector='.contact-card .carousel-slide img,.contact-card .card-element img,.contact-card .cover-photo,.contact-card .avatar-photo,.contact-card img[data-image-slot="header"],.contact-card img[data-image-slot="avatar"]';
 let dialog,track,rail,returnFocus,press,items=[],photos=[],index=0,session=0,hintTimer=null,hintScheduled=false,hintDue=false,hintShown=false,interacted=false,suppressClick=false;
 const node=(tag,attrs={},text)=>{const el=document.createElement(tag);for(const [key,value]of Object.entries(attrs))el.setAttribute(key,value);if(text!==undefined)el.textContent=text;return el;};
 function imageFor(target){if(!(target instanceof Element))return null;if(target.matches(selector))return target;const avatar=target.closest('[data-avatar-toggle]');return avatar?.querySelector('.avatar-photo')||null;}
 function allowed(image){const editor=image?.closest('.editor');return image&&!image.closest('[data-layout-button]')&&!image.closest('[hidden]')&&!image.closest('[data-photo-link]')&&(!editor||editor.dataset.view==='preview')&&image.getAttribute('src');}
 function refresh(root=document){for(const image of root.querySelectorAll(selector)){if(image.closest('[data-layout-button]'))continue;image.dataset.photoViewable='true';if(!image.closest('button,a')){image.tabIndex=0;image.setAttribute('role','button');image.setAttribute('aria-label',(image.alt||'Фото')+' — открыть в полном размере');}}}
 const source=image=>image.dataset.photoFull||image.currentSrc||image.src;
 const reduced=()=>window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
 function stopHint(){clearTimeout(hintTimer);hintTimer=null;rail?.classList.remove('is-hinting');if(track)track.dataset.hinting='false';}
 function interact(){interacted=true;stopHint();}
 function showHint(){
  if(!dialog.open||interacted||hintShown||!hintDue||items.length<2||reduced())return;
  const next=index<items.length-1?index+1:index-1;if(photos[next].hidden)return;
  hintShown=true;track.dataset.hinting='true';rail.style.setProperty('--photo-hint-offset',next>index?'-24px':'24px');rail.classList.add('is-hinting');
 }
 function scheduleHint(){
  if(hintScheduled||interacted||items.length<2||reduced())return;hintScheduled=true;
  hintTimer=setTimeout(()=>{hintTimer=null;hintDue=true;showHint();},3000);
 }
 function loadAround(){for(const offset of [-1,0,1])if(photos[index+offset])photos[index+offset].loading='eager';}
 function move(delta){
  const next=Math.max(0,Math.min(items.length-1,index+delta));interact();if(next===index)return;
  suppressClick=true;index=next;loadAround();track.scrollTo({left:index*track.clientWidth,behavior:reduced()?'instant':'smooth'});
 }
 function open(image){
  if(!allowed(image))return;
  if(!dialog){
   dialog=node('dialog',{class:'photo-viewer','aria-label':'Фотографии — листайте влево или вправо, нажмите, чтобы закрыть'});
   track=node('div',{class:'photo-viewer-track',tabindex:'0','aria-label':'Фотографии'});rail=node('div',{class:'photo-viewer-rail'});track.append(rail);dialog.append(track);document.body.append(dialog);
   dialog.addEventListener('close',()=>{session++;stopHint();returnFocus?.focus?.();});
   dialog.addEventListener('click',event=>{if(suppressClick||event.detail&&press&&Math.hypot(event.clientX-press.x,event.clientY-press.y)>8)return;dialog.close();});
   track.addEventListener('pointerdown',()=>{suppressClick=false;interact();});track.addEventListener('wheel',interact,{passive:true});
   track.addEventListener('scroll',()=>{
    if(!dialog.open||!track.clientWidth)return;const next=Math.max(0,Math.min(items.length-1,Math.round(track.scrollLeft/track.clientWidth)));
    if(next!==index){interact();suppressClick=true;index=next;loadAround();}
   },{passive:true});
   rail.addEventListener('animationend',stopHint);
   dialog.addEventListener('keydown',event=>{if(!['ArrowLeft','ArrowRight'].includes(event.key))return;event.preventDefault();event.stopPropagation();move(event.key==='ArrowRight'?1:-1);});
  }
  stopHint();const currentSession=++session,seen=new Set();items=[];photos=[];
  const scope=image.closest('.contact-card')||document;
  for(const candidate of [...scope.querySelectorAll(selector),image]){const src=source(candidate);if(!allowed(candidate)||!src||seen.has(src))continue;seen.add(src);items.push({src,alt:candidate.alt||'Фото'});}
  index=items.findIndex(item=>item.src===source(image));interacted=false;suppressClick=false;hintScheduled=false;hintDue=false;hintShown=false;returnFocus=document.activeElement;
  rail.replaceChildren();dialog.dataset.loading='true';
  for(const [position,item]of items.entries()){
   const slide=node('div',{class:'photo-viewer-scroll',role:'group','aria-label':`${position+1} из ${items.length}`}),photo=node('img',{class:'photo-viewer-image',alt:item.alt,decoding:'async',loading:'lazy',draggable:'false'});
   photo.hidden=true;photos.push(photo);slide.append(photo);rail.append(slide);
   photo.addEventListener('load',()=>{if(currentSession!==session)return;photo.hidden=false;if(position===index){dialog.dataset.loading='false';scheduleHint();}showHint();});
   photo.addEventListener('error',()=>{if(currentSession===session&&position===index){dialog.dataset.loading='false';dialog.close();}});photo.src=item.src;
  }
  loadAround();if(!dialog.open)dialog.showModal();track.scrollTo({left:index*track.clientWidth,top:0,behavior:'instant'});
 }
 document.addEventListener('pointerdown',event=>{press={x:event.clientX,y:event.clientY};},true);
 document.addEventListener('click',event=>{const image=imageFor(event.target);if(!allowed(image)||event.detail&&press&&Math.hypot(event.clientX-press.x,event.clientY-press.y)>8)return;event.preventDefault();event.stopImmediatePropagation();open(image);},true);
 document.addEventListener('keydown',event=>{if(!['Enter',' '].includes(event.key))return;const image=imageFor(event.target);if(!allowed(image))return;event.preventDefault();event.stopImmediatePropagation();open(image);},true);
 const previewUrl=value=>{try{const url=new URL(value,location.href);if(url.origin===location.origin&&/^\/(?:c\/|app\/cards\/|app\/templates\/|template-photos\/)/.test(url.pathname)){url.searchParams.set('size','preview');return url.href;}}catch{}return value;};
 window.PhotoViewer={open,refresh,previewUrl};refresh();
})();
