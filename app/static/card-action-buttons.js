/* One editor for action buttons in customer cards and administrator templates. */
(() => {
 const form=document.getElementById('editor-form'),editor=document.querySelector('.editor'),card=document.querySelector('.phone-preview .contact-card');
 const source=form?.elements.namedItem('button_settings');if(!source||!card||!window.ButtonAppearance)return;
 let settings={};try{settings=JSON.parse(source.value||'{}');}catch{}
 const node=(tag,attrs={},text)=>{const el=document.createElement(tag);for(const [key,value]of Object.entries(attrs))el.setAttribute(key,value);if(text!==undefined)el.textContent=text;return el;};
 const button=(text,fn)=>{const el=node('button',{type:'button',class:'button secondary'},text);el.addEventListener('click',fn);return el;};
 const labelOf=role=>role==='save'?card.querySelector('[data-save-label]'):card.querySelector('[data-primary-label]');
 const fallbackLabel=labelOf('save')?.textContent||'Сохранить контакт';
 const target=role=>card.querySelector(role==='save'?'.contact-save':'[data-primary-action] a');
 let iconMap={};try{iconMap=JSON.parse(card.dataset.iconMap||'{}');}catch{}
 const fallback=role=>role==='save'&&iconMap.save||new URL('icons/'+(role==='save'?'save':'link')+'.svg',document.querySelector('script[src*="card-action-buttons."]').src).href;
 const originals=new Map(['save','primary'].map(role=>[role,role==='save'&&card.classList.contains('designed-card')?[node('img',{class:'design-contact-icon',src:fallback(role),alt:'',width:24,height:24})]:[]]));
 function paint(event){
  if(event?.target===source){try{settings=JSON.parse(source.value||'{}');}catch{}}
  for(const role of ['save','primary']){
   const el=target(role),value=settings[role]||{};if(!el)continue;
   window.ButtonAppearance.apply(el,value.style||{});
   if(value.icon)window.ButtonIcon.apply(el,{kind:role,value:'',icon:value.icon},fallback(role));
   else if(el.dataset.actionIconConfigured==='true'){
    el.querySelectorAll(':scope>.button-icon,:scope>img').forEach(img=>img.remove());el.classList.remove('has-button-icon');delete el.dataset.iconPosition;for(const img of originals.get(role))el.prepend(img.cloneNode(true));
   }
   el.dataset.actionIconConfigured=String(Boolean(value.icon));
   const label=labelOf(role);if(role==='save'&&label){const text=value.label??fallbackLabel;if(label.textContent!==text)label.textContent=text;label.hidden=!text;el.setAttribute('aria-label',text||'Сохранить контакт');}
  }
  window.CardTypography?.refresh(card);
 }
 const dialog=node('dialog',{class:'builder-dialog','aria-label':'Оформление кнопки'}),head=node('div',{class:'builder-dialog-head'}),heading=node('h2'),caption=node('input',{type:'text',maxlength:80,'aria-label':'Название кнопки'}),iconButton=button('Выбрать и настроить значок',openIcon),sample=node('div',{class:'button-style-preview'}),sampleButton=node('span'),message=node('p',{class:'builder-error',role:'alert'});
 head.append(heading,button('Закрыть',()=>dialog.close()));sample.append(sampleButton);dialog.append(head,node('label',{},'Название кнопки'),caption,iconButton,sample,message);form.append(dialog);
 let role='save';
 function persist(){source.value=JSON.stringify(settings);source.dispatchEvent(new Event('input',{bubbles:true}));paint();preview();}
 const controls=window.ButtonAppearance.controls(style=>{(settings[role]??={}).style=style;persist();});dialog.append(controls.element,button('Готово',()=>dialog.close()));
 function preview(){
  const value=settings[role]||{},el=target(role);sampleButton.replaceChildren();
  if(value.icon){const icon=window.ButtonIcon.create({kind:role,value:'',icon:value.icon},fallback(role));if(icon)sampleButton.append(icon);}
  else for(const icon of originals.get(role))sampleButton.append(icon.cloneNode(true));
  const text=role==='save'?(value.label??fallbackLabel):(form.elements.namedItem('action_label')?.value||labelOf('primary')?.textContent||'Главная кнопка');
  sampleButton.append(node('span',{},text));sampleButton.dataset.iconPosition=value.icon?.position||el?.dataset.iconPosition||'left';window.ButtonAppearance.apply(sampleButton,value.style||{});
  const accent=getComputedStyle(card).getPropertyValue('--accent');sample.style.setProperty('--accent',accent);
 }
 async function openIcon(){
  const current=role;iconButton.disabled=true;message.textContent='';
  try{await window.IconSettings.open({item:{kind:role,value:'',label:caption.value},icon:settings[role]?.icon||{...window.ButtonIcon.defaults},fallback:fallback(role),uploadUrl:`/app/cards/${editor.dataset.cardId}/icons/upload`,csrf:form.elements.namedItem('csrfmiddlewaretoken').value,
   onChange:icon=>{if(role!==current)return;if(icon)(settings[role]??={}).icon=icon;else delete (settings[role]??={}).icon;persist();}});}
  catch{message.textContent='Не удалось открыть библиотеку значков. Повторите попытку.';}finally{iconButton.disabled=false;}
 }
 caption.addEventListener('input',()=>{if(role==='save')(settings.save??={}).label=caption.value;else{const input=form.elements.namedItem('action_label');input.value=caption.value;input.dispatchEvent(new Event('input',{bubbles:true}));}persist();});
 dialog.addEventListener('keydown',event=>{if(event.key==='Enter'&&event.target.tagName==='INPUT'){event.preventDefault();dialog.close();}});
 function open(next='save'){
  role=next;dialog.dataset.blockTitleEditor=role==='primary'?'primaryAction':role;window.CardBlockTitles?.enhance(dialog);message.textContent='';heading.textContent=role==='save'?'Кнопка «Сохранить контакт»':'Оформление главной кнопки';caption.value=role==='save'?(settings.save?.label??fallbackLabel):(form.elements.namedItem('action_label')?.value||'');controls.set(settings[role]?.style||{});preview();dialog.showModal();
 }
 form.addEventListener('input',paint);window.CardActionButtons={open};paint();
})();
