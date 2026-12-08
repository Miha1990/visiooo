/* Blocks move with the card layout; their owned elements can move between blocks. */
(() => {
 const form=document.getElementById('editor-form'),editor=form?.closest('.editor'),api=window.CardTextBlocks;
 if(!form||!editor||!api)return;
 const node=(tag,attrs={},text)=>{const el=document.createElement(tag);for(const [k,v]of Object.entries(attrs))el.setAttribute(k,v);if(text!==undefined)el.textContent=text;return el;};
 const button=(label,fn)=>{const b=node('button',{type:'button'},label);b.onclick=fn;return b;};
 const uuid=prefix=>prefix+crypto.randomUUID().replace(/-/g,'').slice(0,8),assetUrl=id=>`/app/cards/${editor.dataset.cardId}/assets/${id}`;
 let gallery=[];try{gallery=JSON.parse(document.getElementById('element-gallery-data')?.textContent||'[]');}catch{}
 const photoUrl=id=>gallery.find(p=>p.id===id)?.url||assetUrl(id);
 const safe=value=>window.WebLinks?.normalize(value||'')||'';
 function paint(el,block){
  // Keep the title node stable: heading editing and typography own its contents.
  let title=el.querySelector('[data-block-title]');if(!title){title=node('span',{class:'card-block-title','data-block-title':block.id,'data-title-default':block.title||'',role:'heading','aria-level':'2'});el.prepend(title);}
  title.textContent=window.CardBlockTitles?.get?.(block.id,block.title)??block.title??'';title.hidden=!title.textContent;
  let list=el.querySelector('.card-elements');if(!list){list=node('div',{class:'card-elements'});el.append(list);}
  const signature=JSON.stringify([block.items||[],form.elements.namedItem('button_items')?.value,form.elements.namedItem('media_links')?.value]);if(list.dataset.signature===signature)return;list.dataset.signature=signature;list.replaceChildren();
  let buttonGrid=null;
  for(const item of block.items||[]){
   if(item.kind==='button'){
    const itemData=window.CardBuilder?.getButton(item.buttonIndex)||JSON.parse(form.elements.namedItem('button_items')?.value||'[]')[item.buttonIndex];
    if(!itemData)continue;
    if(!buttonGrid){buttonGrid=node('div',{class:'builder-contact-buttons element-button-grid'});list.append(buttonGrid);}
    const tile=window.CardButtons.create(editor.querySelector('.contact-card'),itemData,item.buttonIndex);
    if(tile){tile.dataset.elementId=item.id;buttonGrid.append(tile);}continue;
   }
   buttonGrid=null;
   const row=node('article',{class:'card-element','data-element-id':item.id,'data-layout-element':item.id}),url=item.kind==='photo'?photoUrl(item.photoId):item.assetId?assetUrl(item.assetId):safe(item.url);
   if(item.kind==='image'||item.kind==='photo'){
    row.dataset.layoutElement=item.id;
    const action=item.action,img=node('img',{src:window.PhotoViewer?.previewUrl(url)||url,alt:item.label||'Фото',loading:'lazy',decoding:'async'});
    if(!action)img.dataset.photoFull=url;
    const legacy=item.kind==='photo'?JSON.parse(form.elements.namedItem('media_links')?.value||'{}')[item.photoId]:item.href;
    const href=action?.kind==='phone'?'tel:'+action.target:action?.kind==='link'?safe(action.target):action?'':safe(legacy);
    if(action?.kind==='block'){const toggle=node('button',{type:'button',class:'image-action','data-photo-link':'','data-image-block-target':action.target,'aria-expanded':'false','aria-label':item.label||'Показать или скрыть блок'});toggle.append(img);row.append(toggle);}
    else if(href){const a=node('a',{class:'image-action',href,...(action?.kind==='phone'?{}:{target:'_blank',rel:'noopener noreferrer'}),'data-photo-link':''});a.append(img);row.append(a);}else row.append(img);
    if(item.label&&!action)row.append(node('p',{},item.label));
   }
   else row.append(node('a',{class:'card-pdf-button',href:url,...(item.kind==='link'?{target:'_blank',rel:'noopener noreferrer'}:{})},item.label||'Открыть файл'));
   list.append(row);
  }
  window.PhotoViewer?.refresh(el);window.CardBlockSettings?.refresh();window.CardImageActions?.refresh(editor.querySelector('.contact-card'));
 }
 const dialog=node('dialog',{class:'builder-dialog element-block-dialog','aria-label':'Блок и элементы'}),head=node('div',{class:'builder-dialog-head'}),title=node('input',{type:'text',maxlength:120,'aria-label':'Название блока'}),list=node('div',{class:'element-editor-list'}),status=node('p',{role:'status','aria-live':'polite'});
 let active='';const blocks=()=>api.get(),current=()=>blocks().find(b=>b.id===active);
 const save=data=>{api.set(data);const card=editor.querySelector('.contact-card'),layout=window.CardLayout?.get(card);if(layout?.elements){const ids=new Set(data.flatMap(block=>(block.items||[]).map(item=>item.id)));for(const key of Object.keys(layout.elements))if(!ids.has(key))delete layout.elements[key];const field=form.elements.namedItem('layout_data');field.value=JSON.stringify(layout);window.CardLayout.set(card,layout);field.dispatchEvent(new Event('input',{bubbles:true}));}form.elements.namedItem('button_items')?.dispatchEvent(new Event('input',{bubbles:true}));},change=fn=>{const data=blocks(),block=data.find(b=>b.id===active);if(!block)return;fn(block,data);save(data);};
 head.append(node('h2',{},'Блок и элементы'),button('Готово',()=>dialog.close()));dialog.append(head,node('label',{},'Название блока'),title,node('p',{class:'helptext'},'Добавляйте PDF, фотографии и ссылки. Меняйте порядок за ручку или стрелками. Любой элемент можно перенести в другой или отдельный блок.'),list);
 title.oninput=()=>{change(b=>b.title=title.value.trim()||'Документы');window.CardBlockTitles?.set?.(active,title.value);};
 const file=node('input',{type:'file',accept:'application/pdf,.pdf,image/*,.heic,.heif,.avif,.tif,.tiff,.bmp',multiple:'','aria-label':'Добавить PDF или фото'});
 const upload=button('Добавить PDF или фото',()=>file.click());
 file.onchange=async()=>{
  if(!file.files.length)return;const id=active,files=[...file.files];dialog.inert=true;status.textContent='Сохраняем и загружаем файлы…';
  try{
   if(!await form.saveForPublication())throw Error('Сначала исправьте поля визитки и сохраните черновик.');
   for(const upload of files){const body=new FormData();body.set('csrfmiddlewaretoken',form.elements.namedItem('csrfmiddlewaretoken').value);body.set('draft_version',form.elements.namedItem('draft_version').value);body.set('operation','element');body.set('block_id',id);body.set('file',upload);
    const r=await fetch(`/app/cards/${editor.dataset.cardId}/content-media`,{method:'POST',body,headers:{Accept:'application/json'}}),data=await r.json();if(!r.ok)throw Error(data.error||'Не удалось загрузить файл.');
    save(data.blocks);editor.querySelectorAll('input[name=draft_version]').forEach(i=>i.value=data.version);
   }
   status.textContent='Файлы добавлены. Опубликуйте визитку, чтобы показать их посетителям.';
  }catch(e){status.textContent=e.message;}finally{file.value='';file.accept='application/pdf,.pdf,image/*,.heic,.heif,.avif,.tif,.tiff,.bmp';dialog.inert=false;draw();}
 };
 // The builder later hides the form's original children in .builder-source.
 // A modal inside that hidden subtree blocks the page while remaining invisible.
 dialog.append(upload,file,button('Добавить элемент — ссылку',()=>{if((current()?.items||[]).length>=20){status.textContent='В блоке доступно до 20 элементов.';return;}change(b=>(b.items??=[]).push({id:uuid('item-'),kind:'link',label:'Ссылка',url:'https://example.com'}));draw();}),button('Создать копированием',()=>{dialog.close();api.duplicate(active);}),button('Удалить блок',()=>{dialog.close();api.remove(active);}),status);editor.append(dialog);file.hidden=true;
 function move(index,target){const item=current()?.items[index];if(item&&!transfer(item.id,target))status.textContent='Не удалось перенести элемент. В блоке доступно 20 элементов, в визитке — 20 блоков.';draw();}
 function reorder(from,to){change(b=>{if(to<0||to>=b.items.length)return;b.items.splice(to,0,b.items.splice(from,1)[0]);});draw();}
 function draw(){list.replaceChildren();const block=current();if(!block)return;
  for(const [index,item]of (block.items||[]).entries()){
   const row=node('section',{class:'element-editor-row','data-element-index':index}),grip=button('⠿',()=>{});grip.className='element-grip';grip.setAttribute('aria-label','Перетащить элемент');
   grip.onpointerdown=e=>{if(e.button!==0)return;e.preventDefault();grip.setPointerCapture(e.pointerId);row.classList.add('is-moving');};
   grip.onpointerup=e=>{if(!row.classList.contains('is-moving'))return;row.classList.remove('is-moving');const target=document.elementFromPoint(e.clientX,e.clientY)?.closest('[data-element-index]');if(target&&list.contains(target))reorder(index,Number(target.dataset.elementIndex));};grip.onpointercancel=()=>row.classList.remove('is-moving');
   row.append(grip,node('strong',{},`${index+1}. ${item.kind==='pdf'?'PDF':['image','photo'].includes(item.kind)?'Фото':item.kind==='button'?'Контакт / значок':'Ссылка'}`));
   if(item.kind==='button'){row.append(button('Изменить контакт и оформление',()=>{dialog.close();window.CardBuilder.choose('all',item.buttonIndex);}));}
   const label=node('input',{type:'text',maxlength:100,'aria-label':'Название элемента'});label.value=item.label;label.oninput=()=>change(b=>b.items[index].label=label.value);if(item.kind!=='button')row.append(label);
   if(['image','photo'].includes(item.kind))window.CardImageEditor?.controls(row,item,{blockId:active,index,form,editor,status,blocks,save,change,draw,open});
   else if(item.kind!=='button')window.CardImageEditor?.appearance(row,item,{form,editor});
   if(item.kind==='link'){const input=node('input',{type:'url',maxlength:2048,placeholder:'https://example.com','aria-label':item.kind!=='link'?'Ссылка при нажатии на фото':'Адрес ссылки'});input.value=item.kind==='photo'?JSON.parse(form.elements.namedItem('media_links')?.value||'{}')[item.photoId]||'':item.kind==='image'?item.href||'':item.url||'';input.onchange=()=>{const value=input.value.trim(),url=safe(value);if(value&&!url){input.setCustomValidity('Введите ссылку на сайт.');input.reportValidity();return;}input.setCustomValidity('');if(item.kind==='photo'){const field=form.elements.namedItem('media_links'),data=JSON.parse(field.value||'{}');if(url)data[item.photoId]=url;else delete data[item.photoId];field.value=JSON.stringify(data);field.dispatchEvent(new Event('input',{bubbles:true}));refresh();return;}change(b=>{const key=item.kind==='image'?'href':'url';if(url)b.items[index][key]=url;else delete b.items[index][key];});};row.append(input);}
   const tools=node('div',{class:'element-actions'}),up=button('↑',()=>reorder(index,index-1)),down=button('↓',()=>reorder(index,index+1));up.disabled=index===0;down.disabled=index===block.items.length-1;
   const target=node('select',{'aria-label':'Куда перенести элемент'});target.append(node('option',{value:'new'},'В отдельный блок'));if(item.kind==='photo')target.append(node('option',{value:'carousel'},'В фотогалерею'));if(item.kind==='button')target.append(node('option',{value:'contacts'},'В Контакты'));for(const b of blocks().filter(b=>b.type==='elements'&&b.id!==active))target.append(node('option',{value:b.id},b.title));
   tools.append(up,down,target,button('Перенести',()=>move(index,target.value)),button(item.kind==='photo'?'Вернуть в галерею':'Удалить',()=>{if(item.kind==='button')window.CardBuilder.removeBlock(undefined,item.buttonIndex);else if(item.kind==='photo')transfer(item.id,'carousel');else change(b=>b.items.splice(index,1));draw();}));row.append(tools);list.append(row);
  }
 }
 function open(id){active=id;title.value=window.CardBlockTitles?.get?.(id,current()?.title)||current()?.title||'';status.textContent='';draw();window.CardBlockSettings?.enhance(dialog,active);if(!dialog.open)dialog.showModal();}
 function groupedButtons(){return new Set(blocks().flatMap(b=>(b.items||[]).filter(i=>i.kind==='button').map(i=>i.buttonIndex)));}
 function transfer(itemId,target,{buttonIndex,photoId,targetItem,after=true,openEditor=false}={}){
  const data=blocks(),source=data.find(b=>(b.items||[]).some(i=>i.id===itemId||buttonIndex!==undefined&&i.kind==='button'&&i.buttonIndex===buttonIndex||photoId!==undefined&&i.kind==='photo'&&i.photoId===photoId));
  const index=source?.items.findIndex(i=>i.id===itemId||buttonIndex!==undefined&&i.kind==='button'&&i.buttonIndex===buttonIndex||photoId!==undefined&&i.kind==='photo'&&i.photoId===photoId),item=source?source.items[index]:buttonIndex!==undefined?{id:uuid('item-'),kind:'button',label:'',buttonIndex}:photoId?{id:uuid('item-'),kind:'photo',label:'',photoId}:null;
  if(!item||item.id===targetItem)return null;
  if(target==='contacts'&&item.kind!=='button'||target==='carousel'&&item.kind!=='photo')return null;
  let dest=data.find(b=>b.id===target&&b.type==='elements'),created=false;
  if(!['contacts','carousel'].includes(target)&&!dest){if(data.length>=20)return null;dest={id:uuid('text-'),type:'elements',title:item.kind==='button'?(window.CardBuilder?.getButton(item.buttonIndex)?.label||'Контакты'):['photo','image'].includes(item.kind)?'Фотографии':item.kind==='link'?'Ссылки':'Документы',text:'',items:[]};data.push(dest);created=true;}
  if(dest&&dest!==source&&(dest.items||[]).length>=20)return null;
  if(source)source.items.splice(index,1);
  if(dest){dest.items??=[];let at=dest.items.findIndex(i=>i.id===targetItem);if(at<0)at=dest.items.length;else if(after)at++;dest.items.splice(at,0,item);}
  // Reset coordinates before save paints the destination, including PDF buttons.
  let changedLayout=null;
  if(item.kind==='button'&&source!==dest){const card=editor.querySelector('.contact-card'),layout=window.CardLayout?.get(card),cfg=layout?.buttons?.[item.buttonIndex];if(cfg?.cells){delete cfg.cells.column;delete cfg.cells.row;changedLayout=layout;const field=form.elements.namedItem('layout_data');field.value=JSON.stringify(layout);}}
  if(item.kind==='button'&&source===dest&&targetItem){const layout=window.CardLayout?.get(editor.querySelector('.contact-card'));for(const entry of dest.items){const cells=entry.kind==='button'&&layout?.buttons?.[entry.buttonIndex]?.cells;if(cells){delete cells.column;delete cells.row;changedLayout=layout;}}if(changedLayout)form.elements.namedItem('layout_data').value=JSON.stringify(changedLayout);}
  save(data);
  if(changedLayout)form.elements.namedItem('layout_data').dispatchEvent(new Event('input',{bubbles:true}));
  if(created)form.dispatchEvent(new CustomEvent('card:insert-block',{detail:{key:dest.id}}));
  if(openEditor&&dest)open(dest.id);
  return dest?.id||target;
 }
 function fromButton(item,{openEditor=true,index,target='new'}={}){if(!Number.isInteger(index))return null;return transfer(null,target,{buttonIndex:index,openEditor});}
 function removeButton(index){const data=blocks();for(const b of data)b.items=(b.items||[]).filter(i=>i.kind!=='button'||i.buttonIndex!==index).map(i=>i.kind==='button'&&i.buttonIndex>index?{...i,buttonIndex:i.buttonIndex-1}:i);save(data);}
 let previousPhotos=new Set(blocks().flatMap(b=>(b.items||[]).filter(i=>i.kind==='photo').map(i=>i.photoId)));
 function refreshGallery(){const card=editor.querySelector('.contact-card'),track=card?.querySelector('.carousel-track');if(!track)return;const grouped=new Set(blocks().flatMap(b=>(b.items||[]).filter(i=>i.kind==='photo').map(i=>i.photoId)));for(const p of gallery){if(p.url.startsWith('/app/cards/')&&editor.querySelector('[data-gallery-editor]')&&!editor.querySelector(`[data-gallery-editor] [data-gallery-id="${p.id}"]`))continue;let slide=track.querySelector(`[data-slide-id="${p.id}"]`);if(!slide&&previousPhotos.has(p.id)&&!grouped.has(p.id)){slide=node('figure',{class:'carousel-slide','data-slide-id':p.id});slide.append(node('img',{src:window.PhotoViewer?.previewUrl(p.url)||p.url,'data-photo-full':p.url,alt:'Фотография',loading:'lazy'}));track.append(slide);}if(slide){slide.hidden=grouped.has(p.id);const href=safe(JSON.parse(form.elements.namedItem('media_links')?.value||'{}')[p.id]),img=slide.querySelector('img');if(href&&img&&!img.closest('[data-photo-link]')){const a=node('a',{href,target:'_blank',rel:'noopener noreferrer','data-photo-link':''});img.before(a);a.append(img);}}}previousPhotos=grouped;window.PhotoViewer?.refresh(card);}
 function refresh(){for(const b of blocks()){const el=editor.querySelector(`[data-text-block="${b.id}"]`);if(el&&b.type==='elements')paint(el,b);}refreshGallery();}
 function addImageButton(){const id=api.add('elements');if(!id)return;change(b=>b.title='Кнопка из фото');window.CardBlockTitles?.set?.(id,'');open(id);file.accept='image/*,.heic,.heif,.avif,.tif,.tiff,.bmp';file.click();}
 window.CardElements={paint,open,addImageButton,fromButton,transfer,groupedButtons,removeButton,refresh};api.set(api.get());
})();
