/* Shared block behaviour in the editor and on published cards. */
(() => {
 const labels={cover:'Обложка',avatar:'Фото',logo:'Логотип',identity:'Информация',bio:'О себе',save:'Сохранить контакт',contacts:'Контакты',socials:'Соцсети',carousel:'Фотографии',video:'Видео',document:'Документы',map:'Адрес',booking:'Запись',business:'График работы',daisy:'Контакты',primaryAction:'Главная кнопка'};
 const form=document.getElementById('editor-form'),source=form?.elements.namedItem('block_settings');
 const parse=text=>{try{return JSON.parse(text||'{}')||{};}catch{return {};}};
 const read=card=>source?parse(source.value):parse(card.querySelector('[data-card-block-settings] script')?.textContent);
 const node=(tag,attrs={},text)=>{const el=document.createElement(tag);for(const [k,v]of Object.entries(attrs))el.setAttribute(k,v);if(text!==undefined)el.textContent=text;return el;};
 const valid=key=>Object.hasOwn(labels,key)||/^text-[a-f0-9]{8}$/.test(key);
 const bindings=new Map();
 const layout=card=>window.CardLayout?.get(card)||parse(card.querySelector('[data-card-layout] script')?.textContent);
 const headerStyle=(card,key,config)=>({variant:'filled',...(config.opacity!==undefined?{backgroundOpacity:config.opacity}:{}),...(config.style??layout(card).blocks?.[key]?.style??{})});
 function titleControls(box,key){
  const group=node('fieldset',{class:'disclosure-title-controls'}),sizeLabel=node('label',{},'Размер заголовка, px'),size=node('input',{type:'range',min:8,max:48,step:1,'aria-label':'Размер заголовка, px'}),output=node('output'),colorLabel=node('label',{},'Цвет заголовка'),color=node('input',{type:'color','aria-label':'Цвет заголовка'}),reset=node('button',{type:'button'},'Сбросить оформление заголовка');
  group.append(node('legend',{},'Оформление заголовка'));sizeLabel.append(size,output);colorLabel.append(color);group.append(sizeLabel,colorLabel,reset);box.append(group);
  const change=patch=>{const card=document.querySelector('.phone-preview .contact-card'),settings=parse(source.value),config=settings[key]??={},style=headerStyle(card,key,config);for(const [name,value]of Object.entries(patch)){if(value===null)delete style[name];else style[name]=value;}config.style=style;source.value=JSON.stringify(settings);source.dispatchEvent(new Event('input',{bubbles:true}));};
  size.addEventListener('input',()=>change({fontSize:Number(size.value)}));color.addEventListener('input',()=>change({textColor:color.value}));reset.addEventListener('click',()=>change({fontSize:null,textColor:null}));
  return {group,set(style,visible){group.hidden=!visible;size.value=style.fontSize??16;output.textContent=style.fontSize===undefined?'Как в оформлении':style.fontSize+' px';color.value=style.textColor||'#263342';}};
 }
 function opacity(surfaces,value){
  if(value===undefined||value>=100)return;
  for(const surface of surfaces)window.ButtonAppearance?.background(surface,value);
 }
 function apply(card){
  const settings=read(card);
  // Read the original background after removing our override, including theme gradients.
  card.querySelectorAll('.has-block-opacity').forEach(el=>{el.classList.remove('has-block-opacity','block-background-relative');el.style.removeProperty('--block-opacity');el.style.removeProperty('--block-background');});
  const imageTargets=new Set([...card.querySelectorAll('[data-image-block-target]')].map(button=>button.dataset.imageBlockTarget));
  for(const block of card.querySelectorAll('[data-layout-block]')){
   const key=block.dataset.layoutBlock,config=settings[key]||{};
   block.classList.toggle('block-image-controlled',imageTargets.has(key));
   const details=block.querySelector(':scope > [data-card-disclosure]');
   let toggle=block.querySelector(':scope > [data-block-disclosure-toggle]');
   if(!config.collapsible&&!details&&!imageTargets.has(key)){if(toggle)window.ButtonAppearance?.apply(block,layout(card).blocks?.[key]?.style||{});toggle?.remove();block.classList.remove('block-collapsible','block-collapsed');if(block.dataset.backgroundOpacity===undefined)opacity([block,...block.querySelectorAll('[data-layout-button],.card-pdf-button')],config.opacity);continue;}
   if(!toggle){
    toggle=node('button',{type:'button',class:'block-disclosure-toggle','data-block-disclosure-toggle':'','aria-expanded':'false'});
    const icon=node('span',{class:'block-disclosure-icon','aria-hidden':'true'},'▦'),caption=node('span',{'data-block-disclosure-caption':''}),arrow=node('span',{class:'block-disclosure-arrow','aria-hidden':'true'},'›');
    toggle.append(icon,caption,arrow);block.prepend(toggle);block.classList.add('block-collapsed');
    toggle.addEventListener('click',event=>{event.preventDefault();event.stopPropagation();const closed=block.classList.toggle('block-collapsed');toggle.setAttribute('aria-expanded',String(!closed));card.dispatchEvent(new CustomEvent('card:block-toggled',{bubbles:true}));});
   }
   block.classList.add('block-collapsible');
   if(details){details.open=true;details.id||='disclosure-content-'+key;toggle.setAttribute('aria-controls',details.id);}
   window.ButtonAppearance?.apply(block,{});
   window.ButtonAppearance?.apply(toggle,headerStyle(card,key,config));
   const title=block.querySelector('[data-block-title]'),caption=toggle.querySelector('[data-block-disclosure-caption]');
   const text=title?.textContent.trim()||labels[key]||'Товары';if(caption.textContent!==text)caption.textContent=text;
   // Reuse the block's selected icon, including custom uploaded icons.
   const icon=block.querySelector(':scope > .block-panel-icon,:scope > .design-block-icon:not([hidden])')||card.querySelector(`[data-block-icon-bank] [data-icon-for="${key}"]`),slot=toggle.querySelector('.block-disclosure-icon');
   if(icon&&slot.dataset.signature!==icon.outerHTML){slot.replaceChildren(icon.cloneNode(true));slot.dataset.signature=icon.outerHTML;}
   if(!icon&&slot.dataset.signature){slot.textContent='▦';delete slot.dataset.signature;}
   slot.hidden=Boolean(icon&&!icon.matches('img,svg,.button-icon')&&!icon.querySelector('img,svg,.button-icon'));
   opacity([toggle],headerStyle(card,key,config).backgroundOpacity);
  }
  for(const el of card.querySelectorAll('[data-background-opacity]'))window.ButtonAppearance?.background(el,Number(el.dataset.backgroundOpacity));
 }
 function refresh(){document.querySelectorAll('.contact-card').forEach(apply);for(const [host,binding]of bindings){const data=source?parse(source.value):{},card=document.querySelector('.phone-preview .contact-card');for(const row of binding.rows){const config=data[row.key]||{};const forced=Boolean(card?.querySelector(`[data-image-block-target="${row.key}"]`)),native=Boolean(card?.querySelector(`[data-layout-block="${row.key}"] > [data-card-disclosure]`));row.check.checked=Boolean(config.collapsible)||forced||native;row.check.disabled=forced||native;row.check.title=forced?'Раскрытие управляется фотокнопкой. Чтобы отключить его, измените действие фотокнопки.':native?'Этот блок — раскрывающийся список.':'';row.range.value=100-(config.opacity??100);row.output.textContent=row.range.value+'%';row.title.set(headerStyle(card,row.key,config),row.check.checked);if(row.appearance){for(const control of row.appearance.element.querySelectorAll('[aria-label="?????? ??????"],[aria-label="???? ??????"]'))control.parentElement.hidden=row.check.checked;row.iconButton.hidden=!row.check.checked;row.appearance.set(row.check.checked?headerStyle(card,row.key,config):{...(config.opacity!==undefined?{backgroundOpacity:config.opacity}:{}),...layout(card).blocks?.[row.key]?.style});}}}}
 function enhance(host,keys='',options={}){
  if(!source||!host)return;keys=keys.split(' ').filter(valid).join(' ');
  const withAppearance=options.appearance!==false;
  let binding=bindings.get(host);if(binding?.keys===keys&&binding.withAppearance===withAppearance)return;
  binding?.group.remove();const group=node('div',{class:'block-behaviour-settings'});binding={keys,withAppearance,group,rows:[]};bindings.set(host,binding);
  if(!keys)return;
  for(const key of keys.split(' ')){
   const box=node('fieldset'),legend=node('legend',{},keys.includes(' ')?'Настройки: '+(labels[key]||key):'Настройки блока'),label=node('label'),check=node('input',{type:'checkbox'}),transparency=node('label',{},'Прозрачность фона '),range=node('input',{type:'range',min:0,max:100,step:1,'aria-label':'Прозрачность фона'}),output=node('output');
   label.append(check,document.createTextNode(' Раскрывать по нажатию'));transparency.append(output,range);box.append(legend,label);group.append(box);
   const change=()=>{const settings=parse(source.value);settings[key]={...settings[key],collapsible:check.checked,opacity:100-Number(range.value)};source.value=JSON.stringify(settings);source.dispatchEvent(new Event('input',{bubbles:true}));};
   const row={key,check,range,output,title:titleControls(box,key)};
   if(withAppearance&&window.ButtonAppearance){
    row.appearance=window.ButtonAppearance.controls(style=>{if(check.checked){const settings=parse(source.value);(settings[key]??={}).style=style;source.value=JSON.stringify(settings);source.dispatchEvent(new Event('input',{bubbles:true}));}else{const card=document.querySelector('.phone-preview .contact-card'),data=structuredClone(layout(card)),cfg=((data.blocks??={})[key]??={});cfg.style=style;delete cfg.backgroundColor;delete cfg.radius;window.CardLayout.set(card,data);const field=form.elements.namedItem('layout_data');field.value=JSON.stringify(data);field.dispatchEvent(new Event('input',{bubbles:true}));}});
    const appearance=node('details',{class:'block-appearance-section'});appearance.append(node('summary',{},'Оформление'),row.appearance.element);
    row.iconButton=node('button',{type:'button',class:'button secondary'},'Выбрать значок списка');box.append(row.iconButton,appearance);
    row.iconButton.addEventListener('click',async()=>{const editor=form.closest('.editor'),icons=form.elements.namedItem('button_settings'),card=editor.querySelector('.contact-card'),fallback=new URL('icons/link.svg',document.querySelector('script[src*="card-block-settings."]').src).href;
     try{await window.IconSettings.open({item:{kind:key,label:card.querySelector(`[data-layout-block="${key}"] [data-block-title]`)?.textContent||labels[key]||'Список',value:''},icon:parse(icons.value)[key]?.icon||{...window.ButtonIcon.defaults},fallback,uploadUrl:`/app/cards/${editor.dataset.cardId}/icons/upload`,csrf:form.elements.namedItem('csrfmiddlewaretoken').value,onChange:icon=>{const settings=parse(icons.value);(settings[key]??={}).icon=icon||{source:'none',enabled:false};icons.value=JSON.stringify(settings);window.CardResponsive.setBlockIcon(card,key,settings[key].icon,fallback);icons.dispatchEvent(new Event('input',{bubbles:true}));}});}catch{row.iconButton.textContent='Не удалось открыть значки. Повторить';}
    });
   }
   check.addEventListener('change',change);range.addEventListener('input',change);binding.rows.push(row);
  }
  const head=host.querySelector('.builder-dialog-head');if(head)head.after(group);else host.append(group);refresh();
 }
 window.CardBlockSettings={enhance,refresh,toggle(card,key){if(!card||!/^(?:[a-zA-Z]+|text-[a-f0-9]{8})$/.test(key))return;apply(card);card.querySelector(`[data-layout-block="${key}"] > [data-block-disclosure-toggle]`)?.click();}};
 form?.addEventListener('input',()=>queueMicrotask(refresh));
 for(const card of document.querySelectorAll('.contact-card'))card.addEventListener('card:layout-applied',()=>apply(card));
 refresh();
})();
