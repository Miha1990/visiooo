/* Text stays plain; only bounded fonts, alignments and Unicode style ranges are stored. */
(function(root,factory){const api=factory();if(typeof module==='object')module.exports=api;else root.CardTypography=api;})(typeof window==='object'?window:globalThis,function(){
  const fonts={default:['Как в оформлении','inherit'],golos:['Golos Text','"Golos Text",sans-serif'],montserrat:['Montserrat','Montserrat,sans-serif'],lora:['Lora','Lora,serif'],oswald:['Oswald','Oswald,sans-serif']};
  const chars=text=>Array.from(String(text||''));
  function colorRange(runs,start,end,color){
    if(!/^#[0-9a-f]{6}$/i.test(color)||start>=end)return runs;
    return styleRange(runs,start,end,{color});
  }
  function styleRange(runs,start,end,patch){
    if(start>=end)return runs;
    const points=[...new Set([start,end,...(runs||[]).flatMap(run=>[run.start,run.end])])].sort((a,b)=>a-b),result=[];
    for(let i=0;i<points.length-1;i++){
      const a=points[i],b=points[i+1],old=(runs||[]).find(run=>run.start<=a&&run.end>=b);
      const style=old?Object.fromEntries(Object.entries(old).filter(([key])=>!['start','end'].includes(key))):{};
      if(a>=start&&b<=end)Object.assign(style,patch);
      for(const key of Object.keys(style))if(style[key]===null||style[key]==='')delete style[key];
      if(!Object.keys(style).length)continue;
      const last=result.at(-1),signature=value=>JSON.stringify(Object.entries(value).filter(([key])=>!['start','end'].includes(key)).sort());
      if(last&&last.end===a&&signature(last)===signature(style))last.end=b;else result.push({start:a,end:b,...style});
    }
    return result;
  }
  function remap(runs,before,after){
    const a=chars(before),b=chars(after);let start=0,suffix=0;
    while(start<Math.min(a.length,b.length)&&a[start]===b[start])start++;
    while(suffix<Math.min(a.length,b.length)-start&&a[a.length-1-suffix]===b[b.length-1-suffix])suffix++;
    const oldEnd=a.length-suffix,newEnd=b.length-suffix,delta=b.length-a.length,result=[];
    for(const run of runs||[]){
      if(run.end<=start)result.push({...run});
      else if(run.start>=oldEnd)result.push({...run,start:run.start+delta,end:run.end+delta});
      else{if(run.start<start)result.push({...run,end:start});if(run.end>oldEnd)result.push({...run,start:newEnd,end:run.end+delta});}
    }
    return result.filter(run=>run.start<run.end&&run.start>=0&&run.end<=b.length);
  }
  function removeIndex(fields,prefix,index){
    const result={};for(const [key,value]of Object.entries(fields||{})){if(!key.startsWith(prefix+'.'))result[key]=value;else{const n=Number(key.slice(prefix.length+1));if(n!==index)result[prefix+'.'+(n>index?n-1:n)]=value;}}return result;
  }
  const states=new WeakMap();
  const read=input=>{try{return JSON.parse(input?.value||input?.textContent||'{}');}catch{return {};}};
  function settings(card){const form=card.closest?.('.editor')?.querySelector('#editor-form');return read(form?.elements.namedItem('typography_data')||card.querySelector('[data-card-typography] script'));}
  function nodes(card){
    const result=[];const add=(key,el)=>{if(el&&!result.some(entry=>entry.el===el))result.push({key,el});};
    for(const key of ['name','title','company','bio'])add(key,card.querySelector(`[data-preview="${key}"]`));
    for(const [key,selector]of Object.entries({caption:'.cover-caption',saveLabel:'.contact-save [data-save-label]',phoneLabel:'[data-design-label="phoneLabel"]',emailLabel:'[data-design-label="emailLabel"]',socialLabel:'[data-design-label="socialLabel"]',mapTitle:'[data-map-title]',mapAddress:'[data-map-address]',documentLabel:'[data-document-link]',businessStatus:'[data-work-status]',actionLabel:'[data-primary-label]',carouselTitle:'[data-card-carousel] h2',daisyLabel:'.daisy-center-label'}))add(key,card.querySelector(selector));
    for(const [key,block]of [['carouselTitle','carousel'],['socialLabel','socials']])add(key,card.querySelector(`[data-block-title="${block}"]`));
    card.querySelectorAll('[data-text-block-content]').forEach(el=>add(el.dataset.textKey,el));
    card.querySelectorAll('[data-layout-button]').forEach(el=>add('button.'+el.dataset.layoutButton,el.querySelector(':scope>span')));
    card.querySelectorAll('.daisy-petal').forEach((el,index)=>add('daisy.'+(el.dataset.daisyIndex??index),el.querySelector(':scope>span')));
    card.querySelectorAll('[data-video-title]').forEach((el,index)=>add('video.'+index,el));
    card.querySelectorAll('[data-text-key]').forEach(el=>{if(!result.some(entry=>entry.el.contains(el)||el.contains(entry.el)))add(el.dataset.textKey,el);});
    return result;
  }
  function paint(el,key,text,config){
    const style=config.fields?.[key]||{},signature=JSON.stringify([text,style]);
    if(el.dataset.textSignature===signature&&el.textContent===text)return;
    el.dataset.textKey=key;el.dataset.textSignature=signature;el.dataset.textAlign=style.align||'';
    for(const [name,value]of Object.entries({'--text-font':fonts[style.font]?.[1],'--text-color':style.color,'--text-size':style.fontSize?style.fontSize+'px':null,'--text-align':style.align,'--text-weight':style.fontWeight,'--text-style':style.fontStyle})){
      if(value&&value!=='inherit')el.style.setProperty(name,value);else el.style.removeProperty(name);
    }
    const textChars=chars(text),parts=[];let position=0;
    for(const run of style.runs||[]){const start=Math.max(position,run.start),end=Math.min(run.end,textChars.length);if(start>=end)continue;
      parts.push(document.createTextNode(textChars.slice(position,start).join('')));
      const href=run.href&&window.WebLinks?.normalize(run.href),span=document.createElement(href?'a':'span');span.className='text-color-run';
      if(href){span.href=href;span.target='_blank';span.rel='noopener noreferrer';span.classList.add('text-inline-link');}
      if(run.color)span.style.color=run.color;
      if(run.font)span.style.setProperty('--text-font',fonts[run.font]?.[1]||'inherit');
      if(run.fontSize)span.style.setProperty('--run-size',run.fontSize+'px');
      if(run.fontWeight)span.style.setProperty('--run-weight',run.fontWeight);
      if(run.fontStyle)span.style.setProperty('--run-style',run.fontStyle);
      span.textContent=textChars.slice(start,end).join('');parts.push(span);position=end;
    }
    parts.push(document.createTextNode(textChars.slice(position).join('')));const wrapper=document.createElement('span');wrapper.className='typography-text-content';wrapper.append(...parts);el.replaceChildren(wrapper);
  }
  function refresh(card){if(!card)return;const config=settings(card);card.dataset.cardFont=config.font||'default';for(const {key,el}of nodes(card))paint(el,key,el.textContent,config);}
  function mount(editor,form,palette){
    const input=form.elements.namedItem('typography_data'),card=editor.querySelector('.contact-card');if(!input||!card)return;
    let config=read(input);config.fields??={};const previous=new Map();
    const node=(tag,attrs={},text)=>{const el=document.createElement(tag);for(const [key,value]of Object.entries(attrs))el.setAttribute(key,value);if(text!==undefined)el.textContent=text;return el;};
    const select=(label,choices)=>{const wrap=node('label',{},label),el=node('select');for(const [value,title]of choices)el.append(node('option',{value},title));wrap.append(el);return {wrap,el};};
    const global=select('Шрифт всей визитки',Object.entries(fonts).map(([key,[title]])=>[key,title]));global.el.value=config.font||'default';palette.append(global.wrap);
    const open=node('button',{type:'button',class:'button secondary'},'Текст: шрифт, цвет и выравнивание');palette.append(open);
    const dialog=node('dialog',{class:'builder-dialog typography-dialog','aria-label':'Текст и шрифты'}),head=node('div',{class:'builder-dialog-head'}),close=node('button',{type:'button',class:'builder-close'},'Закрыть');head.append(node('h2',{},'Текст и шрифты'),close);dialog.append(head);editor.append(dialog);
    const targets=select('Выберите текст',[]),face=select('Шрифт этого текста',Object.entries(fonts).map(([key,[title]])=>[key,title])),align=select('Выравнивание',[['','Как в оформлении'],['left','По левому краю'],['center','По центру'],['right','По правому краю'],['justify','По ширине']]);
    const preview=node('textarea',{rows:'5',readonly:'',class:'typography-selection','aria-label':'Выделите буквы для изменения цвета'}),sample=node('div',{class:'typography-sample','aria-label':'Результат оформления'}),colorLabel=node('label',{},'Цвет текста или выделенных букв'),color=node('input',{type:'color',value:'#263342'});colorLabel.append(color);
    const apply=node('button',{type:'button',class:'button'},'Применить цвет'),reset=node('button',{type:'button',class:'text-button'},'Сбросить оформление этого текста'),hint=node('p',{class:'helptext'},'Выделите слово или отдельные буквы в поле ниже и выберите цвет. Без выделения меняется цвет всего текста. Сам текст изменяется в его обычных настройках.'),status=node('p',{role:'status','aria-live':'polite'});
    dialog.append(targets.wrap,hint,preview,face.wrap,align.wrap,colorLabel,apply,sample,reset,status);
    const linkLabel=node('label',{},'Ссылка для выделенного текста'),link=node('input',{type:'url',placeholder:'https://example.com',maxlength:2048}),applyLink=node('button',{type:'button'},'Добавить ссылку'),removeLink=node('button',{type:'button'},'Убрать ссылку');linkLabel.append(link);dialog.append(linkLabel,applyLink,removeLink);
    const labels={name:'Имя',title:'Должность',company:'Компания',bio:'О себе',caption:'Надпись на обложке',saveLabel:'Сохранить контакт',phoneLabel:'Подпись телефона',emailLabel:'Подпись почты',socialLabel:'Заголовок соцсетей',mapTitle:'Название адреса',mapAddress:'Адрес',documentLabel:'Название файла',businessStatus:'Статус работы',actionLabel:'Главная кнопка',carouselTitle:'Заголовок галереи',daisyLabel:'Центр ромашки'};
    const persist=()=>{input.value=JSON.stringify(config);input.dispatchEvent(new Event('input',{bubbles:true}));};
    const current=()=>nodes(card).find(entry=>entry.key===targets.el.value);
    const samplePaint=()=>{paint(sample,targets.el.value,preview.value,config);sample.dataset.cardFont=config.font||'default';sample.style.fontFamily=fonts[config.font]?.[1]||'inherit';};
    function show(){const key=targets.el.value;preview.value=current()?.el.textContent||'';const style=config.fields[key]||{};face.el.value=style.font||'default';align.el.value=style.align||'';color.value=style.color||'#263342';samplePaint();status.textContent='';}
    open.addEventListener('click',()=>{targets.el.replaceChildren();for(const {key,el}of nodes(card)){if(!el.textContent.trim()||el.closest('[hidden]'))continue;const title=labels[key]||(key.startsWith('text-')?'Текстовый блок':key.startsWith('button.')?'Кнопка '+(Number(key.split('.')[1])+1):key.startsWith('daisy.')?'Лепесток '+(Number(key.split('.')[1])+1):'Название видео '+(Number(key.split('.')[1])+1));targets.el.append(node('option',{value:key},title+' — '+el.textContent.slice(0,45)));}show();dialog.showModal();});
    close.addEventListener('click',()=>dialog.close());targets.el.addEventListener('change',show);
    global.el.addEventListener('change',()=>{config.font=global.el.value;persist();samplePaint();});
    face.el.addEventListener('change',()=>{(config.fields[targets.el.value]??={}).font=face.el.value;persist();samplePaint();});
    align.el.addEventListener('change',()=>{const style=config.fields[targets.el.value]??={};if(align.el.value)style.align=align.el.value;else delete style.align;persist();samplePaint();});
    apply.addEventListener('click',()=>{const key=targets.el.value;if(!key)return;const style=config.fields[key]??={},start=chars(preview.value.slice(0,preview.selectionStart)).length,end=chars(preview.value.slice(0,preview.selectionEnd)).length;
      if(start!==end)style.runs=colorRange(style.runs,start,end,color.value);else{style.color=color.value;if(style.runs){style.runs=style.runs.map(({color,...run})=>run).filter(run=>Object.keys(run).length>2);if(!style.runs.length)delete style.runs;}}
      persist();samplePaint();status.textContent=start!==end?'Цвет выделенных букв изменён.':'Цвет всего текста изменён.';
    });
    reset.addEventListener('click',()=>{delete config.fields[targets.el.value];persist();show();});
    const setLink=href=>{const key=targets.el.value;if(key.startsWith('button.')||key.startsWith('daisy.')||['saveLabel','phoneLabel','emailLabel','documentLabel','actionLabel'].includes(key)){status.textContent='Ссылка уже задана в настройках этой кнопки.';return;}const start=chars(preview.value.slice(0,preview.selectionStart)).length,end=chars(preview.value.slice(0,preview.selectionEnd)).length;if(start===end){status.textContent='Выделите слово или фразу в тексте.';return;}const style=config.fields[key]??={};style.runs=styleRange(style.runs,start,end,{href});persist();samplePaint();status.textContent=href?'Ссылка добавлена.':'Ссылка удалена.';};
    applyLink.onclick=()=>{const href=window.WebLinks?.normalize(link.value.trim());if(!href){status.textContent='Укажите ссылку на сайт.';return;}link.value=href;setLink(href);};removeLink.onclick=()=>setLink(null);
    let queued=false;
    form.addEventListener('input',event=>{if(event.target===input)config=read(input);if(queued)return;queued=true;queueMicrotask(()=>{queued=false;config.fields??={};
      for(const {key,el}of nodes(card)){const text=el.textContent,old=previous.get(key);if(old!==undefined&&old!==text&&config.fields[key]?.runs)config.fields[key].runs=remap(config.fields[key].runs,old,text);previous.set(key,text);}
      input.value=JSON.stringify(config);refresh(card);
    });});
    states.set(form,{remove(prefix,index){config.fields=removeIndex(config.fields,prefix,index);persist();previous.clear();}});
    card.addEventListener('card:layout-applied',()=>refresh(card));
    for(const {key,el}of nodes(card))previous.set(key,el.textContent);refresh(card);
  }
  function removeButton(form,index,prefix='button'){states.get(form)?.remove(prefix,index);}
  return {nodes,fonts,colorRange,styleRange,remap,removeIndex,refresh,mount,removeButton};
});
