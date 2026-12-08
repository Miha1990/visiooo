/* Actions and geometry for uploaded image elements and gallery photos. */
(() => {
 const node=(tag,attrs={},text)=>{const el=document.createElement(tag);for(const [k,v]of Object.entries(attrs))el.setAttribute(k,v);if(text!==undefined)el.textContent=text;return el;};
 const labels={bio:'О себе',save:'Сохранение контакта',contacts:'Контакты',socials:'Соцсети',carousel:'Галерея',video:'Видео',document:'PDF',map:'Адрес',booking:'Запись',business:'График работы',daisy:'Контакты по кругу'};
 function addAppearance(row,item,{form,editor}){
  if(!window.ButtonAppearance)return;const card=editor.querySelector('.contact-card'),section=node('details',{class:'element-appearance-section'});section.append(node('summary',{},'Оформление'));
  const controls=window.ButtonAppearance.controls(style=>{const data=window.CardLayout.get(card);((data.elements??={})[item.id]??={}).style=style;window.CardLayout.set(card,data);const input=form.elements.namedItem('layout_data');input.value=JSON.stringify(data);input.dispatchEvent(new Event('input',{bubbles:true}));});controls.set(window.CardLayout.get(card).elements?.[item.id]?.style||{});section.append(controls.element);row.append(section);
 }
 function controls(row,item,ctx){
  const {blockId,index,form,editor,status,blocks,save,change,draw,open}=ctx,card=editor.querySelector('.contact-card');
  const group=node('fieldset',{class:'image-element-controls'});group.append(node('legend',{},'Фотография / брендированная кнопка'));
  const label=(title,input)=>{const el=node('label',{},title);el.append(input);group.append(el);return el;};
  const select=node('select',{'aria-label':'Действие фотокнопки'});
  for(const [value,title]of [['','Открыть фотографию'],['link','Перейти по ссылке'],['block','Раскрыть / свернуть блок'],['phone','Позвонить']])select.append(node('option',{value},title));
  const mediaField=form.elements.namedItem('media_links'),media=()=>{try{return JSON.parse(mediaField?.value||'{}');}catch{return {};}};
  const legacy=item.kind==='photo'?media()[item.photoId]||'':item.href||'';
  select.value=item.action?.kind||(legacy?'link':'');label('При нажатии',select);
  const input=node('input',{type:'url',maxlength:2048,'aria-label':'Ссылка или телефон фотокнопки',placeholder:'https://example.com'}),inputLabel=label('Ссылка / телефон',input);
  input.value=item.action&&item.action.kind!=='block'?item.action.target:legacy;
  const target=node('select',{'aria-label':'Какой блок раскрывать'});target.append(node('option',{value:''},'Выберите блок'));
  const candidates=new Map(Object.entries(labels));for(const block of blocks())if(block.id!==blockId)candidates.set(block.id,block.title||'Текстовый блок');
  for(const [key,title]of candidates){if(key===blockId||!card.querySelector(`[data-layout-block="${key}"]`))continue;target.append(node('option',{value:key},title));}
  target.value=item.action?.kind==='block'?item.action.target:'';const targetLabel=label('Содержимое кнопки',target);
  const create=node('button',{type:'button'},'Создать раскрывающийся блок'),edit=node('button',{type:'button'},'Настроить содержимое блока');group.append(create,edit);
  function clearLegacy(){if(item.kind==='photo'&&mediaField){const data=media();delete data[item.photoId];mediaField.value=JSON.stringify(data);mediaField.dispatchEvent(new Event('input',{bubbles:true}));}}
  function persist(){
   let action=null;
   if(select.value==='link'){const url=window.WebLinks?.normalize(input.value.trim());if(!url){input.setCustomValidity('Введите ссылку на сайт.');input.reportValidity();return false;}input.value=url;action={kind:'link',target:url};}
   if(select.value==='phone'){let phone=input.value.replace(/[^+0-9]/g,'');if(/^8\d{10}$/.test(phone))phone='+7'+phone.slice(1);if(/^\d{11,15}$/.test(phone))phone='+'+phone;if(!/^\+[1-9][0-9]{7,14}$/.test(phone)){input.setCustomValidity('Введите телефон, например +79991234567.');input.reportValidity();return false;}input.value=phone;action={kind:'phone',target:phone};}
   if(select.value==='block'){if(!target.value){status.textContent='Выберите блок или создайте новый.';return false;}action={kind:'block',target:target.value};}
   input.setCustomValidity('');clearLegacy();change(block=>{const current=block.items[index];delete current.href;if(action)current.action=action;else delete current.action;});status.textContent=action?'Действие фотокнопки задано. Сохраните и опубликуйте визитку.':'По нажатию откроется фотография.';return true;
  }
  function visibility(){const kind=select.value;inputLabel.hidden=!['link','phone'].includes(kind);targetLabel.hidden=create.hidden=edit.hidden=kind!=='block';input.type=kind==='phone'?'tel':'url';input.placeholder=kind==='phone'?'+79991234567':'https://example.com';edit.disabled=!target.value;}
  select.onchange=()=>{input.setCustomValidity('');if(select.value!==(item.action?.kind||(legacy?'link':'')))input.value='';visibility();if(!select.value||select.value==='block'&&target.value||input.value)persist();else status.textContent=select.value==='block'?'Выберите блок или создайте новый.':'Укажите ссылку или телефон, чтобы назначить действие.';};
  input.oninput=()=>input.setCustomValidity('');input.onchange=persist;target.onchange=()=>{visibility();persist();};
  create.onclick=()=>{const data=blocks();if(data.length>=20){status.textContent='В визитке доступно до 20 блоков.';return;}const id='text-'+crypto.randomUUID().replace(/-/g,'').slice(0,8),source=data.find(block=>block.id===blockId);if(!source)return;source.items[index].action={kind:'block',target:id};delete source.items[index].href;data.push({id,type:'elements',title:'Содержимое кнопки',text:'',items:[]});clearLegacy();save(data);form.dispatchEvent(new CustomEvent('card:insert-block',{detail:{key:id}}));draw();status.textContent='Блок создан. Нажмите «Настроить содержимое блока», чтобы добавить товары, фото или ссылки.';};
  edit.onclick=()=>{if(target.value.startsWith('text-')){const block=blocks().find(block=>block.id===target.value);if(block?.type==='elements')open(target.value);else window.CardTextBlocks?.open(target.value);}else{status.textContent='Закройте окно и измените выбранный блок на визитке.';}};
  visibility();
  const layout=()=>window.CardLayout.get(card),config=()=>layout().elements?.[item.id]||{};
  const appearance=node('select',{'aria-label':'Оформление фотографии'});
  for(const [value,title]of [['','Как в оформлении'],['plain','Без рамки и фона'],['circle-shadow','Круг с тенью']])appearance.append(node('option',{value},title));
  appearance.value=config().photoStyle||'';label('Оформление фотографии',appearance);
  appearance.onchange=()=>{const data=layout(),cfg=(data.elements??={})[item.id]??={};if(appearance.value)cfg.photoStyle=appearance.value;else delete cfg.photoStyle;window.CardLayout.set(card,data);const field=form.elements.namedItem('layout_data');field.value=JSON.stringify(data);field.dispatchEvent(new Event('input',{bubbles:true}));};
  function geometry(title,key,min,max,fallback){const control=node('input',{type:'number',min,max,step:1,'aria-label':title});control.value=config()[key]??fallback;label(title,control);control.oninput=()=>{if(!control.value||!control.checkValidity())return;const data=layout(),cfg=(data.elements??={})[item.id]??={};cfg[key]=Number(control.value);if(key==='widthPercent'){cfg.widthMode='percent';delete cfg.width;}window.CardLayout.set(card,data);const field=form.elements.namedItem('layout_data');field.value=JSON.stringify(data);field.dispatchEvent(new Event('input',{bubbles:true}));};}
  geometry('Ширина изображения, %','widthPercent',5,100,config().width||100);geometry('Высота изображения, px (0 — автоматически)','height',0,720,0);geometry('Скругление углов, px','radius',0,180,12);
  group.append(node('p',{class:'helptext'},'Размер также можно менять за края изображения на визитке. Название элемента используется как подпись для посетителей с экранным диктором.'));
  row.append(group);
  addAppearance(row,item,ctx);
 }
 window.CardImageEditor={controls,appearance:addAppearance};
})();
