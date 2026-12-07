/* Full-resolution WebP viewing; editing gestures retain priority in the editor. */
(() => {
 const selector='.contact-card .carousel-slide img,.contact-card .card-element img,.contact-card .cover-photo,.contact-card .avatar-photo,.contact-card img[data-image-slot="header"],.contact-card img[data-image-slot="avatar"]';
 let dialog,picture,returnFocus,press;
 const node=(tag,attrs={},text)=>{const el=document.createElement(tag);for(const [key,value]of Object.entries(attrs))el.setAttribute(key,value);if(text!==undefined)el.textContent=text;return el;};
 function imageFor(target){if(!(target instanceof Element))return null;if(target.matches(selector))return target;const avatar=target.closest('[data-avatar-toggle]');return avatar?.querySelector('.avatar-photo')||null;}
 function allowed(image){const editor=image?.closest('.editor');return image&&!image.closest('[data-layout-button]')&&!image.closest('[hidden]')&&!image.closest('[data-photo-link]')&&(!editor||editor.dataset.view==='preview')&&image.getAttribute('src');}
 function refresh(root=document){for(const image of root.querySelectorAll(selector)){if(image.closest('[data-layout-button]'))continue;image.dataset.photoViewable='true';if(!image.closest('button,a')){image.tabIndex=0;image.setAttribute('role','button');image.setAttribute('aria-label',(image.alt||'Фото')+' — открыть в полном размере');}}}
 function open(image){
  if(!allowed(image))return;
  if(!dialog){
   dialog=node('dialog',{class:'photo-viewer','aria-label':'Фото — нажмите, чтобы закрыть'});const viewport=node('div',{class:'photo-viewer-scroll',tabindex:'0','aria-label':'Фото — прокручивайте для просмотра'});
   picture=node('img',{class:'photo-viewer-image',alt:'',decoding:'async'});viewport.append(picture);dialog.append(viewport);document.body.append(dialog);
   dialog.addEventListener('close',()=>returnFocus?.focus?.());dialog.addEventListener('click',event=>{if(event.detail&&press&&Math.hypot(event.clientX-press.x,event.clientY-press.y)>8)return;dialog.close();});
   picture.addEventListener('load',()=>{dialog.dataset.loading='false';picture.hidden=false;});picture.addEventListener('error',()=>{dialog.dataset.loading='false';picture.hidden=true;dialog.close();});
  }
  returnFocus=document.activeElement;picture.alt=image.alt||'Фото';picture.hidden=true;dialog.dataset.loading='true';picture.src=image.dataset.photoFull||image.currentSrc||image.src;if(!dialog.open)dialog.showModal();dialog.querySelector('.photo-viewer-scroll').scrollTo?.(0,0);
 }
 document.addEventListener('pointerdown',event=>{press={x:event.clientX,y:event.clientY};},true);
 document.addEventListener('click',event=>{const image=imageFor(event.target);if(!allowed(image)||event.detail&&press&&Math.hypot(event.clientX-press.x,event.clientY-press.y)>8)return;event.preventDefault();event.stopImmediatePropagation();open(image);},true);
 document.addEventListener('keydown',event=>{if(!['Enter',' '].includes(event.key))return;const image=imageFor(event.target);if(!allowed(image))return;event.preventDefault();event.stopImmediatePropagation();open(image);},true);
 const previewUrl=value=>{try{const url=new URL(value,location.href);if(url.origin===location.origin&&/^\/(?:c\/|app\/cards\/|app\/templates\/|template-photos\/)/.test(url.pathname)){url.searchParams.set('size','preview');return url.href;}}catch{}return value;};
 window.PhotoViewer={open,refresh,previewUrl};refresh();
})();
