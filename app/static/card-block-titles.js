/* One optional heading per block. Empty overrides hide template headings. */
((root,factory)=>{const api=factory();if(typeof module==='object')module.exports=api;else{root.CardBlockTitles=api;api.mount();}})(typeof window==='object'?window:globalThis,()=>{
 const labels={cover:'Обложка',avatar:'Фото',logo:'Логотип',identity:'Информация о себе',bio:'О себе',save:'Сохранение контакта',contacts:'Контакты',socials:'Соцсети',carousel:'Карусель фотографий',video:'Видео',document:'PDF-файл',map:'Адрес',booking:'Запись',business:'График работы',daisy:'Контакты по кругу',primaryAction:'Главная кнопка'};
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
  function paint(){const titles=read();for(const title of slots()){const text=resolve(titles,title.dataset.blockTitle,fallback(title));if(title.textContent!==text)title.textContent=text;title.hidden=!text;}for(const binding of bindings)if(document.activeElement!==binding.input)binding.input.value=titleValue(binding.key);window.CardBlockSettings?.refresh();}
  const bindings=[];
  const persist=titles=>{source.value=JSON.stringify(titles);source.dispatchEvent(new Event('input',{bubbles:true}));paint();};
  function titleValue(key){const title=slots().find(el=>el.dataset.blockTitle===key);return resolve(read(),key,title?fallback(title):'');}
  function enhance(host){
   window.CardBlockSettings?.enhance(host,host.dataset.blockTitleEditor);
   const keys=(host.dataset.blockTitleEditor||'').split(' ').filter(valid);
   for(const [index,key]of keys.entries()){
    let binding=bindings.find(entry=>entry.host===host&&entry.index===index);
    if(!binding){
     const group=node('div',{class:'block-title-editor'}),label=node('label'),caption=node('span',{},'Заголовок блока'),input=node('input',{type:'text',maxlength:120,'aria-label':'Заголовок блока',placeholder:'Без заголовка'});
     label.append(caption,input);const remove=node('button',{type:'button',class:'text-button'},'Удалить заголовок'),restore=node('button',{type:'button',class:'text-button'},'Вернуть название из шаблона');
     group.append(label,remove,restore);const head=host.querySelector('.builder-dialog-head');if(head)head.after(group);else host.prepend(group);
     binding={host,index,input,caption,key};bindings.push(binding);
     input.addEventListener('input',()=>persist(update(read(),binding.key,input.value)));
     input.addEventListener('keydown',event=>{if(event.key==='Enter'){event.preventDefault();event.stopPropagation();}});
     remove.addEventListener('click',()=>{input.value='';persist(update(read(),binding.key,''));});
     restore.addEventListener('click',()=>{persist(reset(read(),binding.key));input.value=titleValue(binding.key);});
    }
    binding.key=key;binding.input.value=titleValue(key);
    binding.caption.textContent=keys.length>1?'Заголовок блока: '+(labels[key]||key):'Заголовок блока';binding.input.setAttribute('aria-label',binding.caption.textContent);
   }
  }
  api.enhance=enhance;api.refresh=paint;api.set=(key,text)=>persist(update(read(),key,text));api.get=(key,defaultTitle)=>resolve(read(),key,defaultTitle===undefined?titleValue(key):defaultTitle);
  editor.querySelectorAll?.('[data-block-title-editor]').forEach(enhance);
  let queued=false;form.addEventListener('input',()=>{if(queued)return;queued=true;queueMicrotask(()=>{queued=false;paint();});});card.addEventListener('card:layout-applied',paint);paint();
 }
 return api;
});
