/* Settings are part of the same draft, preview and publication as gallery content. */
(() => {
 const form=document.getElementById('editor-form'),editor=form?.closest('.editor'),card=editor?.querySelector('.contact-card'),settings=form?.elements.namedItem('gallery_settings'),links=form?.elements.namedItem('media_links');if(!settings||!links)return;
 const read=field=>{try{return JSON.parse(field.value||'{}');}catch{return {};}};
 const node=(tag,attrs={},text)=>{const el=document.createElement(tag);for(const [k,v]of Object.entries(attrs))el.setAttribute(k,v);if(text!==undefined)el.textContent=text;return el;};
 const emit=field=>field.dispatchEvent(new Event('input',{bubbles:true}));
 function apply(){const data=read(settings),urls=read(links);
  for(const [kind,selector]of [['photos','[data-card-carousel]'],['videos','[data-video-block]']]){const block=card.querySelector(selector);if(!block)continue;const config=data[kind];if(config){block.dataset.autoplay=String(config.autoplay===true);block.dataset.interval=String(config.interval||3);}}
  for(const slide of card.querySelectorAll('[data-slide-id]')){const image=slide.querySelector('img');if(!image)continue;const href=urls[slide.dataset.slideId],old=image.closest('[data-photo-link]');if(!href){if(old)old.replaceWith(image);continue;}const a=old||node('a',{'data-photo-link':'',target:'_blank',rel:'noopener noreferrer'});a.href=href;if(!old){image.before(a);a.append(image);}}
  window.CardWidgets?.refresh(card);
 }
 for(const [kind,key,label]of [['photos','carousel','фотографий'],['videos','video','видеокарточек']]){
  const section=editor.querySelector(`[data-builder-media="${key}"]`)||editor.querySelector(`[data-block-title-editor="${key}"]`);if(!section)continue;
  const box=node('fieldset',{class:'gallery-playback-settings'}),auto=node('input',{type:'checkbox'}),seconds=node('input',{type:'number',min:2,max:120,step:1,value:3,'aria-label':`Интервал прокрутки ${label}, секунд`}),autoLabel=node('label',{},`Автопрокрутка ${label}`),interval=node('label',{},'Интервал, секунд');autoLabel.prepend(auto);interval.append(seconds);box.append(node('legend',{},'Пролистывание'),autoLabel,interval,node('p',{class:'helptext'},'По умолчанию — 3 секунды. Можно поставить на паузу. Автопрокрутка видеокарточек не включает воспроизведение видео.'));section.prepend(box);
  const sync=()=>{const old=card.querySelector(kind==='photos'?'[data-card-carousel]':'[data-video-block]'),data=read(settings)[kind]||{autoplay:old?.dataset.autoplay==='true',interval:Number(old?.dataset.interval)||3};auto.checked=data.autoplay===true;seconds.value=data.interval||3;};
  const change=()=>{if(!seconds.value||!seconds.checkValidity())return;settings.value=JSON.stringify({...read(settings),[kind]:{autoplay:auto.checked,interval:Number(seconds.value)}});emit(settings);};auto.onchange=change;seconds.oninput=change;form.addEventListener('card:restore',sync);sync();
 }
 const section=editor.querySelector('[data-builder-media="carousel"]');
 if(section){const known=new Set([...section.querySelectorAll('[data-gallery-id]')].map(p=>p.dataset.galleryId)),extra=node('div',{class:'client-gallery'});for(const slide of card.querySelectorAll('[data-slide-id]')){if(known.has(slide.dataset.slideId))continue;const photo=node('figure',{'data-gallery-id':slide.dataset.slideId}),img=slide.querySelector('img');if(img)photo.append(img.cloneNode());extra.append(photo);}if(extra.children.length){section.append(node('p',{},'Ссылки на фотографии из шаблона'),extra);}}
 for(const photo of section?.querySelectorAll('[data-gallery-id]')||[]){const label=node('label',{},'Ссылка при нажатии'),input=node('input',{type:'url',placeholder:'https://example.com',maxlength:2048,'aria-label':'Ссылка при нажатии на фото'});label.className='gallery-photo-link';input.value=read(links)[photo.dataset.galleryId]||'';label.append(input);photo.append(label);
  input.onchange=()=>{const value=input.value.trim(),url=window.WebLinks?.normalize(value);if(value&&!url){input.setCustomValidity('Введите ссылку на сайт.');input.reportValidity();return;}input.setCustomValidity('');const data=read(links);if(url)data[photo.dataset.galleryId]=url;else delete data[photo.dataset.galleryId];input.value=url||'';links.value=JSON.stringify(data);emit(links);};form.addEventListener('card:restore',()=>input.value=read(links)[photo.dataset.galleryId]||'');
 }
 form.addEventListener('input',event=>{if(event.target===settings||event.target===links)apply();});form.addEventListener('card:restore',apply);apply();
})();
