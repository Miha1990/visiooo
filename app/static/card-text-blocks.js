/* Independent plain-text blocks share layout and typography with the rest of the card. */
(() => {
 const editor=document.querySelector('.editor'),form=document.getElementById('editor-form'),source=form?.elements.namedItem('text_blocks_data'),card=editor?.querySelector('.phone-preview .contact-card'),body=card?.querySelector('.contact-body');
 if(!source||!card||!body)return;
 const node=(tag,attrs={},text)=>{const el=document.createElement(tag);for(const [key,value]of Object.entries(attrs))el.setAttribute(key,value);if(text!==undefined)el.textContent=text;return el;};
 const read=()=>{try{const blocks=JSON.parse(source.value||'[]');return Array.isArray(blocks)?blocks.filter(block=>/^text-[a-f0-9]{8}$/.test(block.id)&&typeof block.text==='string'):[];}catch{return [];}};
 const object=name=>{try{return JSON.parse(form.elements.namedItem(name)?.value||'{}');}catch{return {};}};
 const emit=input=>input?.dispatchEvent(new Event('input',{bubbles:true}));
 const uuid=(prefix,used)=>{let id;do{id=prefix+crypto.randomUUID().replace(/-/g,'').slice(0,8);}while(used.has(id));used.add(id);return id;};
 function message(text){let el=editor.querySelector('[data-text-block-limit]');if(!el){el=node('p',{'data-text-block-limit':'',role:'status'});form.prepend(el);}el.textContent=text;}
 function copySettings(from,to,{content=false,items=[]}={}){
  const layout=structuredClone(window.CardLayout.get(card)),changed=[];
  const copy=(map,a,b)=>{if(map?.[a]!==undefined)map[b]=structuredClone(map[a]);};
  copy(layout.blocks,from,to);const cfg=layout.blocks?.[to];if(cfg){delete cfg.offsetX;delete cfg.offsetY;if(cfg.cells){delete cfg.cells.column;delete cfg.cells.row;}}
  for(const [oldId,newId]of items)copy(layout.elements,oldId,newId);
  for(const name of ['typography_data','button_settings','block_settings',...(content?['block_titles']:[])]){
   const input=form.elements.namedItem(name);if(!input)continue;const data=object(name),map=name==='typography_data'?data.fields:data;copy(map,from,to);
   if(!content&&name==='typography_data'&&map?.[to])delete map[to].runs;
   input.value=JSON.stringify(data);changed.push(input);
  }
  return {layout,changed};
 }
 function finishCreation(blocks,id,settings,after){
  persist(blocks);form.dispatchEvent(new CustomEvent('card:insert-block',{detail:{key:id}}));
  if(settings){const {layout,changed}=settings;layout.order=[...(window.CardLayout.get(card).order||blocks.map(block=>block.id))].filter(key=>key!==id);const index=layout.order.indexOf(after);layout.order.splice(index<0?layout.order.length:index+1,0,id);window.CardLayout.set(card,layout);const input=form.elements.namedItem('layout_data');input.value=JSON.stringify(layout);emit(input);changed.forEach(emit);}
  open(id);return id;
 }
 function duplicate(from){
  const blocks=read(),original=blocks.find(block=>block.id===from);if(!original)return null;
  if(blocks.length>=20){message('Можно добавить до 20 блоков.');return null;}
  const contacts=(original.items||[]).filter(item=>item.kind==='button');
  if(contacts.length+JSON.parse(form.elements.namedItem('button_items')?.value||'[]').length>30){message('Копия превысит ограничение в 30 контактных кнопок.');return null;}
  if(blocks.reduce((sum,block)=>sum+(block.items?.length||0),0)+(original.items?.length||0)>100){message('В визитке доступно до 100 элементов.');return null;}
  const id=uuid('text-',new Set(blocks.map(block=>block.id))),clone=structuredClone(original),used=new Set(blocks.flatMap(block=>(block.items||[]).map(item=>item.id))),pairs=[];
  clone.id=id;
  const buttonCopies=contacts.length?window.CardBuilder.duplicateButtons(contacts.map(item=>item.buttonIndex)):[];
  let index=0;
  for(const item of clone.items||[]){const old=item.id;item.id=uuid('item-',used);pairs.push([old,item.id]);if(item.kind==='button')item.buttonIndex=buttonCopies[index++];
   // Gallery slots are unique; the copy references the same owned image as an independent element.
   if(item.kind==='photo'){item.kind='image';item.assetId=item.photoId;const href=object('media_links')[item.photoId];if(href&&!item.action)item.href=href;delete item.photoId;}
  }
  const settings=copySettings(from,id,{content:true,items:pairs});
  for(let i=0;i<contacts.length;i++){const old=contacts[i].buttonIndex,next=buttonCopies[i];if(settings.layout.buttons?.[old]){const cfg=structuredClone(settings.layout.buttons[old]);if(cfg.cells){delete cfg.cells.column;delete cfg.cells.row;}(settings.layout.buttons??={})[next]=cfg;}const field=form.elements.namedItem('typography_data'),data=object('typography_data');if(data.fields?.['button.'+old]){data.fields['button.'+next]=structuredClone(data.fields['button.'+old]);field.value=JSON.stringify(data);}}
  blocks.splice(blocks.findIndex(block=>block.id===from)+1,0,clone);return finishCreation(blocks,id,settings,from);
 }
 function paint(){
  const blocks=read(),ids=new Set(blocks.map(block=>block.id));
  card.querySelectorAll('[data-text-block]').forEach(el=>{if(!ids.has(el.dataset.textBlock))el.remove();});
  for(const block of blocks){
   let el=card.querySelector(`[data-text-block="${block.id}"]`);
   if(block.type==='elements'){if(!el){el=node('section',{class:'card-text-block','data-layout-block':block.id,'data-text-block':block.id});body.append(el);}window.CardElements?.paint(el,block);continue;}
   if(!el){el=node('section',{class:'card-text-block','data-layout-block':block.id,'data-text-block':block.id,'aria-label':block.type==='disclosure'?'Раскрывающийся список':'Текстовый блок'});
    const text=node('p',{'data-text-block-content':'','data-text-key':block.id});
    if(block.type==='disclosure'){const details=node('details',{class:'card-disclosure','data-card-disclosure':''}),summary=node('summary',{'aria-label':'Показать или скрыть текст'});summary.append(node('span',{'data-disclosure-title':''}),node('span',{class:'card-disclosure-chevron','aria-hidden':'true'}));details.append(summary,text);el.append(details);}else el.append(text);body.append(el);}
   if(block.type==='disclosure'){const title=el.querySelector('[data-disclosure-title]');if(title.textContent!==block.title)title.textContent=block.title;}
   const text=el.querySelector('[data-text-block-content]');if(text.textContent!==block.text)text.textContent=block.text;text.dataset.textEmpty=String(!block.text.trim());
  }
 }
 function persist(blocks){source.value=JSON.stringify(blocks);paint();emit(source);}
 function update(id,text){const blocks=read(),block=blocks.find(block=>block.id===id);if(!block)return;block.text=Array.from(text).slice(0,1000).join('');persist(blocks);}
 function updateTitle(id,title){const blocks=read(),block=blocks.find(block=>block.id===id);if(!block)return;if(window.CardBlockTitles?.set){window.CardBlockTitles.set(id,title);return;}block.title=Array.from(title.replace(/[\x00-\x1f]/g,'')).slice(0,120).join('');persist(blocks);}
 function remove(id){
  const layout=structuredClone(window.CardLayout.get(card));if(layout.order)layout.order=layout.order.filter(key=>key!==id);if(layout.blocks)delete layout.blocks[id];
  for(const item of read().find(block=>block.id===id)?.items||[])if(layout.elements)delete layout.elements[item.id];
  for(const name of ['typography_data','button_settings','block_titles','block_settings']){const input=form.elements.namedItem(name);if(!input)continue;const data=object(name);if(name==='typography_data'){if(data.fields)delete data.fields[id];}else delete data[id];input.value=JSON.stringify(data);emit(input);}
  persist(read().filter(block=>block.id!==id).map(block=>({...block,items:block.items?.map(item=>{if(item.action?.kind!=='block'||item.action.target!==id)return item;const next={...item};delete next.action;return next;})})));emit(form.elements.namedItem('button_items'));window.CardLayout.set(card,layout);const input=form.elements.namedItem('layout_data');input.value=JSON.stringify(layout);emit(input);
 }
 let dialog,active='',textInput,titleInput,dialogHeading,settings=[];
 function open(id){
  if(read().find(block=>block.id===id)?.type==='elements'){window.CardElements?.open(id);return;}
  if(editor.dataset.adminEditor==='true'&&window.CardInspector){window.CardInspector.select(id);return;}
  const block=read().find(block=>block.id===id);if(!block)return;active=id;
  if(!dialog){
   dialog=node('dialog',{class:'builder-dialog text-block-dialog','aria-label':'Текстовый блок'});const head=node('div',{class:'builder-dialog-head'}),close=node('button',{type:'button',class:'builder-close'},'Готово');head.append(node('h2',{},'Текстовый блок'),close);dialog.append(head);form.append(dialog);close.addEventListener('click',()=>dialog.close());
   const label=node('label',{},'Текст'),input=node('textarea',{rows:6,maxlength:1000,'aria-label':'Текст блока'});label.append(input);dialog.append(label);textInput=input;input.addEventListener('input',()=>update(active,input.value));
   dialogHeading=head.querySelector('h2');const titleLabel=node('label',{},'Заголовок блока'),title=node('input',{type:'text',maxlength:120,'aria-label':'Заголовок блока',placeholder:'Без заголовка'});titleLabel.append(title);dialog.append(titleLabel,label);titleInput=title;title.addEventListener('input',()=>updateTitle(active,title.value));
   title.addEventListener('keydown',event=>{if(event.key==='Enter'){event.preventDefault();event.stopPropagation();}});
   const linkLabel=node('label',{},'Ссылка для выделенного текста'),link=node('input',{type:'url',placeholder:'https://example.com',maxlength:2048}),linkStatus=node('p',{role:'status'});linkLabel.append(link);const applyLink=node('button',{type:'button'},'Добавить / изменить ссылку'),removeLink=node('button',{type:'button'},'Убрать ссылку');dialog.append(linkLabel,applyLink,removeLink,linkStatus);
   const setLink=href=>{const start=Array.from(textInput.value.slice(0,textInput.selectionStart)).length,end=Array.from(textInput.value.slice(0,textInput.selectionEnd)).length;if(start===end){linkStatus.textContent='Выделите слово или фразу в поле «Текст».';return;}const data=object('typography_data'),style=(data.fields??={})[active]??={};style.runs=window.CardTypography.styleRange(style.runs,start,end,{href});const field=form.elements.namedItem('typography_data');field.value=JSON.stringify(data);emit(field);linkStatus.textContent=href?'Ссылка добавлена к выделенному тексту.':'Ссылка удалена.';};
   applyLink.onclick=()=>{const href=window.WebLinks?.normalize(link.value.trim());if(!href){linkStatus.textContent='Укажите ссылку на сайт.';return;}link.value=href;setLink(href);};removeLink.onclick=()=>setLink(null);
   const change=patch=>{const data=object('typography_data'),style=(data.fields??={})[active]??={};Object.assign(style,patch);if(style.runs){style.runs=style.runs.map(run=>Object.fromEntries(Object.entries(run).filter(([key])=>!(key in patch)))).filter(run=>Object.keys(run).length>2);if(!style.runs.length)delete style.runs;}const field=form.elements.namedItem('typography_data');field.value=JSON.stringify(data);emit(field);};
   const control=(key,title,type,choices,fallback)=>{const label=node('label',{},title),input=node(choices?'select':'input',choices?{}:{type});if(choices)for(const [value,title]of choices)input.append(node('option',{value},title));if(type==='number'){input.min=8;input.max=72;}label.append(input);dialog.append(label);input.addEventListener(choices?'change':'input',()=>{if(type==='number'&&(!input.checkValidity()||!input.value))return;change({[key]:type==='number'?Number(input.value):input.value});});settings.push({key,input,fallback});};
   control('font','Шрифт','select',Object.entries(window.CardTypography.fonts).map(([key,[label]])=>[key,label]),'default');control('fontSize','Размер текста, px','number',null,16);control('color','Цвет текста','color',null,'#263342');control('align','Выравнивание','select',[['left','Слева'],['center','По центру'],['right','Справа'],['justify','По ширине']],'left');control('fontWeight','Начертание','select',[['normal','Обычный'],['bold','Жирный']],'normal');control('fontStyle','Наклон','select',[['normal','Прямой'],['italic','Курсив']],'normal');
   const copying=node('button',{type:'button'},'Создать копированием');copying.addEventListener('click',()=>{dialog.close();duplicate(active);});dialog.append(copying);
   const deletion=node('button',{type:'button',class:'builder-remove'},'Удалить блок');dialog.append(deletion);deletion.addEventListener('click',()=>{dialog.close();remove(active);});
  }
  titleInput.parentElement.hidden=false;titleInput.value=window.CardBlockTitles?.get?window.CardBlockTitles.get(id,block.title||''):block.title||'';dialogHeading.textContent=block.type==='disclosure'?'Раскрывающийся список':'Текстовый блок';dialog.setAttribute('aria-label',dialogHeading.textContent);textInput.value=block.text;const style=object('typography_data').fields?.[id]||{};for(const {key,input,fallback}of settings)input.value=style[key]??fallback;window.CardBlockSettings?.enhance(dialog,active);dialog.showModal();
 }
 function add(type){
  const blocks=read();if(blocks.length>=20){message('Можно добавить до 20 текстовых блоков и раскрывающихся списков.');return null;}
  let id;do{id='text-'+crypto.randomUUID().replace(/-/g,'').slice(0,8);}while(blocks.some(block=>block.id===id));
  const settings=object('block_settings'),previous=type==='disclosure'?[...blocks].reverse().find(block=>block.type==='disclosure'||settings[block.id]?.collapsible):null,appearance=previous?copySettings(previous.id,id):null;
  blocks.push(type==='elements'?{id,type,title:'Документы',text:'',items:[]}:type==='disclosure'?{id,type,title:'Что можно заказать?',text:'Расскажите об услугах и вариантах заказа.'}:{id,text:'Новый текст'});return finishCreation(blocks,id,appearance);
 }
 form.addEventListener('input',event=>{if(event.target===source)paint();});paint();
 window.CardTextBlocks={add,duplicate,update,updateTitle,remove,open,get:read,set:persist};
})();
