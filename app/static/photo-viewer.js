/* Full-resolution WebP viewing; editing gestures retain priority in the editor. */
(() => {
 const selector='.contact-card .carousel-slide img,.contact-card .card-element img,.contact-card .cover-photo,.contact-card .avatar-photo,.contact-card img[data-image-slot="header"],.contact-card img[data-image-slot="avatar"]';
 let dialog,picture,caption,fit,retry,fullSource,returnFocus,press;
 const node=(tag,attrs={},text)=>{const el=document.createElement(tag);for(const [key,value]of Object.entries(attrs))el.setAttribute(key,value);if(text!==undefined)el.textContent=text;return el;};
 function imageFor(target){if(!(target instanceof Element))return null;if(target.matches(selector))return target;const avatar=target.closest('[data-avatar-toggle]');return avatar?.querySelector('.avatar-photo')||null;}
 function allowed(image){const editor=image?.closest('.editor');return image&&!image.closest('[data-layout-button]')&&!image.closest('[hidden]')&&!image.closest('[data-photo-link]')&&(!editor||editor.dataset.view==='preview')&&image.getAttribute('src');}
 function refresh(root=document){for(const image of root.querySelectorAll(selector)){if(image.closest('[data-layout-button]'))continue;image.dataset.photoViewable='true';if(!image.closest('button,a')){image.tabIndex=0;image.setAttribute('role','button');image.setAttribute('aria-label',(image.alt||'Фото')+' — открыть в полном размере');}}}
 function open(image){
  if(!allowed(image))return;
  if(!dialog){
   dialog=node('dialog',{class:'photo-viewer','aria-label':'Фото в полном размере'});const head=node('div',{class:'photo-viewer-head'}),close=node('button',{type:'button'},'Закрыть'),viewport=node('div',{class:'photo-viewer-scroll',tabindex:'0','aria-label':'Фото — прокручивайте для просмотра'});
   caption=node('span',{'aria-live':'polite'},'Загрузка…');fit=node('button',{type:'button','aria-pressed':'false'},'Вписать в экран');picture=node('img',{class:'photo-viewer-image',alt:'',decoding:'async'});
   retry=node('button',{type:'button',hidden:''},'Повторить');retry.addEventListener('click',()=>{caption.textContent='Загрузка…';retry.hidden=true;dialog.dataset.loading='true';picture.removeAttribute('src');picture.src=fullSource;});head.append(caption,fit,close,retry);viewport.append(picture);dialog.append(head,viewport);document.body.append(dialog);
   close.addEventListener('click',()=>dialog.close());fit.addEventListener('click',()=>{const value=dialog.dataset.fit!=='true';dialog.dataset.fit=String(value);fit.setAttribute('aria-pressed',String(value));fit.textContent=value?'Реальный размер':'Вписать в экран';});
   dialog.addEventListener('close',()=>returnFocus?.focus?.());dialog.addEventListener('click',event=>{if(event.target!==dialog)return;const rect=dialog.getBoundingClientRect();if(event.clientX<rect.left||event.clientX>rect.right||event.clientY<rect.top||event.clientY>rect.bottom)dialog.close();});
   picture.addEventListener('load',()=>{dialog.dataset.loading='false';picture.hidden=false;retry.hidden=true;caption.textContent=picture.naturalWidth+' × '+picture.naturalHeight+' px';dialog.style.setProperty('--photo-width',picture.naturalWidth+'px');});picture.addEventListener('error',()=>{dialog.dataset.loading='false';picture.hidden=true;retry.hidden=false;caption.textContent='Не удалось открыть фото. Проверьте соединение и повторите.';});
  }
  returnFocus=document.activeElement;dialog.dataset.fit='false';fit.textContent='Вписать в экран';fit.setAttribute('aria-pressed','false');caption.textContent='Загрузка…';picture.alt=image.alt||'Фото';fullSource=image.dataset.photoFull||image.currentSrc||image.src;picture.hidden=true;retry.hidden=true;dialog.dataset.loading='true';picture.src=fullSource;if(!dialog.open)dialog.showModal();dialog.querySelector('.photo-viewer-scroll').scrollTo?.(0,0);
 }
 document.addEventListener('pointerdown',event=>{press={x:event.clientX,y:event.clientY};},true);
 document.addEventListener('click',event=>{const image=imageFor(event.target);if(!allowed(image)||event.detail&&press&&Math.hypot(event.clientX-press.x,event.clientY-press.y)>8)return;event.preventDefault();event.stopImmediatePropagation();open(image);},true);
 document.addEventListener('keydown',event=>{if(!['Enter',' '].includes(event.key))return;const image=imageFor(event.target);if(!allowed(image))return;event.preventDefault();event.stopImmediatePropagation();open(image);},true);
 const previewUrl=value=>{try{const url=new URL(value,location.href);if(url.origin===location.origin&&/^\/(?:c\/|app\/cards\/|app\/templates\/|template-photos\/)/.test(url.pathname)){url.searchParams.set('size','preview');return url.href;}}catch{}return value;};
 window.PhotoViewer={open,refresh,previewUrl};refresh();
})();
