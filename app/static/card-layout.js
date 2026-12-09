/* Responsive sizes, bounded to the card width; editor handles never reach public markup. */
(() => {
  const scriptUrl=document.currentScript?.src;
  const states=new WeakMap(),daisies=new WeakMap(),widths=[25,33,50,66,75,100],counts=[1,1.5,2,2.5,3,4];
  const node=(tag,attrs={},text)=>{const e=document.createElement(tag);for(const [k,v]of Object.entries(attrs))e.setAttribute(k,v);if(text!==undefined)e.textContent=text;return e;};
  const nearest=(values,n)=>values.reduce((a,b)=>Math.abs(a-n)<=Math.abs(b-n)?a:b);
  const clamp=(n,min,max)=>Math.round(Math.max(min,Math.min(max,n)));
  // Store the photo's own border box, independent of its current layout container.
  function preserveAvatarSize(card,layout){
    if(layout.avatarWidth)return;
    const photo=card.querySelector('.contact-avatar:not(.avatar-photo)');if(!photo)return;
    const rect=photo.getBoundingClientRect(),scale=card.getBoundingClientRect().width/Math.max(1,card.offsetWidth||card.getBoundingClientRect().width);
    if(!rect.width||!rect.height)return;
    layout.avatarWidth=clamp(photo.offsetWidth||rect.width/scale,44,720);
    const config=(layout.blocks??={}).avatar??={};
    config.height=clamp(photo.offsetHeight||rect.height/scale,44,720);
    if(config.radius===undefined&&!config.shape&&typeof getComputedStyle==='function'){
      const radius=getComputedStyle(photo).borderTopLeftRadius;
      config.radius=clamp(parseFloat(radius)*(radius.endsWith('%')?layout.avatarWidth/100:1)||0,0,180);
    }
  }
  function resizeButton(config,width,parentWidth){
    if(width<=44){config.shape='icon';config.iconSize=clamp(width,16,44);config.height=config.iconSize;delete config.width;}
    else{if(config.shape==='icon'){config.shape='square';config.height=0;}config.width=nearest(widths,width/Math.max(1,parentWidth)*100);}
  }
  function resizeIcon(config,width){config.shape='icon';config.iconSize=clamp(width,12,48);config.height=config.iconSize;delete config.width;}
  function read(card){const scripts=card.querySelectorAll('[data-card-layout] script');try{return {layout:JSON.parse(scripts[0]?.textContent||'{}')||{},daisy:JSON.parse(scripts[1]?.textContent||'{}')||{}};}catch{return {layout:{},daisy:{}};}}
  function identify(card){
    card.querySelectorAll('[data-design-block]').forEach(el=>el.dataset.layoutBlock=el.dataset.designBlock);
    const selectors={cover:'.contact-cover',avatar:'.contact-avatar',logo:'.card-logo',bio:'[data-preview="bio"]',save:'.contact-save-group',business:'.work-summary',contacts:'.contact-actions',socials:'.social-section',carousel:'[data-content-block="carousel"]',video:'[data-content-block="video"]',document:'[data-content-block="document"]',map:'[data-content-block="map"]'};
    for(const [key,selector]of Object.entries(selectors)){if(card.querySelector(`[data-layout-block="${key}"]`))continue;const el=card.querySelector(selector);if(el)el.dataset.layoutBlock=key;}
    return [...card.querySelectorAll('[data-layout-block],[data-layout-button]'),...card.querySelectorAll('[data-layout-element]')];
  }
  const keyFor=el=>el.hasAttribute('data-layout-element')?'element:'+el.dataset.layoutElement:el.hasAttribute('data-layout-button')?'button:'+el.dataset.layoutButton:el.dataset.layoutBlock;
  function orderBlocks(card,state){
    const nestedBusiness=card.querySelector('[data-work-summary]'),identity=nestedBusiness?.closest('[data-design-block="identity"]');
    if(identity)identity.after(nestedBusiness);
    const order=state.layout.order,body=card.querySelector('.contact-body');
    if(order?.length&&body){
      const cover=card.querySelector(':scope>.contact-cover');if(cover)body.prepend(cover);
      const avatar=card.querySelector(':scope>.contact-avatar');if(avatar){const wrap=node('div',{'data-layout-block':'avatar',class:'layout-avatar-wrap'});delete avatar.dataset.layoutBlock;delete avatar.dataset.sizeShape;delete avatar.dataset.sizeWidth;avatar.classList.remove('has-custom-size');for(const name of ['--size-height','--size-radius','--size-span'])avatar.style.removeProperty(name);avatar.querySelectorAll(':scope>.size-handle').forEach(handle=>handle.remove());avatar.before(wrap);wrap.append(avatar);body.prepend(wrap);}
      const business=card.querySelector('[data-layout-block="business"]');if(business&&business.parentElement!==body)body.append(business);
      const children=[...body.children],original=new Map(children.map((el,i)=>[el,i])),rank=el=>{const i=order.indexOf(el.dataset.layoutBlock);return i<0?order.length+original.get(el):i;};
      children.sort((a,b)=>rank(a)-rank(b)).forEach((el,index)=>{if(body.children[index]!==el)body.insertBefore(el,body.children[index]||null);});
    }
    const buttons=state.layout.buttonOrder,grid=card.querySelector('.contact-actions.builder-contact-buttons');
    if(buttons?.length&&grid){const children=[...grid.children],original=new Map(children.map((el,i)=>[el,i])),rank=el=>{const i=buttons.indexOf(Number(el.dataset.layoutButton));return i<0?buttons.length+original.get(el):i;};children.sort((a,b)=>rank(a)-rank(b)).forEach((el,index)=>{if(grid.children[index]!==el)grid.insertBefore(el,grid.children[index]||null);});}
  }
  function dimensions(state,key,create=false){const [group,index]=key.split(':');const map=group==='element'?(create?state.layout.elements??={}:state.layout.elements):group==='button'?(create?state.layout.buttons??={}:state.layout.buttons):(create?state.layout.blocks??={}:state.layout.blocks);return create?map[index??key]??={}:map?.[index??key]||{};}
  function positionAvatar(card,state){
    const avatar=card.querySelector('.contact-body>[data-layout-block="avatar"]');if(!avatar)return;
    const cardWidth=card.getBoundingClientRect().width,scale=cardWidth/Math.max(1,card.offsetWidth||cardWidth)||1;
    const previous=avatar.previousElementSibling,cover=previous?.dataset.layoutBlock==='cover'&&!previous.hidden?previous:null;
    const composed=['forma','estate'].includes(card.dataset.presetStyle)&&card.dataset.customGeometry!=='true';
    const photo=avatar.querySelector('.contact-avatar:not(.avatar-photo)')||avatar,amount=cover&&!avatar.hidden&&!composed&&card.classList.contains('layout-custom')?state.layout.avatarOverlap??50:0;
    avatar.classList.toggle('avatar-on-cover',amount>0);avatar.style.setProperty('--avatar-overlap',Math.round(photo.getBoundingClientRect().height/scale*amount/100)+'px');
    const align=state.layout.avatarAlign;
    avatar.dataset.avatarAlign=align||'';
    if(amount>0||align){const p=photo.getBoundingClientRect(),r=(amount>0?cover:avatar.parentElement).getBoundingClientRect(),previousX=parseFloat(avatar.style.getPropertyValue('--avatar-offset-x'))||0,padding=amount>0?0:(parseFloat(getComputedStyle(avatar.parentElement).paddingLeft)||0)*scale,rightPadding=amount>0?0:(parseFloat(getComputedStyle(avatar.parentElement).paddingRight)||0)*scale,x=amount>0?(state.layout.avatarX??50):({left:0,center:50,right:100}[align]||0),target=r.left+padding+Math.max(0,r.width-padding-rightPadding-p.width)*x/100;avatar.style.setProperty('--avatar-offset-x',Math.round((previousX+(target-p.left)/scale)*1000)/1000+'px');}else avatar.style.setProperty('--avatar-offset-x','0px');
    if(typeof ResizeObserver==='function'&&!state.avatarObserver){state.avatarObserver=new ResizeObserver(()=>positionAvatar(card,state));for(const target of new Set([photo,avatar,avatar.parentElement,card,cover].filter(Boolean)))state.avatarObserver.observe(target);}
  }
  function size(el,config,button){
    el.classList.toggle('has-custom-size',Object.keys(config).length>0);
    if(button){if(config.iconSize)el.style.setProperty('--button-icon-size',config.iconSize+'px');else el.style.removeProperty('--button-icon-size');}
    const span={25:3,33:4,50:6,66:8,75:9,100:12}[config.width]||12;
    el.style.setProperty('--size-span',String(span));if(config.height)el.style.setProperty('--size-height',config.height+'px');else el.style.removeProperty('--size-height');
    el.style.setProperty('--size-radius',(config.shape==='circle'?999:config.radius??(button?14:el.hasAttribute('data-layout-element')?12:0))+'px');
    el.dataset.sizeShape=config.shape||'auto';
    el.dataset.sizeWidth=String(config.width|| (button?(Number(el.dataset.layoutButton)<2?50:33):100));
    if(el.hasAttribute('data-layout-element')){el.dataset.photoStyle=config.photoStyle||'';el.style.setProperty('--image-element-width',config.widthMode==='fixed'?(config.widthPx||120)+'px':(config.widthPercent||config.width||100)+'%');window.ButtonAppearance?.apply(el.querySelector(':scope>.card-pdf-button')||el,config.style||{});}
    if(button)el.style.setProperty('--button-span',String(config.width?span:Number(el.dataset.layoutButton)<2?6:4));
    if(el.dataset.layoutBlock==='map'){if(config.height)el.style.setProperty('--map-height',config.height+'px');else el.style.removeProperty('--map-height');}
    if(el.dataset.layoutBlock==='video'){
      if(config.height)el.style.setProperty('--video-player-height',config.height+'px');else el.style.removeProperty('--video-player-height');
    }
  }
  function setupDaisy(el){
    const old=daisies.get(el);if(old){old.position();return;}
    const toggle=el.querySelector('[data-daisy-toggle]');
    const links=()=>[...el.querySelectorAll('.daisy-petal')];
    const position=()=>{const radius=Math.max(60,Math.min(112,el.clientWidth/2-34));links().forEach((a,i)=>{const angle=-Math.PI/2+i*Math.PI*2/Math.max(1,links().length);a.style.setProperty('--petal-x',Math.cos(angle)*radius+'px');a.style.setProperty('--petal-y',Math.sin(angle)*radius+'px');a.style.setProperty('--petal-index',i);});};
    const set=open=>{el.dataset.open=String(open);toggle.setAttribute('aria-expanded',String(open));links().forEach(a=>{a.tabIndex=open?0:-1;a.setAttribute('aria-hidden',String(!open));});};
    toggle.addEventListener('click',()=>set(el.dataset.open!=='true'));
    el.addEventListener('keydown',event=>{if(event.key==='Escape'){set(false);toggle.focus();}});
    document.addEventListener('click',event=>{if(!el.contains(event.target))set(false);});
    const observer=typeof ResizeObserver==='function'?new ResizeObserver(position):null;observer?.observe(el);
    daisies.set(el,{position,set});set(false);position();
  }
  function renderDaisy(card,data){
    const el=card.querySelector('[data-daisy]');if(!el)return;
    const signature=JSON.stringify(data);if(el.dataset.signature===signature){setupDaisy(el);return;}
    el.dataset.signature=signature;const list=el.querySelector('.daisy-petals'),local=list.querySelector('[data-local-file]');if(local)card.dataset.localFileUrl=local.getAttribute('href');list.replaceChildren();
    const toggle=el.querySelector('[data-daisy-toggle]');
    let caption=toggle.querySelector('.daisy-center-label');
    if(!caption){toggle.replaceChildren();const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('aria-hidden','true');svg.setAttribute('class','daisy-center-icon');const path=document.createElementNS('http://www.w3.org/2000/svg','path');path.setAttribute('d','M8 4h11a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2ZM3 8h4M3 13h4M3 18h4M10 18c0-4 7-4 7 0M15.5 10a2 2 0 1 1-4 0 2 2 0 0 1 4 0Z');svg.append(path);caption=node('span',{class:'daisy-center-label'});toggle.append(svg,caption);}
    caption.textContent=data.label??'Контакты';caption.hidden=!caption.textContent;toggle.setAttribute('aria-label',data.label||'Контакты');
    const base=new URL('icons/',scriptUrl||location.href);
    for(const [index,item] of (data.items||[]).entries()){const href=window.CardButtons?.href(item,card.dataset.localFileUrl||'')||(card.closest('.editor')&&!item.value?'#':'');if(!href)continue;
      const a=node('a',{class:'daisy-petal',href,'aria-label':item.label||item.kind,tabindex:'-1','aria-hidden':'true'});
      a.dataset.buttonAppearance=item.appearance||'framed';a.dataset.daisyIndex=String(index);
      if(!href.startsWith('tel:')&&!href.startsWith('mailto:')){a.target='_blank';a.rel='noopener noreferrer';}
      const fallback=new URL(window.CardButtons.icon(item.kind)+'.svg',base).href;
      a.append(node('img',{src:fallback,width:24,height:24,alt:''}),node('span',{},item.label));window.ButtonIcon?.apply(a,item,fallback);window.ButtonAppearance?.apply(a,item.style||{});list.append(a);
    }
    el.hidden=!list.childElementCount;setupDaisy(el);daisies.get(el)?.set(false);
  }
  function apply(card){
    let state=states.get(card);if(!state){state=read(card);states.set(card,state);}
    const active=Boolean(Object.keys(state.layout.elements||{}).length||Object.keys(state.layout.blocks||{}).length||Object.keys(state.layout.buttons||{}).length||state.layout.containers||state.layout.carousel||state.layout.order?.length||state.layout.buttonOrder?.length||state.layout.avatarAlign);
    card.classList.toggle('layout-custom',active);
    card.dataset.fixedAvatar=String(Boolean(state.layout.avatarWidth));
    if(state.layout.avatarWidth)card.style.setProperty('--avatar-photo-width',state.layout.avatarWidth+'px');else card.style.removeProperty('--avatar-photo-width');
    card.dataset.customGeometry=String(Boolean(state.layout.containers||state.layout.order?.length||Object.keys(state.layout.blocks||{}).length));
    if(active&&card.dataset.canvasEnabled==='true'){card.dataset.previousCanvas='true';card.dataset.canvasEnabled='false';}
    else if(!active&&card.dataset.previousCanvas==='true'){card.dataset.canvasEnabled='true';delete card.dataset.previousCanvas;}
    const crop=state.layout.avatarCrop||{x:50,y:50,zoom:1};card.style.setProperty('--avatar-crop-x',crop.x+'%');card.style.setProperty('--avatar-crop-y',crop.y+'%');card.style.setProperty('--avatar-crop-zoom',String(crop.zoom));
    card.style.setProperty('--cover-position-x',(state.layout.coverPosition?.x??50)+'%');
    card.style.setProperty('--cover-position-y',(state.layout.coverPosition?.y??50)+'%');
    identify(card);
    orderBlocks(card,state);
    for(const el of identify(card))size(el,dimensions(state,keyFor(el)),el.hasAttribute('data-layout-button'));
    card.querySelectorAll('.builder-contact-buttons').forEach(grid=>grid.classList.toggle('has-icon-buttons',Boolean(grid.querySelector('[data-layout-button][data-size-shape="icon"]'))));
    positionAvatar(card,state);
    const carousel=card.querySelector('[data-card-carousel]'),settings=state.layout.carousel;
    if(carousel){carousel.dataset.customSize=String(Boolean(settings));carousel.dataset.photoAspect=settings?.aspect||'custom';if(settings){carousel.dataset.visible=String(settings.visible||1);carousel.style.setProperty('--custom-slide-height',(settings.height||220)+'px');carousel.style.setProperty('--custom-slide-fit',settings.fit||'cover');}window.CardWidgets?.refresh(card);}
    renderDaisy(card,state.daisy);
    window.CardTypography?.refresh(card);
    window.CardResponsive?.apply(card,state.layout);
    state.handles?.();
    card.dispatchEvent(new Event('card:layout-applied'));
  }
  window.CardLayout={refresh:apply,removeButton(form,index){window.CardElements?.removeButton(index);window.CardTypography?.removeButton(form,index);const card=document.querySelector('.phone-preview .contact-card'),state=states.get(card);if(!state)return;const next={};for(const [key,value]of Object.entries(state.layout.buttons||{})){const i=Number(key);if(i!==index)next[i>index?i-1:i]=value;}state.layout.buttons=next;if(state.layout.buttonOrder)state.layout.buttonOrder=state.layout.buttonOrder.filter(i=>i!==index).map(i=>i>index?i-1:i);const input=form.elements.namedItem('layout_data');if(input)input.value=JSON.stringify(state.layout);},setDaisy(card,data){const state=states.get(card)||read(card);state.daisy=data;states.set(card,state);renderDaisy(card,data);}};
  window.CardLayout.get=card=>states.get(card)?.layout||{};
  window.CardLayout.resizeButton=resizeButton;
  window.CardLayout.resizeIcon=resizeIcon;
  window.CardLayout.preserveAvatarSize=preserveAvatarSize;
  window.CardLayout.set=(card,layout)=>{if(layout.order?.length)preserveAvatarSize(card,layout);const state=states.get(card)||read(card);state.layout=layout;states.set(card,state);apply(card);};
  window.CardLayout.setEditing=(card,value,options)=>states.get(card)?.setEditing?.(value,options);
  document.querySelectorAll('.contact-card:has([data-card-layout])').forEach(apply);
  const form=document.getElementById('editor-form'),card=document.querySelector('.phone-preview .contact-card'),editor=document.querySelector('.editor');
  if(!form||!card||!form.elements.namedItem('layout_data'))return;
  const state=states.get(card)||read(card);states.set(card,state);let selected=null,editing=false,simpleEditing=false;
  const input=form.elements.namedItem('layout_data'),tools=node('div',{class:'shape-tools',role:'group','aria-label':'Форма выбранной кнопки',hidden:''});
  const persist=()=>{input.value=JSON.stringify(state.layout);input.dispatchEvent(new Event('input',{bubbles:true}));apply(card);};
  function select(el){selected=el;card.dispatchEvent(new CustomEvent('card:selection',{detail:{element:el}}));card.querySelectorAll('.size-selected').forEach(e=>e.classList.remove('size-selected'));el.classList.add('size-selected');tools.hidden=!editing||simpleEditing||!el.hasAttribute('data-layout-button');const config=dimensions(state,keyFor(el));tools.querySelectorAll('[data-shape]').forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.shape===(config.shape||'square'))));
  }
  for(const [shape,label]of [['auto','Прямоугольная кнопка'],['square','Квадратная кнопка'],['rounded','Скруглённый квадрат'],['circle','Круглая кнопка'],['icon','Размер значка']]){const button=node('button',{type:'button','data-shape':shape,'aria-label':label,title:label,'aria-pressed':'false'});button.append(node('span',{class:'shape-example shape-example-'+shape,'aria-hidden':'true'}));button.addEventListener('click',()=>{if(!selected||!editing)return;const config=dimensions(state,keyFor(selected),true);config.shape=shape;if(state.layout.containers?.contacts?.mode==='cells'){persist();select(selected);return;}config.height=shape==='auto'?56:shape==='icon'?(config.iconSize||28):0;if(shape==='auto')config.width=100;else if(shape==='icon')delete config.width;persist();select(selected);});tools.append(button);}
  const editButton=node('button',{type:'button','aria-label':'Изменить контакт',title:'Изменить контакт',class:'shape-edit'},'✎');editButton.addEventListener('click',()=>{if(selected&&editing)card.dispatchEvent(new CustomEvent('card:edit-block',{detail:{key:selected.dataset.layoutBlock,index:selected.dataset.layoutButton}}));});tools.append(editButton);
  const copy=node('button',{type:'button','aria-label':'Применить форму и размер ко всем кнопкам',title:'Применить ко всем кнопкам',class:'shape-copy'});copy.append(node('span',{'aria-hidden':'true'},'▦'));copy.addEventListener('click',()=>{if(!selected?.hasAttribute('data-layout-button')||!editing)return;const config={...dimensions(state,keyFor(selected))};state.layout.buttons={};card.querySelectorAll('[data-layout-button]').forEach(el=>state.layout.buttons[el.dataset.layoutButton]={...config});persist();});tools.append(copy);
  editor.querySelector('.preview-column')?.prepend(tools);
  const setEditing=(value,options={})=>{if(simpleEditing!==Boolean(options.simple))card.querySelectorAll('.size-handle').forEach(e=>e.remove());simpleEditing=Boolean(options.simple);if(simpleEditing)tools.hidden=true;editing=value;card.classList.toggle('size-editing',value);if(value)state.handles();else{state.cancelResize?.();selected=null;tools.hidden=true;card.querySelectorAll('.size-handle').forEach(e=>e.remove());card.querySelectorAll('[data-saved-href]').forEach(a=>{a.setAttribute('href',a.dataset.savedHref);delete a.dataset.savedHref;});card.querySelectorAll('.size-selected').forEach(e=>e.classList.remove('size-selected'));}};
  state.setEditing=setEditing;
  window.CardLayout.select=(target,el)=>{if(target===card&&editing&&el?.isConnected)select(el);};
  function beginCellResize(event,el,corner){
    event.preventDefault();event.stopPropagation();state.cancelResize?.();select(el);
    const api=window.CardResponsive,grid=el.parentElement,before=JSON.parse(JSON.stringify(state.layout));
    api.enableCells(grid,state.layout);
    // Freeze the displayed anchor and all starting positions for the whole gesture.
    const displayed=api.placements(grid,state.layout);
    for(const [id,p]of displayed){const cfg=(state.layout.buttons??={})[id]??={};cfg.cells={...p,width:cfg.cells?.width||p.width,height:cfg.cells?.height||p.height};}
    const start={...displayed.get(el.dataset.layoutButton)},savedWidth=state.layout.buttons[el.dataset.layoutButton].cells.width,metrics=api.gridMetrics(api.innerWidth(grid)),count=metrics.columns,rect=grid.getBoundingClientRect(),scale=rect.width/Math.max(1,grid.offsetWidth||rect.width),x=event.clientX,y=event.clientY;
    grid.dataset.resizeAnchor=el.dataset.layoutButton;grid.classList.add('tile-resizing');document.documentElement.classList.add('tile-resize-active');
    const badge=node('output',{class:'tile-resize-label','aria-live':'polite'});grid.append(badge);
    const preview=()=>{const p=api.placements(grid,state.layout,el.dataset.layoutButton).get(el.dataset.layoutButton);badge.textContent=p.width+' × '+p.height;badge.style.setProperty('--tile-column',start.column+1);badge.style.setProperty('--tile-row',start.row+1);};
    corner.setPointerCapture?.(event.pointerId);apply(card);preview();
    const move=e=>{if(e.pointerId!==event.pointerId)return;e.preventDefault();const cfg=state.layout.buttons[el.dataset.layoutButton],width=api.snap(api.pixels(start.width,metrics.cell,metrics.gap),(e.clientX-x)/scale,count-start.column,metrics.cell,metrics.gap);cfg.cells={...start,width:width===start.width?savedWidth:width,height:api.snap(api.pixels(start.height,metrics.cell,metrics.gap),(e.clientY-y)/scale,api.GRID.maxRows,metrics.cell,metrics.gap)};apply(card);preview();};
    const clean=()=>{state.cancelResize=null;window.removeEventListener('pointermove',move);window.removeEventListener('pointerup',finish);window.removeEventListener('pointercancel',cancel);window.removeEventListener('blur',cancel);corner.removeEventListener('lostpointercapture',cancel);document.removeEventListener('keydown',escape);delete grid.dataset.resizeAnchor;grid.classList.remove('tile-resizing');document.documentElement.classList.remove('tile-resize-active');badge.remove();if(corner.hasPointerCapture?.(event.pointerId))corner.releasePointerCapture(event.pointerId);};
    const finish=e=>{if(e.pointerId!==event.pointerId)return;api.commitCells(grid,state.layout,el.dataset.layoutButton);clean();persist();select(el);};
    const cancel=e=>{if(e?.pointerId!==undefined&&e.pointerId!==event.pointerId)return;clean();state.layout=before;apply(card);};
    const escape=e=>{if(e.key==='Escape'){e.preventDefault();cancel();}};
    state.cancelResize=cancel;window.addEventListener('pointermove',move,{passive:false});window.addEventListener('pointerup',finish);window.addEventListener('pointercancel',cancel);window.addEventListener('blur',cancel);corner.addEventListener('lostpointercapture',cancel);document.addEventListener('keydown',escape);
  }
  function handle(el,photo=false,direction='se'){
    if(el.querySelector(`:scope>.size-handle[data-resize="${direction}"]`))return;
    const corner=node('span',{class:photo?'size-handle size-photo-handle':'size-handle', 'data-resize':direction,role:'button',tabindex:'0','aria-label':photo?'Изменить размер фотографии карусели':'Изменить размер блока: '+({n:'верх',s:'низ',e:'справа',w:'слева',ne:'верхний правый угол',nw:'верхний левый угол',se:'нижний правый угол',sw:'нижний левый угол'}[direction])});el.append(corner);
    corner.addEventListener('keydown',event=>{if(!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','Enter',' '].includes(event.key))return;event.preventDefault();select(photo?el.closest('[data-layout-block="carousel"]'):el);if(['Enter',' '].includes(event.key))return;const horizontal=event.key==='ArrowLeft'||event.key==='ArrowRight';if(photo){const config=state.layout.carousel??={visible:2.5,height:220,fit:'cover'};if(horizontal)config.visible=counts[clamp(counts.indexOf(config.visible)+(event.key==='ArrowLeft'?1:-1),0,counts.length-1)];else{config.height=clamp((config.height||el.clientHeight)+(event.key==='ArrowUp'?-8:8),80,640);config.aspect='custom';}}else{const config=dimensions(state,keyFor(selected),true);if(selected.hasAttribute('data-layout-button')){const api=window.CardResponsive,grid=selected.parentElement;api.enableCells(grid,state.layout);const p=api.placements(grid,state.layout).get(selected.dataset.layoutButton),cfg=dimensions(state,keyFor(selected),true);cfg.cells={...p,width:horizontal?Math.max(1,Math.min(api.gridColumns(api.innerWidth(grid))-p.column,p.width+(event.key==='ArrowLeft'?-1:1))):cfg.cells?.width||p.width,height:Math.max(1,Math.min(api.GRID.maxRows,p.height+(!horizontal?(event.key==='ArrowUp'?-1:1):0)))};api.commitCells(grid,state.layout,selected.dataset.layoutButton);}else if(selected.hasAttribute('data-layout-button')&&config.shape==='icon'){resizeIcon(config,(config.iconSize||28)+(['ArrowLeft','ArrowUp'].includes(event.key)?-2:2));}else if(horizontal&&keyFor(selected)==='avatar'){preserveAvatarSize(card,state.layout);state.layout.avatarWidth=clamp(state.layout.avatarWidth+(event.key==='ArrowLeft'?-8:8),44,720);}else if(horizontal){const isButton=selected.hasAttribute('data-layout-button');if(isButton&&(config.shape==='icon'||config.width===25&&event.key==='ArrowLeft')){if(event.key==='ArrowLeft'){config.shape='icon';config.height=config.iconSize||28;delete config.width;}else{config.shape='square';config.height=0;config.width=25;}}else{if(selected.hasAttribute('data-layout-element')){config.widthMode='percent';config.widthPercent=clamp((config.widthPercent||config.width||100)+(event.key==='ArrowLeft'?-5:5),5,100);delete config.width;}else{const i=widths.indexOf(config.width||100);config.width=widths[clamp(i+(event.key==='ArrowLeft'?-1:1),0,5)];}}}else if(selected.hasAttribute('data-layout-button')&&config.shape==='icon'){if(event.key==='ArrowDown'){config.shape='square';config.height=0;config.width=25;}}else{const video=['video','map'].includes(keyFor(selected)),base=video?selected.querySelector('.card-embed')?.clientHeight:selected.hasAttribute('data-layout-element')?selected.querySelector('img')?.clientHeight:selected.clientHeight;config.height=clamp((config.height||base||220)+(event.key==='ArrowUp'?-8:8),keyFor(selected)==='map'?80:video?120:44,720);config.shape='auto';}}persist();select(selected);});
    corner.addEventListener('pointerdown',event=>{if(event.button!==0)return;if(el.hasAttribute('data-layout-button')){beginCellResize(event,el,corner);return;}event.preventDefault();event.stopPropagation();const target=photo?el.closest('[data-layout-block="carousel"]'):el;select(target);const rect=(keyFor(target)==='avatar'?el.querySelector('.contact-avatar:not(.avatar-photo)')||el:el).getBoundingClientRect(),parent=el.parentElement.getBoundingClientRect(),startX=event.clientX,startY=event.clientY,before=JSON.parse(JSON.stringify(state.layout)),videoPlayer=['video','map'].includes(keyFor(target))?target.querySelector('.card-embed'):null,videoOverhead=videoPlayer?rect.height-videoPlayer.getBoundingClientRect().height:target.hasAttribute('data-layout-element')?rect.height-(target.querySelector('img')?.getBoundingClientRect().height||rect.height):0,compactIcon=target.hasAttribute('data-layout-button')&&dimensions(state,keyFor(target)).shape==='icon',avatarScale=(keyFor(target)==='avatar'||target.hasAttribute('data-layout-element'))?card.getBoundingClientRect().width/Math.max(1,card.offsetWidth):1;corner.setPointerCapture?.(event.pointerId);
      const move=e=>{if(e.pointerId!==event.pointerId)return;const config=dimensions(state,keyFor(target),true),w=rect.width+(photo||direction.includes('w')?startX-e.clientX:e.clientX-startX),h=rect.height+(direction.includes('n')?startY-e.clientY:e.clientY-startY);if(target.hasAttribute('data-layout-button')){const scale=rect.width/Math.max(1,target.offsetWidth||rect.width);window.CardResponsive.resizeButton(config,w/scale,h/scale,parent.width/scale);}else if(compactIcon){const dx=e.clientX-startX,dy=e.clientY-startY,scale=rect.width/Math.max(1,target.offsetWidth||rect.width);resizeIcon(config,(rect.width+(Math.abs(dx)>Math.abs(dy)?dx:dy))/scale);}else if(photo){state.layout.carousel={visible:nearest(counts,(parent.width+10)/(Math.max(44,w)+10)),height:clamp(h,80,640),fit:state.layout.carousel?.fit||'cover',aspect:'custom'};}else{if(/[ew]/.test(direction)){if(target.hasAttribute('data-layout-button'))resizeButton(config,w,parent.width);else if(keyFor(target)==='avatar'){preserveAvatarSize(card,state.layout);state.layout.avatarWidth=clamp(w/avatarScale,44,720);}else if(target.hasAttribute('data-layout-element')){config.widthMode='percent';config.widthPercent=clamp(w/Math.max(1,parent.width)*100,5,100);delete config.width;}else config.width=nearest(widths,w/Math.max(1,parent.width)*100);}if(/[ns]/.test(direction)&&config.shape!=='icon'){config.height=clamp((h-videoOverhead)/avatarScale,keyFor(target)==='map'?80:videoPlayer?120:44,720);config.shape='auto';if(keyFor(target)==='carousel')state.layout.carousel={visible:state.layout.carousel?.visible||2.5,height:clamp(h,80,640),fit:state.layout.carousel?.fit||'cover',aspect:'custom'};}}apply(card);};
      const finish=e=>{if(e.pointerId!==event.pointerId)return;clean();persist();select(target);};
      const clean=()=>{state.cancelResize=null;window.removeEventListener('pointermove',move);window.removeEventListener('pointerup',finish);window.removeEventListener('pointercancel',cancel);};
      const cancel=()=>{clean();state.layout=before;apply(card);};state.cancelResize=cancel;
      window.addEventListener('pointermove',move);window.addEventListener('pointerup',finish);window.addEventListener('pointercancel',cancel,{once:true});
    });
  }
  function radiusHandle(el){
    if(el.querySelector(':scope>.size-radius-handle'))return;const point=node('span',{class:'size-handle size-radius-handle',role:'button',tabindex:'0','data-resize':'radius','aria-label':'Скруглить углы блока',title:'Потяните, чтобы скруглить углы'});el.append(point);
    const change=value=>{const config=dimensions(state,keyFor(el),true);config.radius=clamp(value,0,180);if(config.shape==='circle')config.shape='square';apply(card);};
    point.addEventListener('keydown',event=>{if(!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(event.key))return;event.preventDefault();select(el);change((dimensions(state,keyFor(el)).radius??14)+(['ArrowLeft','ArrowDown'].includes(event.key)?-4:4));persist();});
    point.addEventListener('pointerdown',event=>{if(event.button!==0)return;event.preventDefault();event.stopPropagation();select(el);const before=JSON.parse(JSON.stringify(state.layout)),start=event.clientX,radius=dimensions(state,keyFor(el)).radius??14;point.setPointerCapture?.(event.pointerId);
      const move=e=>{if(e.pointerId===event.pointerId)change(radius+e.clientX-start);};
      const clean=()=>{state.cancelResize=null;window.removeEventListener('pointermove',move);window.removeEventListener('pointerup',finish);window.removeEventListener('pointercancel',cancel);};
      const finish=e=>{if(e.pointerId!==event.pointerId)return;clean();persist();select(el);};const cancel=()=>{clean();state.layout=before;apply(card);};state.cancelResize=cancel;window.addEventListener('pointermove',move);window.addEventListener('pointerup',finish);window.addEventListener('pointercancel',cancel,{once:true});
    });
  }
  state.handles=()=>{if(!editing)return;for(const el of identify(card)){if(el.hidden||el.closest('[hidden]')||simpleEditing&&!el.hasAttribute('data-layout-button')&&!el.hasAttribute('data-layout-element'))continue;if(el.matches('a[href]')){el.dataset.savedHref=el.getAttribute('href');el.removeAttribute('href');}for(const direction of (el.hasAttribute('data-layout-button')?['se']:['se','nw','ne','sw','n','s','e','w']))handle(el,false,direction);if(!el.hasAttribute('data-layout-button'))radiusHandle(el);}const first=card.querySelector('[data-card-carousel] .carousel-slide');if(first&&!simpleEditing)handle(first,true);};
    card.addEventListener('click',event=>{if(!editing||simpleEditing&&!event.target.closest('.size-handle')||event.target.closest('[data-inline-edit],[data-inline-media],.block-move-grip,[data-block-disclosure-toggle]'))return;const el=event.target.closest('[data-layout-element],[data-layout-button],[data-layout-block]');if(el){if(!event.target.closest('[data-daisy-toggle]')){event.preventDefault();event.stopPropagation();}select(el);}},{capture:true});
  form.addEventListener('input',event=>{if(event.target.name==='daisy_data'){try{state.daisy=JSON.parse(event.target.value||'{}');}catch{}}apply(card);});
})();
