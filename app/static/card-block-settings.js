/* Shared block behaviour in the editor and on published cards. */
(() => {
 const labels={cover:'Обложка',avatar:'Фото',logo:'Логотип',identity:'Информация',bio:'О себе',save:'Сохранить контакт',contacts:'Контакты',socials:'Соцсети',carousel:'Фотографии',video:'Видео',document:'Документы',map:'Адрес',booking:'Запись',business:'График работы',daisy:'Контакты',primaryAction:'Главная кнопка'};
 const form=document.getElementById('editor-form'),source=form?.elements.namedItem('block_settings');
 const parse=text=>{try{return JSON.parse(text||'{}')||{};}catch{return {};}};
 const read=card=>source?parse(source.value):parse(card.querySelector('[data-card-block-settings] script')?.textContent);
 const node=(tag,attrs={},text)=>{const el=document.createElement(tag);for(const [k,v]of Object.entries(attrs))el.setAttribute(k,v);if(text!==undefined)el.textContent=text;return el;};
 const valid=key=>Object.hasOwn(labels,key)||/^text-[a-f0-9]{8}$/.test(key);
 const bindings=new Map();
 function apply(card){
  const settings=read(card);
  // Read the original background after removing our override, including theme gradients.
  card.querySelectorAll('.has-block-opacity').forEach(el=>el.classList.remove('has-block-opacity','block-background-relative'));
  const imageTargets=new Set([...card.querySelectorAll('[data-image-block-target]')].map(button=>button.dataset.imageBlockTarget));
  for(const block of card.querySelectorAll('[data-layout-block]')){
   const key=block.dataset.layoutBlock,config=settings[key]||{};
   block.classList.toggle('block-image-controlled',imageTargets.has(key));
   if(config.opacity!==undefined&&config.opacity<100){
    for(const surface of [block,...block.querySelectorAll('[data-layout-button],.card-pdf-button')]){
     const style=getComputedStyle(surface);
     surface.style.setProperty('--block-background',style.background);
     surface.style.setProperty('--block-opacity',String(config.opacity/100));
     surface.classList.toggle('block-background-relative',style.position==='static');
     surface.classList.add('has-block-opacity');
    }
   }
   let toggle=block.querySelector(':scope > [data-block-disclosure-toggle]');
   if(!config.collapsible&&!imageTargets.has(key)){toggle?.remove();block.classList.remove('block-collapsible','block-collapsed');continue;}
   if(!toggle){
    toggle=node('button',{type:'button',class:'block-disclosure-toggle','data-block-disclosure-toggle':'','aria-expanded':'false'});
    const icon=node('span',{class:'block-disclosure-icon','aria-hidden':'true'},'▦'),caption=node('span',{'data-block-disclosure-caption':''}),arrow=node('span',{class:'block-disclosure-arrow','aria-hidden':'true'},'›');
    toggle.append(icon,caption,arrow);block.prepend(toggle);block.classList.add('block-collapsed');
    toggle.addEventListener('click',event=>{event.preventDefault();event.stopPropagation();const closed=block.classList.toggle('block-collapsed');toggle.setAttribute('aria-expanded',String(!closed));card.dispatchEvent(new CustomEvent('card:block-toggled',{bubbles:true}));});
   }
   block.classList.add('block-collapsible');
   const details=block.querySelector(':scope > [data-card-disclosure]');if(details)details.open=true;
   const title=block.querySelector('[data-block-title]'),caption=toggle.querySelector('[data-block-disclosure-caption]');
   const text=title?.textContent.trim()||labels[key]||'Товары';if(caption.textContent!==text)caption.textContent=text;
   // Reuse the block's selected icon, including custom uploaded icons.
   const icon=block.querySelector(':scope > .block-panel-icon,:scope > .design-block-icon:not([hidden])')||card.querySelector(`[data-block-icon-bank] [data-icon-for="${key}"]`),slot=toggle.querySelector('.block-disclosure-icon');
   if(icon&&slot.dataset.signature!==icon.outerHTML){slot.replaceChildren(icon.cloneNode(true));slot.dataset.signature=icon.outerHTML;}
  }
 }
 function refresh(){document.querySelectorAll('.contact-card').forEach(apply);for(const [host,binding]of bindings){const data=source?parse(source.value):{};for(const row of binding.rows){const config=data[row.key]||{};const forced=Boolean(document.querySelector(`.contact-card [data-image-block-target="${row.key}"]`));row.check.checked=Boolean(config.collapsible)||forced;row.check.disabled=forced;row.check.title=forced?'Раскрытие управляется фотокнопкой. Чтобы отключить его, измените действие фотокнопки.':'';row.range.value=100-(config.opacity??100);row.output.textContent=row.range.value+'%';}}}
 function enhance(host,keys=''){
  if(!source||!host)return;keys=keys.split(' ').filter(valid).join(' ');
  let binding=bindings.get(host);if(binding?.keys===keys)return;
  binding?.group.remove();const group=node('div',{class:'block-behaviour-settings'});binding={keys,group,rows:[]};bindings.set(host,binding);
  if(!keys)return;
  for(const key of keys.split(' ')){
   const box=node('fieldset'),legend=node('legend',{},keys.includes(' ')?'Настройки: '+(labels[key]||key):'Настройки блока'),label=node('label'),check=node('input',{type:'checkbox'}),transparency=node('label',{},'Прозрачность фона '),range=node('input',{type:'range',min:0,max:100,step:1,'aria-label':'Прозрачность фона'}),output=node('output');
   label.append(check,document.createTextNode(' Раскрывать по нажатию'));transparency.append(output,range);box.append(legend,label,transparency);group.append(box);
   const change=()=>{const settings=parse(source.value);settings[key]={...settings[key],collapsible:check.checked,opacity:100-Number(range.value)};source.value=JSON.stringify(settings);source.dispatchEvent(new Event('input',{bubbles:true}));};
   check.addEventListener('change',change);range.addEventListener('input',change);binding.rows.push({key,check,range,output});
  }
  const head=host.querySelector('.builder-dialog-head');if(head)head.after(group);else host.append(group);refresh();
 }
 window.CardBlockSettings={enhance,refresh,toggle(card,key){if(!card||!/^(?:[a-zA-Z]+|text-[a-f0-9]{8})$/.test(key))return;apply(card);card.querySelector(`[data-layout-block="${key}"] > [data-block-disclosure-toggle]`)?.click();}};
 form?.addEventListener('input',()=>queueMicrotask(refresh));
 for(const card of document.querySelectorAll('.contact-card'))card.addEventListener('card:layout-applied',()=>apply(card));
 refresh();
})();
