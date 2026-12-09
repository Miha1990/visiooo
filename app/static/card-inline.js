/* Edit existing card blocks, with pointer/keyboard ordering and deletion. */
(() => {
  const editor=document.querySelector('.card-builder-active'),form=document.getElementById('editor-form'),api=window.CardBuilder,layout=window.CardLayout;
  if(!editor||!form||!api||!layout)return;
  const preview=editor.querySelector('.phone-preview'),card=preview?.querySelector('.contact-card');if(!card)return;
  const labels={cover:'Обложка',avatar:'Фото',identity:'Информация о себе',bio:'О себе',save:'Сохранение контакта',booking:'Запись',business:'График и статус',contacts:'Контакты',socials:'Соцсети',carousel:'Карусель',video:'Видео',document:'Файл',map:'Адрес',daisy:'Ромашка'};
  const node=(tag,attrs={},text)=>{const el=document.createElement(tag);for(const [k,v]of Object.entries(attrs))el.setAttribute(k,v);if(text!==undefined)el.textContent=text;return el;};
  const host=node('section',{class:'inline-card-host','aria-label':'Редактирование блоков визитки'}),actions=node('div',{class:'inline-media-actions'}),status=node('p',{class:'inline-order-status',role:'status','aria-live':'polite'});
  const upload=slot=>editor.querySelector(`[data-image-slot="${slot}"] input[type=file],.builder-image-${slot} input[type=file]`);
  if(upload('logo')){const logo=node('button',{type:'button','data-inline-media':'logo','aria-label':'Добавить или изменить логотип'},'+ Лого');logo.addEventListener('click',()=>upload('logo')?.click());actions.append(logo);}
  const mediaMenu=node('details',{class:'inline-media-menu'}),mediaToggle=node('summary',{'aria-label':'Фон и обложка'},'+');mediaMenu.append(mediaToggle);
  const mediaOptions=node('div',{class:'inline-media-options'});mediaMenu.append(mediaOptions);
  if(upload('background')){const background=node('button',{type:'button','data-inline-media':'background'},'Фон');background.addEventListener('click',()=>{mediaMenu.open=false;api.openBackground?.();});mediaOptions.append(background);}
  if(upload('header')){const header=node('button',{type:'button','data-inline-media':'header'},'Обложка');header.addEventListener('click',()=>{mediaMenu.open=false;upload('header')?.click();});mediaOptions.append(header);}
  if(mediaOptions.children.length)actions.append(mediaMenu);
  window.addEventListener('click',event=>{if(!mediaMenu.contains(event.target))mediaMenu.open=false;});
  mediaMenu.addEventListener('keydown',event=>{if(event.key==='Escape'){mediaMenu.open=false;mediaToggle.focus();}});
  const cover=card.querySelector('.contact-cover'),coverBlock=cover?.closest('[data-layout-block="cover"]')||cover,photo=card.querySelector('.contact-avatar:not(.avatar-photo)'),avatarBlock=photo?.closest('[data-layout-block="avatar"]')||photo;
  const coverWasHidden=Boolean(coverBlock?.hidden),avatarWasHidden=Boolean(avatarBlock?.hidden);
  const photoEdit=node('button',{type:'button',class:'inline-avatar-edit','data-inline-media':'avatar','aria-label':'Изменить фото',title:'Изменить фото'});
  photoEdit.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m16 3 5 5M4 15 16 3a2 2 0 0 1 3 0l2 2a2 2 0 0 1 0 3L9 20l-6 1z"/></svg>';
  photoEdit.addEventListener('click',event=>{event.stopPropagation();upload('avatar')?.click();});
  if(photo&&upload('avatar'))card.append(photoEdit);
  function mediaControls(editing){
    actions.hidden=!editing||!actions.children.length;photoEdit.hidden=!editing;
    if(coverBlock&&coverWasHidden&&coverBlock.dataset.templateHidden!=='true')coverBlock.hidden=true;
    if(avatarBlock&&avatarWasHidden&&avatarBlock.dataset.templateHidden!=='true')avatarBlock.hidden=true;
    if(!photo||!photoEdit.isConnected)return;
    photoEdit.hidden=!editing||Boolean(photo.closest('[hidden]'));
    const bounds=card.getBoundingClientRect(),rect=photo.getBoundingClientRect(),scale=bounds.width/Math.max(1,card.offsetWidth);
    photoEdit.style.left=((rect.right-bounds.left)/scale)+'px';photoEdit.style.top=((rect.bottom-bounds.top)/scale)+'px';
  }
  if(typeof ResizeObserver==='function'&&photo){const observer=new ResizeObserver(()=>mediaControls(editor.dataset.view!=='preview'));observer.observe(photo);observer.observe(card);}
  const tools=editor.querySelector('.shape-tools');
  const modes=node('div',{class:'inline-editor-modes',role:'group','aria-label':'Режим редактирования'});
  editor.dataset.editMode='simple';
  const advanced=()=>editor.dataset.editMode==='advanced';
  for(const [mode,label]of [['simple','Простой'],['advanced','Продвинутый']]){const button=node('button',{type:'button','data-edit-mode':mode,'aria-pressed':String(mode==='simple')},label);button.addEventListener('click',()=>{endGesture();suppressClickUntil=0;editor.dataset.editMode=mode;status.textContent='';sync();});modes.append(button);}
  if(api.settingsPanel)api.settingsPanel.append(modes);else host.append(modes);
  host.append(actions);if(tools)host.append(tools);host.append(preview,status);form.prepend(host);editor.classList.add('inline-builder');
  let syncing=false,pendingSync=false,pendingContact=null,selection=null,insertionAnchor=null;
  function rememberSelection(el){
    if(!el)return;
    const button=el.hasAttribute('data-layout-button'),block=button||el.hasAttribute('data-layout-element')?el.closest('[data-layout-block]'):el;
    selection={block:block?.dataset.layoutBlock||(button?'contacts':''),button:button?Number(el.dataset.layoutButton):null};
  }
  card.addEventListener('card:selection',event=>rememberSelection(event.detail.element));
  form.addEventListener('card:begin-insert',()=>{
    if(!selection)rememberSelection(card.querySelector('.size-selected'));
    insertionAnchor=selection?{...selection}:null;
  });
  const insertion=node('div',{class:'inline-insert-toolbar'}),insertionButton=node('button',{type:'button'},'+ Добавить блок / элемент');
  insertion.append(insertionButton);host.prepend(insertion);insertionButton.addEventListener('click',()=>api.choose());
  const mobileAdd=node('button',{type:'button',class:'builder-mobile-add'},'+ Добавить блок / элемент');
  mobileAdd.addEventListener('click',()=>api.choose());
  editor.querySelector(':scope>.builder-toolbar')?.prepend(mobileAdd);
  const input=name=>form.elements.namedItem(name),value=name=>input(name)?.value.trim()||'';
  function hasContent(key){if(key==='booking')return /^(true|1|on)$/i.test(value('booking_enabled'));if(api.isRemoved(key))return false;if(key==='carousel')return [...card.querySelectorAll('.carousel-slide')].some(slide=>!slide.hidden);if(key==='video')return Boolean(window.CardVideos?.fromForm(form).length);if(key==='business')return Boolean(value('work_status')||Array.from({length:7},(_,day)=>value(`work_${day}_open`)&&value(`work_${day}_close`)).some(Boolean));if(key==='map')return Boolean(value('map_address'));if(key==='daisy'){try{return (JSON.parse(input('daisy_data').value||'{}').items||[]).length>0;}catch{return false;}}return true;}
  function persist(){const source=input('layout_data');source.value=JSON.stringify(layout.get(card));source.dispatchEvent(new Event('input',{bubbles:true}));}
  function insert(key){
    const config=layout.get(card),visible=[...card.querySelectorAll(':scope>[data-layout-block="cover"],:scope>[data-layout-block="avatar"],.contact-body>[data-layout-block]')].filter(el=>!el.hasAttribute('data-layout-button')&&!el.hidden&&!el.closest('[hidden]')).map(keyFor);
    const order=[...new Set([...(config.order||[]),...visible])],anchor=insertionAnchor||selection;
    config.order=window.CardEditorDrag.insertOrder(order,key,anchor?.block);
    insertionAnchor=null;
    layout.set(card,config);persist();sync();
  }
  function insertionControls(editing){insertion.hidden=!editing;}
  function placeholders(){
    const booking=card.querySelector('[data-layout-block="booking"]');if(booking)booking.hidden=!hasContent('booking');
    for(const key of ['carousel','video','map','daisy','business','document','booking']){
      const block=card.querySelector(`[data-layout-block="${key}"]`);
      if(block&&!hasContent(key))block.hidden=true;
    }
    const grid=card.querySelector('.contact-actions');
    grid?.querySelectorAll('[data-empty-contact]').forEach(el=>el.remove());
    if(grid&&!grid.querySelector('[data-layout-button]')){grid.hidden=true;const wrapper=grid.closest('[data-design-block="contacts"]');if(wrapper)wrapper.hidden=true;}
    contactSlot();
  }
  function contactSlot(){
    const grid=card.querySelector('.contact-actions');if(!grid||editor.dataset.view==='preview')return;
    const buttons=[...grid.querySelectorAll(':scope>[data-layout-button]')];if(!buttons.length||buttons.length>=30)return;
    const last=buttons.at(-1),style=getComputedStyle(last),columns=getComputedStyle(grid).gridTemplateColumns.split(/\s+/).length;
    const spans=buttons.map(el=>{const computed=getComputedStyle(el);return Number((computed.gridColumnStart+' '+computed.gridColumnEnd).match(/span\s+(\d+)/)?.[1])||1;});
    const tileSettings=layout.get(card).containers?.contacts,tiled=tileSettings?.mode==='tiles',independent=grid.dataset.independentTiles==='true';
    const span=tiled?1:window.CardEditorDrag.contactGap(spans,columns),add=node('button',{type:'button','data-empty-contact':'','data-inline-edit':'contacts',class:'inline-add-contact','aria-label':'Добавить контакт',title:'Добавить контакт'},'+');
    add.style.setProperty('--add-span',span);add.style.setProperty('--add-radius',style.borderRadius);add.style.setProperty('--add-height',(tiled?window.CardResponsive.cellWidth(grid.clientWidth||grid.getBoundingClientRect().width,tileSettings):last.getBoundingClientRect().height)+'px');
    if(independent){add.style.setProperty('--add-width',(last.offsetWidth||last.getBoundingClientRect().width)+'px');add.style.setProperty('--add-height',(last.offsetHeight||last.getBoundingClientRect().height)+'px');}
    add.addEventListener('click',()=>{let count=0;try{count=JSON.parse(value('button_items')||'[]').length;}catch{}const widths=[25,33,50,66,75,100],width=widths.reduce((a,b)=>Math.abs(a-span/columns*100)<=Math.abs(b-span/columns*100)?a:b);pendingContact={count,config:grid.dataset.cellGrid==='true'?{cells:{width:1,height:1},shape:last.dataset.sizeShape||'auto'}:independent?{widthMode:'fixed',widthPx:Math.round(last.offsetWidth||last.getBoundingClientRect().width),height:Math.round(last.offsetHeight||last.getBoundingClientRect().height),shape:last.dataset.sizeShape||'auto'}:tiled?{span:1,rowSpan:1,shape:'icon'}:{width,shape:last.dataset.sizeShape||'square'}};api.choose();});
    grid.append(add);
    window.CardResponsive.refreshCells(grid,layout.get(card));
  }
  let buttonCount=JSON.parse(input('button_items')?.value||'[]').length;
  form.addEventListener('card:restore',()=>{buttonCount=JSON.parse(input('button_items')?.value||'[]').length;pendingContact=null;insertionAnchor=null;selection=null;});
  form.addEventListener('input',event=>{
    if(event.target.name!=='button_items')return;let items;try{items=JSON.parse(event.target.value);}catch{return;}
    const before=buttonCount,added=items.length>before,anchor=insertionAnchor||selection;buttonCount=items.length;
    if(!added)return;
    if(!before)insert('contacts');
    else if(!pendingContact&&Number.isInteger(anchor?.button)&&anchor.button>=0&&anchor.button<before){
      const config=layout.get(card);let order=[...new Set([...(config.buttonOrder||[]),...Array.from({length:before},(_,index)=>index)])],after=anchor.button;
      for(let index=before;index<items.length;index++){order=window.CardEditorDrag.insertOrder(order,index,after);after=index;}
      config.buttonOrder=order;layout.set(card,config);persist();
    }
    insertionAnchor=null;
  },true);
  form.addEventListener('input',event=>{if(event.target.name!=='button_items'||!pendingContact)return;let items;try{items=JSON.parse(event.target.value);}catch{return;}if(items.length>pendingContact.count){const config=layout.get(card);config.buttons??={};for(let i=pendingContact.count;i<items.length;i++)config.buttons[i]={...pendingContact.config,...config.buttons[i]};input('layout_data').value=JSON.stringify(config);layout.set(card,config);pendingContact=null;}},true);
  editor.addEventListener('close',()=>{setTimeout(()=>{if(!editor.querySelector('dialog[open]'))pendingContact=null;},0);},true);
  function edit(key,index){rememberSelection(card.querySelector(index!==undefined?`[data-layout-button="${index}"]`:`[data-layout-block="${key}"]`));if(key?.startsWith('text-')&&window.CardTextBlocks?.get().find(b=>b.id===key)?.type==='elements'){window.CardElements?.open(key);return;}if(editor.dataset.adminEditor==='true'&&window.CardInspector){window.CardInspector.select(key,index);return;}if(index!==undefined)api.choose('all',Number(index));else if(key?.startsWith('text-'))window.CardTextBlocks?.open(key);else if(['identity','bio'].includes(key))api.profile();else if(['cover','avatar','logo','contacts','socials','primaryAction','booking'].includes(key)&&api.editBlock)api.editBlock(key);else if(['cover','avatar','logo'].includes(key))editor.querySelector(`.builder-image-${key==='cover'?'header':key} input[type=file]`)?.click();else if(key==='save')window.CardActionButtons?.open('save');else if(key==='daisy')api.daisy();else if(['carousel','video','map','document'].includes(key))api.openMedia(key);else if(key==='business')api.features();else api.choose();}
  card.addEventListener('card:edit-block',event=>edit(event.detail.key,event.detail.index));
  function keyFor(el){if(el.hasAttribute('data-slide-id'))return 'photo:'+el.dataset.slideId;if(el.hasAttribute('data-layout-button'))return 'button:'+el.dataset.layoutButton;return el.hasAttribute('data-element-id')?'element:'+el.dataset.elementId:el.dataset.layoutBlock;}
  function peers(el){if(el.hasAttribute('data-slide-id'))return [...el.parentElement.querySelectorAll(':scope>[data-slide-id]')].filter(slide=>!slide.hidden);if(el.hasAttribute('data-element-id')&&!el.hasAttribute('data-layout-button'))return [...(el.closest('[data-layout-block]')||el.parentElement).querySelectorAll('[data-element-id]')];return (el.hasAttribute('data-layout-button')?[...el.parentElement.querySelectorAll(':scope>[data-layout-button]')]:[...card.querySelectorAll(':scope>[data-layout-block="cover"],:scope>[data-layout-block="avatar"],.contact-body>[data-layout-block]')]).filter(item=>!item.hidden&&!item.closest('[hidden]'));}
  function reorder(el,target,after,overlap=50,avatarX=50){
    const isButton=el.hasAttribute('data-layout-button');if(!target||isButton!==target.hasAttribute('data-layout-button'))return;const list=peers(el);if(!list.includes(target)||el===target)return;
    const keys=list.map(keyFor),key=keyFor(el),onCover=key==='avatar'&&keyFor(target)==='cover';keys.splice(keys.indexOf(key),1);keys.splice(keys.indexOf(keyFor(target))+(onCover||after?1:0),0,key);
    const config=layout.get(card);if(isButton){config.buttonOrder=keys.map(key=>Number(key.split(':')[1]));if(config.containers?.contacts?.mode==='cells')for(const cfg of Object.values(config.buttons||{}))if(cfg.cells){delete cfg.cells.column;delete cfg.cells.row;}}else{config.order=keys;if(key==='avatar'){config.avatarOverlap=onCover?overlap:0;if(onCover)config.avatarX=avatarX;}}
    layout.set(card,config);persist();status.textContent=onCover?'Фото наложено на обложку. Сохраните визитку.':'Порядок блоков изменён. Сохраните визитку.';
  }
  // Touch listeners let a normal swipe scroll, but keep the held gesture in the editor.
  let gesture=null,suppressClickUntil=0;
  const clearDrop=()=>card.querySelectorAll('.block-drop-target').forEach(el=>el.classList.remove('block-drop-target'));
  function startContactPreview(g){
    if(!g.el.hasAttribute('data-layout-button'))return;
    g.parent=g.el.parentElement;g.placeholder=g.el.cloneNode(false);g.placeholder.removeAttribute('data-layout-button');g.placeholder.removeAttribute('data-element-id');g.placeholder.removeAttribute('href');g.placeholder.removeAttribute('id');g.placeholder.setAttribute('aria-hidden','true');g.placeholder.setAttribute('tabindex','-1');g.placeholder.classList.remove('size-selected');g.placeholder.classList.add('contact-insert-placeholder');
    g.parent.insertBefore(g.placeholder,g.el);g.parent.classList.add('contact-drag-preview');
    g.placeholder.style.setProperty('outline','2px dashed var(--accent,#2457db)','important');g.placeholder.style.setProperty('outline-offset','-2px','important');
    const parent=g.parent.getBoundingClientRect(),scale=parent.width/Math.max(1,g.parent.offsetWidth||parent.width);
    for(const [key,value]of Object.entries({width:g.rect.width/scale+'px',height:g.rect.height/scale+'px','min-height':'0','aspect-ratio':'auto',flex:'0 0 '+g.rect.width/scale+'px','grid-column':g.parent.dataset.cellGrid==='true'?'var(--tile-column) / span var(--tile-width)':'auto','grid-row':g.parent.dataset.cellGrid==='true'?'var(--tile-row) / span var(--tile-height)':'auto'}))g.placeholder.style.setProperty(key,value,'important');
    g.dragStyles=new Map();
    for(const [key,value] of Object.entries({position:'absolute','grid-column':'auto','grid-row':'auto',left:(g.rect.left-parent.left)/scale+'px',top:(g.rect.top-parent.top)/scale+'px',width:g.rect.width/scale+'px',height:g.rect.height/scale+'px',margin:'0'})){
      g.dragStyles.set(key,[g.el.style.getPropertyValue(key),g.el.style.getPropertyPriority(key)]);g.el.style.setProperty(key,value,'important');
    }
    g.previewAnimations=new Map();
    if(g.parent.dataset.cellGrid==='true'&&window.CardResponsive){
      const positions=window.CardResponsive.placements(g.parent,layout.get(card)),bottom=Math.max(0,...[...positions.values()].map(p=>p.row+p.height));
      g.extension=node('div',{class:'contact-grid-extension','aria-hidden':'true'});g.extension.style.setProperty('grid-row',String(bottom+1));g.parent.append(g.extension);
    }
  }
  function previewContact(g,target,after){
    if(!g.placeholder||!target||target.parentElement!==g.parent||g.parent.dataset.cellGrid==='true')return;
    const before=after?target.nextSibling:target;if(before===g.placeholder)return;
    const entries=peers(g.el).filter(el=>el!==g.el),positions=new Map(entries.map(el=>[el,el.getBoundingClientRect()]));
    g.previewAnimations.forEach(animation=>animation.cancel());g.previewAnimations.clear();
    g.parent.insertBefore(g.placeholder,before);
    g.spaces?.forEach(marker=>marker.hidden=true);clearDrop();
    if(window.matchMedia?.('(prefers-reduced-motion: reduce)').matches)return;
    const scale=card.getBoundingClientRect().width/Math.max(1,card.offsetWidth||card.getBoundingClientRect().width);
    for(const el of entries){const old=positions.get(el),next=el.getBoundingClientRect(),dx=(old.left-next.left)/scale,dy=(old.top-next.top)/scale;if((Math.abs(dx)>1||Math.abs(dy)>1)&&el.animate)g.previewAnimations.set(el,el.animate([{translate:`${dx}px ${dy}px`},{translate:'0px 0px'}],{duration:160,easing:'cubic-bezier(.2,.8,.2,1)'}));}
  }
  function stopContactPreview(g){
    g.previewAnimations?.forEach(animation=>animation.cancel());g.extension?.remove();g.placeholder?.remove();g.parent?.classList.remove('contact-drag-preview');
    g.dragStyles?.forEach(([value,priority],key)=>{if(value)g.el.style.setProperty(key,value,priority);else g.el.style.removeProperty(key);});
  }
  function endGesture(commit=false){
    const g=gesture;if(!g)return;gesture=null;clearTimeout(g.timer);cancelAnimationFrame(g.frame);
    commit=commit&&Boolean(g.moved)&&g.el.isConnected!==false;
    try{if(commit&&g.active)locate(g);}catch{commit=false;}
    finally{clearDrop();g.spaces?.forEach(el=>el.remove());stopContactPreview(g);g.el.classList.remove('block-moving');g.el.style.removeProperty('translate');card.classList.remove('block-dragging');if(card.hasPointerCapture?.(g.id))card.releasePointerCapture(g.id);}
    try{
    if(g.active){suppressClickUntil=Date.now()+500;if(commit&&g.target){
      if(g.cellDrop){
        const config=layout.get(card);window.CardResponsive.moveCell(g.parent,config,g.el.dataset.layoutButton,g.cellDrop);layout.set(card,config);persist();status.textContent='Элемент перемещён. Сохраните визитку.';
      }
      else if(g.external||g.elementItem||g.photoId){
        const targetBlock=g.target.hasAttribute('data-element-id')?g.target.closest('[data-layout-block]'):g.target,targetKey=targetBlock?.dataset.layoutBlock;
        const existing=window.CardTextBlocks?.get().some(b=>b.id===targetKey&&b.type==='elements'),item=g.elementItem?window.CardTextBlocks?.get().flatMap(b=>b.items||[]).find(i=>i.id===g.elementItem):null;
        const destination=existing?targetKey:targetKey==='carousel'&&(g.photoId||item?.kind==='photo')?'carousel':targetKey==='contacts'&&(item?.kind==='button'||!g.elementItem)?'contacts':'new';
        const options={openEditor:false,targetItem:g.target.dataset.elementId,after:g.after};
        const id=g.photoId?window.CardElements?.transfer(null,destination,{...options,photoId:g.photoId}):g.elementItem?window.CardElements?.transfer(g.elementItem,destination,options):api.detachFileButton?.(Number(g.el.dataset.layoutButton),{...options,target:destination});
        if(id){if(destination==='contacts'&&g.contactTarget){const moved=card.querySelector(`[data-layout-button="${item?.buttonIndex??g.el.dataset.layoutButton}"]`),target=card.querySelector(`[data-layout-button="${g.contactTarget.index}"]`);if(moved&&target)reorder(moved,target,g.contactTarget.after);}if(destination==='new'){g.key=id;g.el=card.querySelector(`[data-layout-block="${id}"]`);const target=card.querySelector(`[data-layout-block="${targetKey}"]`);if(g.el&&target)reorder(g.el,target,g.after);}else{g.key=id;status.textContent='Элемент перенесён. Сохраните визитку.';}}
        else status.textContent='Не удалось перенести элемент. В блоке доступно 20 элементов, в визитке — 20 блоков.';
      }
      else reorder(g.el,g.target,g.after,g.overlap,g.avatarX);
    }const current=g.key.startsWith('photo:')?card.querySelector(`[data-layout-block="carousel"]`):g.key.startsWith('element:')?card.querySelector(`[data-element-id="${g.key.slice(8)}"]`)?.closest('[data-layout-block]'):g.key.startsWith('button:')?card.querySelector(`[data-layout-button="${g.key.slice(7)}"]`):card.querySelector(`[data-layout-block="${g.key}"]`);layout.select(card,current);if(!commit||!g.target)status.textContent='Блок выбран. Тяните за края, чтобы изменить размер.';}
    }finally{if(pendingSync){pendingSync=false;sync();}}
  }
  function locate(g){
    if(g.placeholder&&g.parent.dataset.cellGrid!=='true'){const r=g.placeholder.getBoundingClientRect();if(g.x>=r.left&&g.x<=r.right&&g.y>=r.top&&g.y<=r.bottom)return;}
    clearDrop();g.contactTarget=null;g.cellDrop=null;
    if(g.parent?.dataset.cellGrid==='true'&&window.CardResponsive){
      const r=g.parent.getBoundingClientRect();
      if(g.x>=r.left&&g.x<=r.right&&g.y>=r.top&&g.y<=r.bottom){
        g.cellDrop=window.CardResponsive.cellPosition(g.parent,layout.get(card),g.el.dataset.layoutButton,g.x-(g.startX-g.rect.left),g.y-(g.startY-g.rect.top));
        g.external=false;g.target=g.cellDrop?g.el:null;g.spaces?.forEach(marker=>marker.hidden=true);
        if(g.cellDrop){const p=window.CardResponsive.placements(g.parent,layout.get(card)).get(g.el.dataset.layoutButton);g.placeholder.style.setProperty('--tile-column',String(g.cellDrop.column+1));g.placeholder.style.setProperty('--tile-row',String(g.cellDrop.row+1));g.placeholder.style.setProperty('--tile-width',String(p.width));g.placeholder.style.setProperty('--tile-height',String(p.height));status.textContent='Отпустите, чтобы переместить элемент в выбранную ячейку.';}return;
      }
    }
    const buttons=g.el.hasAttribute('data-layout-button'),entries=peers(g.el).map(element=>({element,rect:element===g.el?(g.placeholder?.getBoundingClientRect()||{left:g.rect.left,right:g.rect.right,width:g.rect.width,height:g.rect.height,top:g.rect.top+card.getBoundingClientRect().top-g.cardTop,bottom:g.rect.bottom+card.getBoundingClientRect().top-g.cardTop}):element.getBoundingClientRect()}));
    const parent=(buttons||g.elementItem||g.photoId)?(g.photoId?g.el.parentElement:g.el.closest('[data-layout-block]')||g.el.parentElement).getBoundingClientRect():null;
    g.external=(buttons||Boolean(g.elementItem)||Boolean(g.photoId))&&(g.y<parent.top-8||g.y>parent.bottom+8||g.x<parent.left-8||g.x>parent.right+8);
    if(g.external){
      g.spaces?.forEach(marker=>marker.hidden=true);
      const blocks=[...card.querySelectorAll(':scope>[data-layout-block="cover"],:scope>[data-layout-block="avatar"],.contact-body>[data-layout-block]')].filter(el=>!el.hasAttribute('data-layout-button')&&!el.hidden&&!el.closest('[hidden]'));
      const result=window.CardEditorDrag.destination(blocks.map(element=>({element,rect:element.getBoundingClientRect()})),g.x,g.y);
      g.target=result?.element||null;g.after=result?.after||false;
      if(g.target){g.target.classList.add('block-drop-target');g.target.dataset.dropSide=g.after?'after':'before';if(g.target.dataset.layoutBlock==='contacts'){const target=window.CardEditorDrag.destination([...g.target.querySelectorAll('[data-layout-button]')].filter(el=>el!==g.el).map(element=>({element,rect:element.getBoundingClientRect()})),g.x,g.y,true);if(target)g.contactTarget={index:target.element.dataset.layoutButton,after:target.after};}}
      if(g.target&&window.CardTextBlocks?.get().some(b=>b.id===g.target.dataset.layoutBlock&&b.type==='elements')){const rows=[...g.target.querySelectorAll('[data-element-id]')].filter(el=>el!==g.el);const itemTarget=window.CardEditorDrag.destination(rows.map(element=>({element,rect:element.getBoundingClientRect()})),g.x,g.y,buttons);if(itemTarget){g.target.classList.remove('block-drop-target');g.target=itemTarget.element;g.after=itemTarget.after;g.target.classList.add('block-drop-target');g.target.dataset.dropSide=g.after?'after':'before';}}
      status.textContent='Отпустите, чтобы перенести элемент в выбранное место.';return;
    }
    if(g.photoId){g.target=null;return;}
    const spaces=buttons?window.CardEditorDrag.contactSpaces(entries,g.el.parentElement.getBoundingClientRect(),g.rect.width).filter(space=>space.element!==g.el):[];
    const result=window.CardEditorDrag.destination(entries.filter(entry=>entry.element!==g.el),g.x,g.y,buttons,spaces);
    const bounds=card.getBoundingClientRect(),scale=bounds.width/Math.max(1,card.offsetWidth||bounds.width);g.spaces??=[];
    spaces.forEach((space,index)=>{let marker=g.spaces[index];if(!marker){marker=node('div',{class:'contact-drop-space','aria-hidden':'true'},'+');card.append(marker);g.spaces.push(marker);}const r=space.rect;marker.hidden=false;marker.style.left=(r.left-bounds.left)/scale+'px';marker.style.top=(r.top-bounds.top)/scale+'px';marker.style.width=r.width/scale+'px';marker.style.height=r.height/scale+'px';marker.classList.toggle('contact-drop-space-active',result?.space===space);});
    g.spaces.slice(spaces.length).forEach(marker=>marker.hidden=true);
    g.target=result?.element||null;g.after=result?.after||false;
    if(g.target){
      if(g.key==='avatar'&&keyFor(g.target)==='cover'){const r=g.target.getBoundingClientRect(),photo=g.el.querySelector('.contact-avatar:not(.avatar-photo)')||g.el,p=photo.getBoundingClientRect(),h=p.height||88;g.overlap=Math.round(Math.max(10,Math.min(100,(r.bottom-g.y+h/2)/h*100)));g.avatarX=Math.round(Math.max(0,Math.min(100,(g.x-r.left-p.width/2)/Math.max(1,r.width-p.width)*100)));}
      if(!result?.space){g.target.classList.add('block-drop-target');g.target.dataset.dropSide=g.after?'after':'before';}
      previewContact(g,g.target,g.after);
    }
  }
  function scrollRoot(el){for(let parent=el.parentElement;parent&&parent!==document.body;parent=parent.parentElement){if(parent.scrollHeight>parent.clientHeight&&/(auto|scroll)/.test(getComputedStyle(parent).overflowY))return parent;}return null;}
  function scrollPosition(g){return window.scrollY+(g.scrollRoot?.scrollTop||0);}
  function dragFrame(){
    const g=gesture;if(!g?.active)return;if(g.el.isConnected===false){endGesture();return;}
    const viewport=g.scrollRoot?.getBoundingClientRect(),top=Math.max(70,viewport?.top||0),bottom=Math.min(innerHeight,viewport?.bottom||innerHeight),speed=g.moved?window.CardEditorDrag.scrollSpeed(g.y,top,bottom):0;
    if(speed){if(g.scrollRoot)g.scrollRoot.scrollTop+=speed;else window.scrollBy({top:speed,behavior:'instant'});}
    const bounds=card.getBoundingClientRect(),r=g.photoRect||g.rect,dx=Math.max(bounds.left-r.left,Math.min(bounds.right-r.right,g.x-g.startX));
    g.el.style.translate=`${dx}px ${g.y-g.startY+scrollPosition(g)-g.scrollY}px`;if(g.moved)locate(g);g.frame=requestAnimationFrame(dragFrame);
  }
  function beginGesture(event,x,y,id,touch,fromGrip=false){
    if(editor.dataset.adminEditor==='true'&&!fromGrip&&event.target.closest('[data-text-key]'))return;
    if(editor.dataset.view==='preview'||!fromGrip&&event.target.closest('.size-handle,[data-block-disclosure-toggle],.inline-edit-block,.inline-remove-block,.block-move-grip,input,textarea,select,[data-empty-contact],[data-inline-media]'))return;
    const el=event.target.closest('[data-slide-id]')||event.target.closest('[data-element-id]')||event.target.closest('[data-layout-button],[data-layout-block]');if(!el||!peers(el).includes(el))return;endGesture();
    const g=gesture={el,photoId:el.dataset.slideId,elementItem:el.dataset.elementId,key:keyFor(el),startX:x,startY:y,x,y,id,touch,active:false,target:null};
    g.activate=()=>{if(gesture!==g||g.active||!el.isConnected)return;clearTimeout(g.timer);g.active=true;g.rect=el.getBoundingClientRect();g.cardTop=card.getBoundingClientRect().top;if(g.key==='avatar')g.photoRect=(el.querySelector('.contact-avatar:not(.avatar-photo)')||el).getBoundingClientRect();g.scrollRoot=scrollRoot(el);g.scrollY=scrollPosition(g);startContactPreview(g);layout.select(card,(g.elementItem||g.photoId)&&!el.hasAttribute('data-layout-button')?el.closest('[data-layout-block]'):el);if(!touch)card.setPointerCapture?.(id);el.classList.add('block-moving');card.classList.add('block-dragging');navigator.vibrate?.(15);status.textContent='Перетаскивайте блок на нужное место.';g.frame=requestAnimationFrame(dragFrame);};if(fromGrip)g.activate();else g.timer=setTimeout(g.activate,350);
  }
  function moveGesture(event,x,y){const g=gesture;if(!g)return;if(g.el.isConnected===false){endGesture();return;}g.x=x;g.y=y;g.moved=g.moved||Math.hypot(x-g.startX,y-g.startY)>6;if(!g.active){if(Math.hypot(x-g.startX,y-g.startY)>8){if(g.touch){endGesture();return;}g.activate();}if(!g.active)return;}if(event.cancelable)event.preventDefault();if(g.moved)locate(g);}
  card.addEventListener('touchstart',event=>{if(event.touches.length!==1){endGesture();return;}const t=event.touches[0];beginGesture(event,t.clientX,t.clientY,t.identifier,true);},{passive:true});
  window.addEventListener('touchmove',event=>{if(!gesture?.touch)return;if(event.touches.length!==1){endGesture();return;}const t=[...event.touches].find(t=>t.identifier===gesture.id);if(t)moveGesture(event,t.clientX,t.clientY);},{passive:false});
  window.addEventListener('touchend',event=>{if(gesture?.touch&&[...event.changedTouches].some(t=>t.identifier===gesture.id))endGesture(true);});
  window.addEventListener('touchcancel',()=>endGesture());
  card.addEventListener('pointerdown',event=>{if(event.pointerType!=='touch'&&event.button===0)beginGesture(event,event.clientX,event.clientY,event.pointerId,false);});
  window.addEventListener('pointermove',event=>{if(gesture&&!gesture.touch&&gesture.id===event.pointerId)moveGesture(event,event.clientX,event.clientY);});
  window.addEventListener('pointerup',event=>{if(gesture&&!gesture.touch&&gesture.id===event.pointerId)endGesture(true);});
  window.addEventListener('pointercancel',event=>{if(gesture&&!gesture.touch&&gesture.id===event.pointerId)endGesture();});
  card.addEventListener('lostpointercapture',event=>{if(gesture?.id===event.pointerId)endGesture();});
  window.addEventListener('blur',()=>endGesture());window.addEventListener('pagehide',()=>endGesture());
  window.addEventListener('scroll',()=>{if(gesture&&!gesture.active)endGesture();},{passive:true});
  window.addEventListener('keydown',event=>{if(event.key==='Escape')endGesture();});
  card.addEventListener('contextmenu',event=>{if(editor.dataset.view!=='preview'&&event.target.closest('[data-layout-block],[data-layout-button]'))event.preventDefault();});
  card.addEventListener('dragstart',event=>{if(editor.dataset.view!=='preview')event.preventDefault();});
  card.addEventListener('click',event=>{if(advanced()||editor.dataset.view==='preview'||event.target.closest('[data-inline-edit],[data-inline-media],.block-move-grip,.size-handle,[data-block-disclosure-toggle],input,textarea,select'))return;const block=event.target.closest('[data-layout-button],[data-layout-block]');if(!block)return;event.preventDefault();event.stopImmediatePropagation();edit(block.dataset.layoutBlock,block.dataset.layoutButton);},true);
  // Suppress the synthetic click after a hold, before the layout click handler sees it.
  form.addEventListener('click',event=>{if(Date.now()<suppressClickUntil&&card.contains(event.target)){event.preventDefault();event.stopImmediatePropagation();}},true);
  function moveKeys(el){
    if(el.dataset.moveKeysBound)return;el.dataset.moveKeysBound='true';
    if(!el.hasAttribute('tabindex'))el.setAttribute('tabindex','0');
    el.setAttribute('aria-keyshortcuts','Alt+ArrowUp Alt+ArrowDown Alt+ArrowLeft Alt+ArrowRight');
    el.addEventListener('keydown',event=>{if(event.target!==el||!event.altKey||!['ArrowUp','ArrowDown','ArrowLeft','ArrowRight'].includes(event.key))return;event.preventDefault();const key=keyFor(el),list=peers(el),i=list.indexOf(el),direction=['ArrowUp','ArrowLeft'].includes(event.key)?-1:1;reorder(el,list[i+direction],direction>0);const next=key.startsWith('button:')?card.querySelector(`[data-layout-button="${key.split(':')[1]}"]`):card.querySelector(`[data-layout-block="${key}"]`);next?.focus?.();});
  }

  function controls(editing){
    card.querySelectorAll('[data-inline-edit].inline-edit-block,.inline-remove-block,.block-move-grip').forEach(node=>node.remove());if(!editing)return;
    for(const el of card.querySelectorAll('[data-layout-block],[data-layout-button]')){
      if(el.hidden||el.closest('[hidden]'))continue;if(el.hasAttribute('data-layout-button'))continue;const key=keyFor(el);if(['logo','cover','avatar'].includes(key)){
        const slot=key==='cover'?'header':key;
        if(editor.querySelector(`[data-image-slot="${slot}"] .avatar-remove`))addRemove(el,key);
        if(key!=='logo'&&peers(el).includes(el))moveKeys(el);
      }
      if(!(advanced()&&(el.hasAttribute('data-layout-button')||['cover','avatar'].includes(key)))&&!el.querySelector(':scope>.inline-edit-block')){const button=node('button',{type:'button',class:'inline-edit-block','data-inline-edit':key,'aria-label':'Изменить '+(labels[key]||'контакт')},'Изменить');button.addEventListener('click',event=>{event.stopPropagation();edit(el.dataset.layoutBlock,el.dataset.layoutButton);});el.append(button);}
      if(el.hasAttribute('data-layout-button')||key.startsWith('text-')||['bio','business','carousel','video','map','document','daisy','booking'].includes(key)){
        addRemove(el,key);
      }
      if(peers(el).includes(el))moveKeys(el);
    }
  }
  function addRemove(el,key){
    const remove=node('button',{type:'button',class:'inline-remove-block','data-inline-edit':key,'aria-label':'Удалить '+(labels[key]||'контакт'),title:'Удалить блок'},'×');
    remove.addEventListener('click',event=>{event.preventDefault();event.stopPropagation();api.removeBlock(el.dataset.layoutBlock,el.dataset.layoutButton);status.textContent='Блок удалён. Сохраните визитку.';});el.append(remove);
  }
  function sync(){if(gesture?.active){pendingSync=true;return;}if(syncing)return;syncing=true;try{const editing=editor.dataset.view!=='preview',design=editing&&advanced();if(!editing)endGesture();layout.refresh(card);mediaControls(editing);placeholders(editing);layout.setEditing(card,editing,{simple:!advanced()});card.classList.toggle('content-editing',editing&&!design);controls(editing);insertionControls(editing);modes.hidden=!editing;modes.querySelectorAll('button').forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.editMode===editor.dataset.editMode)));}finally{syncing=false;}}
  form.addEventListener('card:insert-block',event=>insert(event.detail.key));form.addEventListener('card:editor-view',sync);form.addEventListener('input',sync);form.addEventListener('change',sync);
  form.addEventListener('card:preview-resize',sync);
  const observer=new MutationObserver(()=>{if(!syncing)sync();});observer.observe(editor,{attributes:true,attributeFilter:['data-view']});
  sync();
})();
