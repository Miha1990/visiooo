/* One optional heading per block. Empty overrides hide template headings. */
((root,factory)=>{const api=factory();if(typeof module==='object')module.exports=api;else{root.CardBlockTitles=api;api.mount();}})(typeof window==='object'?window:globalThis,()=>{
 const labels={cover:'Обложка',avatar:'Фото',logo:'Логотип',identity:'Информация о себе',bio:'О себе',save:'Сохранение контакта',contacts:'Контакты',socials:'Соцсети',carousel:'Карусель фотографий',video:'Видео',document:'PDF-файл',map:'Адрес',business:'График работы',daisy:'Контакты по кругу',primaryAction:'Главная кнопка'};
 const valid=key=>Object.hasOwn(labels,key)||/^text-[a-f0-9]{8}$/.test(key);
 const resolve=(titles,key,fallback='')=>Object.hasOwn(titles,key)?titles[key]:fallback;
 const update=(titles,key,text)=>valid(key)?{...titles,[key]:Array.from(String(text).replace(/[\x00-\x1f\x7f]/g,'').trim()).slice(0,120).join('')}:titles;
 const reset=(titles,key)=>{const next={...titles};delete next[key];return next;};
 const api={resolve,update,reset,mount};
 function mount(){
  const form=document.getElementById('editor-form'),source=form?.elements.namedItem('block_titles'),card=document.querySelector('.phone-preview .contact-card');if(!source||!card)return;
  const editor=form.closest('.editor'),node=(tag,attrs={},text)=>{const el=document.createElement(tag);for(const [key,value]of Object.entries(attrs))el.setAttribute(key,value);if(text!==undefined)el.textContent=text;return el;};
  const read=()=>{try{const value=JSON.parse(source.value||'{}');return value&&typeof value==='object'&&!Array.isArray(value)?value:{};}catch{return {};}};
  const blocks=()=>{try{return JSON.parse(form.elements.namedItem('text_blocks_data')?.value||'[]');}catch{return [];}};
  function slots(){
   for(const el of card.querySelectorAll('[data-layout-block]')){
    const key=el.dataset.layoutBlock;if(!valid(key)||el.querySelector(`[data-block-title="${key}"]`))continue;
    let title=key.startsWith('text-')?el.querySelector('[data-disclosure-title]'):null;
    if(!title){title=node('span',{class:'card-block-title',role:'heading','aria-level':'2'});el.prepend(title);}
    title.dataset.blockTitle=key;title.dataset.titleDefault=title.textContent||'';title.classList.add('card-block-title');
   }
   return [...card.querySelectorAll('[data-block-title]')];
  }
  function fallback(title){const key=title.dataset.blockTitle;
   if(key==='map')return form.elements.namedItem('map_title')?.value||'';
   if(key.startsWith('text-'))return blocks().find(block=>block.id===key)?.title||'';
   return title.dataset.titleDefault||'';
  }
  function paint(){const titles=read();for(const title of slots()){const text=resolve(titles,title.dataset.blockTitle,fallback(title));if(title.textContent!==text)title.textContent=text;title.hidden=!text;}}
  let dialog,select,input,active='carousel';
  const persist=titles=>{source.value=JSON.stringify(titles);source.dispatchEvent(new Event('input',{bubbles:true}));paint();};
  function fill(){const title=slots().find(el=>el.dataset.blockTitle===active);input.value=resolve(read(),active,title?fallback(title):'');select.value=active;}
  function open(key){
   if(!dialog){
    dialog=node('dialog',{class:'builder-dialog','aria-label':'Заголовки блоков'});const head=node('div',{class:'builder-dialog-head'}),close=node('button',{type:'button',class:'builder-close'},'Готово');head.append(node('h2',{},'Заголовки блоков'),close);close.addEventListener('click',()=>dialog.close());
    select=node('select',{'aria-label':'Блок'});const selection=node('label',{},'Блок');selection.append(select);
    input=node('input',{type:'text',maxlength:120,'aria-label':'Заголовок блока',placeholder:'Без заголовка'});const caption=node('label',{},'Заголовок блока');caption.append(input);
    const remove=node('button',{type:'button',class:'button secondary'},'Удалить заголовок'),restore=node('button',{type:'button',class:'text-button'},'Вернуть название из шаблона');
    dialog.append(head,selection,caption,node('p',{class:'helptext'},'Пустое поле убирает заголовок. Содержимое блока останется.'),remove,restore);form.append(dialog);window.DialogBackdrop?.bind(dialog);
    select.addEventListener('change',()=>{active=select.value;fill();});input.addEventListener('input',()=>{persist(update(read(),active,input.value));});
    remove.addEventListener('click',()=>{persist(update(read(),active,''));fill();});restore.addEventListener('click',()=>{persist(reset(read(),active));fill();});
    dialog.addEventListener('keydown',event=>{if(event.key==='Enter'&&event.target===input){event.preventDefault();dialog.close();}});
   }
   const keys=[...new Set(slots().map(el=>el.dataset.blockTitle))];select.replaceChildren();for(const next of keys)select.append(node('option',{value:next},labels[next]||'Текстовый блок '+(blocks().findIndex(block=>block.id===next)+1)));
   active=keys.includes(key)?key:keys.includes(active)?active:keys[0];if(!active)return;fill();dialog.showModal();input.focus();
  }
  api.open=open;api.refresh=paint;api.set=(key,text)=>persist(update(read(),key,text));api.get=(key,fallback='')=>resolve(read(),key,fallback);
  let queued=false;form.addEventListener('input',()=>{if(queued)return;queued=true;queueMicrotask(()=>{queued=false;paint();});});card.addEventListener('card:layout-applied',paint);paint();
 }
 return api;
});
