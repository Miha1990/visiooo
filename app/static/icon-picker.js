const node=(tag,attrs={},text)=>{const el=document.createElement(tag);for(const [key,value]of Object.entries(attrs))el.setAttribute(key,value);if(text!==undefined)el.textContent=text;return el;};
const stored=key=>{try{const data=JSON.parse(localStorage.getItem('visiooo-icons-'+key)||'[]');return Array.isArray(data)?data.filter(n=>typeof n==='string').slice(0,100):[];}catch{return [];}};
const store=(key,values)=>{try{localStorage.setItem('visiooo-icons-'+key,JSON.stringify([...new Set(values)].slice(0,key==='recent'?40:100)));}catch{}};

export async function open(options){
  const original=options.icon?structuredClone(options.icon):null;
  let icon={...ButtonIcon.defaults,...options.icon},page=0,tab='catalog',generation=0,timer,controller,closed=false,activeName='',more=false,uploading=false;
  const dialog=node('dialog',{class:'icon-picker','aria-label':'Иконка кнопки'}),header=node('div',{class:'icon-picker-header'}),body=node('div',{class:'icon-picker-body'}),catalog=node('section',{class:'icon-picker-catalog'}),settings=node('section',{class:'icon-picker-settings','aria-label':'Настройки иконки'});
  const search=node('input',{type:'search',placeholder:'Поиск: телефон, торт, магазин…','aria-label':'Поиск иконок'}),collections=node('select',{'aria-label':'Коллекция'}),categories=node('select',{'aria-label':'Категория'}),tabs=node('div',{class:'icon-picker-tabs',role:'group','aria-label':'Разделы библиотеки'}),grid=node('div',{class:'icon-picker-grid','aria-label':'Иконки'}),status=node('p',{class:'helptext',role:'status'}),loadMore=node('button',{type:'button',class:'button secondary'},'Показать ещё');
  collections.append(node('option',{value:''},'Все коллекции'));categories.append(node('option',{value:''},'Все категории'));
  const preview=node('div',{class:'icon-picker-preview','aria-label':'Предпросмотр кнопки'}),license=node('p',{class:'icon-picker-license'}),footer=node('div',{class:'icon-picker-footer'}),cancel=node('button',{type:'button',class:'button secondary'},'Отмена'),done=node('button',{type:'button',class:'button'},'Готово'),close=node('button',{type:'button','aria-label':'Закрыть',class:'text-button'},'Закрыть');
  header.append(node('h2',{},'Иконка кнопки'),close);catalog.append(search,collections,categories,tabs,status,grid,loadMore);body.append(catalog,settings);footer.append(cancel,done);dialog.append(header,body,footer);document.body.append(dialog);
  const fallback=options.fallback;
  function emit(){paint();options.onChange?.(structuredClone(icon));}
  function control(label,tag,attrs,key,values){
    const wrap=node('label',{},label),input=node(tag,attrs);if(values)for(const [value,text]of values)input.append(node('option',{value},text));
    input.value=icon[key]??'';wrap.append(input);settings.append(wrap);
    input.addEventListener(tag==='select'?'change':'input',()=>{icon[key]=attrs.type==='range'?Number(input.value):input.value;emit();});return input;
  }
  const source=control('Источник иконки','select',{},'source',[['none','Без иконки'],['auto','Автоматический подбор'],['library','Из библиотеки'],['custom','Собственное изображение']]);
  const favorite=node('button',{type:'button',class:'button secondary'},'В избранное');settings.append(preview,favorite);
  control('Эффект значка','select',{},'effect',[['none','Обычный'],['glass','Стекло']]);
  const colorMode=control('Цвет','select',{},'colorMode',[['theme','Цвет темы'],['text','Цвет текста кнопки'],['brand','Оригинальный цвет'],['custom','Свой цвет']]);
  dialog.style.setProperty('--accent',options.themeColor||'#2457db');
  settings.append(node('p',{class:'helptext'},'Цвет темы задаётся в разделе «Цветовая гамма» и применяется ко всем иконкам с этой настройкой.'));
  function colorControl(label,key){
    const wrap=node('div',{class:'icon-picker-color'}),input=node('input',{type:'text',maxlength:7,placeholder:'#263342','aria-label':label}),button=node('button',{type:'button',class:'text-button'},'Выбрать цвет');
    input.value=icon[key]||'';wrap.append(node('label',{},label),input,button);settings.append(wrap);
    input.addEventListener('input',()=>{const valid=/^#[0-9a-fA-F]{6}$/.test(input.value)||key==='backgroundColor'&&!input.value;input.setCustomValidity(valid?'':'Введите цвет #RRGGBB.');if(valid){icon[key]=input.value||null;emit();}});
    let picker;button.addEventListener('click',()=>{if(!/^#[0-9a-fA-F]{6}$/.test(input.value))input.value='#263342';picker??=CardColorPicker.create(button,input,dialog);picker.open();});
    return {input,button};
  }
  const color=colorControl('Свой цвет HEX','color');
  const size=control('Размер значка, px','input',{type:'range',min:12,max:48,step:1},'size'),sizeValue=node('output',{},String(icon.size));settings.append(sizeValue);
  const position=control('Расположение','select',{},'position',[['left','Слева от текста'],['right','Справа от текста'],['top','Сверху текста'],['bottom','Под текстом'],['only','Только иконка']]);
  control('Расстояние до текста, px','input',{type:'range',min:0,max:24,step:1},'gap');
  control('Форма фона','select',{},'backgroundShape',[['none','Без фона'],['circle','Круг'],['square','Квадрат'],['rounded','Скруглённый квадрат']]);
  colorControl('Цвет фона HEX','backgroundColor');control('Размер области фона, px','input',{type:'range',min:16,max:80,step:1},'backgroundSize');
  const upload=node('input',{type:'file',accept:'.svg,.png,.webp,image/svg+xml,image/png,image/webp','aria-label':'Загрузить собственную иконку'});settings.append(node('p',{class:'helptext'},'SVG, PNG или WebP до 512 КБ. Изображения сохраняются в вашем кабинете.'),upload,license);
  if(!options.uploadUrl){upload.disabled=true;}
  function paint(){
    icon.enabled=icon.source!=='none';source.value=icon.source;sizeValue.textContent=String(icon.size);
    const name=icon.source==='library'?icon.name:ButtonIcon.detect(options.item)[0];activeName=name;
    const meta=ButtonIcon.metadata.get(icon.source==='custom'?icon.customAssetId:name);
    const cannotColor=meta&&!meta.monochrome;
    if(cannotColor)icon.colorMode='brand';colorMode.value=icon.colorMode;colorMode.disabled=cannotColor;color.input.disabled=cannotColor||icon.colorMode!=='custom';color.button.disabled=color.input.disabled;
    const anchor=node('a',{class:'builder-contact-button','aria-label':options.item.label||'Контакт'});anchor.append(node('span',{},options.item.label||''));
    ButtonIcon.apply(anchor,{...options.item,icon},fallback);anchor.style.setProperty('--design-text',options.textColor||'#263342');preview.replaceChildren(anchor);
    favorite.disabled=icon.source!=='library';favorite.textContent=stored('favorites').includes(icon.name)?'Убрать из избранного':'Добавить в избранное';
    license.replaceChildren();const info=meta?.license;
    if(info){const title=info.name||name,author=info.author?.name||'',terms=info.license;license.append(node('span',{},[title,author,terms?.title].filter(Boolean).join(' · ')));try{const url=new URL(terms?.url);if(['https:','http:'].includes(url.protocol))license.append(node('a',{href:url.href,target:'_blank',rel:'noopener noreferrer'},'Лицензия'));}catch{}}
    grid.querySelectorAll('[data-icon-name]').forEach(el=>el.setAttribute('aria-pressed',String(el.dataset.iconName===icon.name&&icon.source==='library')));
  }
  async function auto(){
    if(icon.source!=='auto')return;const name=ButtonIcon.detect(options.item)[0];
    try{await ButtonIcon.resolve(name);if(!closed&&icon.source==='auto')paint();}catch{if(!closed)status.textContent='Автоматический значок пока недоступен. Используется стандартная иконка.';}
  }
  if(icon.source==='custom'&&icon.customAssetId)fetch('/app/icon-assets/'+icon.customAssetId+'?info=1').then(r=>r.ok?r.json():Promise.reject()).then(meta=>{if(!closed){ButtonIcon.metadata.set(meta.id,meta);paint();}}).catch(()=>{});
  source.addEventListener('change',()=>{if(icon.source==='auto')auto();if(icon.source==='none')icon.enabled=false;emit();});
  upload.addEventListener('change',async()=>{
    const file=upload.files[0];if(!file)return;if(file.size>512*1024){status.textContent='Размер файла — не больше 512 КБ.';return;}
    const data=new FormData();data.append('file',file);data.append('csrfmiddlewaretoken',options.csrf);uploading=true;upload.disabled=true;done.disabled=true;status.textContent='Загружаем иконку…';
    try{const response=await fetch(options.uploadUrl,{method:'POST',body:data});const meta=await response.json();if(!response.ok)throw new Error(meta.error||'Не удалось загрузить иконку.');
      if(closed)return;ButtonIcon.metadata.set(meta.id,meta);icon.customAssetId=meta.id;icon.source='custom';if(!meta.monochrome)icon.colorMode='brand';emit();status.textContent='Иконка загружена.';
    }catch(error){if(!closed)status.textContent=error.message;}finally{uploading=false;upload.disabled=false;done.disabled=false;upload.value='';}
  });
  async function choose(name){
    try{await ButtonIcon.resolve(name);if(closed)return;icon.source='library';icon.name=name;icon.customAssetId=null;store('recent',[name,...stored('recent')]);emit();}
    catch(error){status.textContent=error.message;}
  }
  favorite.addEventListener('click',()=>{const values=stored('favorites');store('favorites',values.includes(icon.name)?values.filter(n=>n!==icon.name):[icon.name,...values]);paint();if(tab==='favorites')load();});
  async function thumbnails(names,version,signal){
    let next=0;
    const cells=names.map(name=>{const b=node('button',{type:'button',class:'icon-picker-cell','data-icon-name':name,title:name,'aria-label':name,'aria-pressed':String(icon.source==='library'&&icon.name===name)});b.append(node('span',{},name.split(':')[1]));b.addEventListener('click',()=>choose(name));grid.append(b);return b;});
    await Promise.allSettled(Array.from({length:Math.min(6,names.length)},async()=>{while(next<names.length&&!signal.aborted){const i=next++;try{await ButtonIcon.resolve(names[i],signal);if(version!==generation||closed)return;const picture=ButtonIcon.create({kind:'link',value:'',icon:{...ButtonIcon.defaults,source:'library',name:names[i],size:24}},fallback);cells[i].prepend(picture);}catch{cells[i].classList.add('icon-unavailable');}}}));
  }
  async function load(append=false){
    clearTimeout(timer);controller?.abort();controller=new AbortController();const signal=controller.signal,version=++generation;if(!append){page=0;grid.replaceChildren();}
    status.textContent='Загружаем иконки…';loadMore.hidden=true;
    try{
      let names;
      if(tab==='catalog'){
        const params=new URLSearchParams({q:search.value,collection:collections.value,category:categories.value,page:String(page)});
        const response=await fetch('/app/icons/search?'+params,{signal});const data=await response.json();if(!response.ok)throw new Error(data.error||'Не удалось загрузить каталог.');names=data.icons;more=data.more;
      }else{const all=stored(tab).filter(n=>(!collections.value||n.startsWith(collections.value+':'))&&(!search.value||n.toLowerCase().includes(search.value.toLowerCase())));names=all.slice(page*48,(page+1)*48);more=all.length>(page+1)*48;}
      if(version!==generation||closed)return;status.textContent=names.length?'Выберите иконку.':'Ничего не найдено. Попробуйте другое слово или коллекцию.';
      loadMore.hidden=!more;await thumbnails(names,version,signal);
    }catch(error){if(error.name!=='AbortError'&&version===generation&&!closed)status.textContent=error.message;}
  }
  for(const [value,label]of [['catalog','Каталог'],['recent','Недавние'],['favorites','Избранное']]){const b=node('button',{type:'button','aria-pressed':String(tab===value)},label);b.addEventListener('click',()=>{tab=value;tabs.querySelectorAll('button').forEach(el=>el.setAttribute('aria-pressed',String(el===b)));load();});tabs.append(b);}
  search.addEventListener('input',()=>{controller?.abort();generation++;clearTimeout(timer);timer=setTimeout(()=>load(),300);});collections.addEventListener('change',()=>load());categories.addEventListener('change',()=>load());loadMore.addEventListener('click',()=>{page++;load(true);});
  grid.addEventListener('keydown',event=>{const buttons=[...grid.querySelectorAll('button')],index=buttons.indexOf(document.activeElement);if(index<0)return;const columns=Math.max(1,Math.round(grid.clientWidth/(buttons[0]?.getBoundingClientRect().width||64)));const step={ArrowRight:1,ArrowLeft:-1,ArrowDown:columns,ArrowUp:-columns}[event.key];if(step){event.preventDefault();buttons[Math.max(0,Math.min(buttons.length-1,index+step))]?.focus();}if(event.key==='Home'){event.preventDefault();buttons[0]?.focus();}if(event.key==='End'){event.preventDefault();buttons.at(-1)?.focus();}});
  return new Promise(resolve=>{
    function finish(commit){
      if(commit&&uploading){status.textContent='Дождитесь завершения загрузки иконки.';return;}
      if(commit){const invalid=dialog.querySelector(':invalid');if(invalid){invalid.reportValidity();return;}if(icon.source==='library'&&!icon.name){status.textContent='Выберите иконку из каталога.';return;}if(icon.source==='custom'&&!icon.customAssetId){status.textContent='Загрузите собственную иконку.';return;}}
      closed=true;controller?.abort();clearTimeout(timer);dialog.close();dialog.remove();options.onChange?.(commit?structuredClone(icon):original);resolve(commit?icon:original);
    }
    cancel.addEventListener('click',()=>finish(false));close.addEventListener('click',()=>finish(false));done.addEventListener('click',()=>finish(true));dialog.addEventListener('cancel',event=>{event.preventDefault();finish(false);});
    dialog.showModal();paint();auto();search.focus();
    fetch('/app/icons/config').then(r=>r.json()).then(data=>{if(closed)return;for(const c of data.collections)collections.append(node('option',{value:c.prefix},c.name));for(const c of data.categories)categories.append(node('option',{value:c.id},c.label));if(!data.available)status.textContent='Сервер каталога недоступен. Можно использовать сохранённые и собственные иконки.';load();}).catch(()=>{if(!closed)status.textContent='Не удалось загрузить библиотеку. Собственную иконку можно загрузить справа.';});
  });
}
