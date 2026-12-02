/* Responsive constraints are shared by the editor and published cards. */
(function(root,factory){const api=factory(root);if(typeof module==='object')module.exports=api;else root.CardResponsive=api;})(typeof window==='object'?window:globalThis,function(root){
 const banks=new WeakMap(),tileObservers=new WeakMap(),tileSettings=new WeakMap();
 function columns(settings={}){return settings.mode==='column'?1:Math.max(1,Math.min(6,settings.columns||(settings.mode==='tiles'?4:3)));}
 function cellWidth(width,settings){return Math.max(0,(width-(columns(settings)-1)*(settings.gap??8))/columns(settings));}
 function gridPlacement(config,count,button=false){return !button&&config.widthMode==='fill'?'1 / -1':'span '+Math.max(1,Math.min(count,config.span||1));}
 function tileSize(config={},settings={}){return {columns:Math.max(1,Math.min(columns(settings),config.span||1)),rows:Math.max(1,Math.min(4,config.rowSpan||1))};}
 function setTileSize(layout,index,width,height){
  layout.containers??={};const previous=layout.containers.contacts||{};
  layout.containers.contacts={...previous,mode:'tiles',columns:Math.max(width,previous.columns||4),gap:previous.gap??8};
  const config=(layout.buttons??={})[index]??={};Object.assign(config,{span:width,rowSpan:height,shape:width===1&&height===1?'icon':'auto'});
  for(const key of ['width','height','widthMode','widthPx','widthPercent','offsetX','offsetY'])delete config[key];
  return layout;
 }
 function resizeTile(config,settings,width,height,parentWidth){
  const gap=settings.gap??8,step=cellWidth(parentWidth,settings)+gap;
  config.span=Math.max(1,Math.min(columns(settings),Math.round((width+gap)/Math.max(1,step))));
  config.rowSpan=Math.max(1,Math.min(4,Math.round((height+gap)/Math.max(1,step))));
 }
 function measureTiles(el){const config=tileSettings.get(el);if(config?.mode!=='tiles')return;const width=el.clientWidth||el.getBoundingClientRect?.().width||0;if(width)el.style.setProperty('--responsive-cell',cellWidth(width,config)+'px');}
 function bank(card){if(!banks.has(card)){const map=new Map();card.querySelectorAll('[data-block-icon-bank]>[data-icon-for]').forEach(el=>map.set(el.dataset.iconFor,el.cloneNode(true)));banks.set(card,map);}return banks.get(card);}
 function paintIcon(card,role,template){
  const el=card.querySelector(`[data-layout-block="${role}"]`);if(!el||el.querySelector(':scope>.block-panel-icon'))return;
  el.querySelector(':scope>.design-block-icon')?.setAttribute('hidden','');
  const icon=template.cloneNode(true);if(icon.dataset.iconPosition==='bottom')el.append(icon);else el.prepend(icon);
 }
 function setBlockIcon(card,role,config,fallback){
  const wrapper=document.createElement('span');wrapper.className='block-panel-icon';wrapper.dataset.iconFor=role;wrapper.dataset.iconPosition=config.position||'top';wrapper.style.setProperty('--configured-icon-gap',(config.gap??8)+'px');
  const icon=root.ButtonIcon?.create({kind:role,value:'',icon:config},fallback);if(icon)wrapper.append(icon);
  const el=card.querySelector(`[data-layout-block="${role}"]`);el?.querySelector(':scope>.block-panel-icon')?.remove();bank(card).set(role,wrapper);paintIcon(card,role,wrapper);
 }
 function apply(card,layout){
  for(const [key,selector]of [['body','.contact-body'],['contacts','.builder-contact-buttons']]){
   const el=card.querySelector(selector);if(!el)continue;const config=layout.containers?.[key];
   el.dataset.responsiveLayout=config?.mode||'';
   if(config){el.style.setProperty('--responsive-columns',columns(config));el.style.setProperty('--responsive-gap',(config.gap??(key==='body'?12:8))+'px');el.style.setProperty('--responsive-align',config.align||'stretch');}
   if(key==='contacts'){tileSettings.set(el,config);measureTiles(el);if(config?.mode==='tiles'&&root.ResizeObserver&&!tileObservers.has(el)){const observer=new root.ResizeObserver(()=>measureTiles(el));observer.observe(el);tileObservers.set(el,observer);}}
  }
  card.querySelectorAll('[data-layout-block],[data-layout-button]').forEach(el=>{
   const button=el.hasAttribute('data-layout-button'),key=button?el.dataset.layoutButton:el.dataset.layoutBlock,config=(button?layout.buttons:layout.blocks)?.[key]||{};
   if(!button&&key!=='save'&&key!=='primary')root.ButtonAppearance?.apply(el,config.style||{});
   el.dataset.responsiveWidth=config.widthMode||'';el.style.setProperty('--element-x',(config.offsetX||0)+'%');el.style.setProperty('--element-y',(config.offsetY||0)+'px');
   el.dataset.responsiveBackground=String(Boolean(config.backgroundColor));if(config.backgroundColor)el.style.setProperty('--element-background',config.backgroundColor);else el.style.removeProperty('--element-background');
   if(config.widthMode==='fixed')el.style.setProperty('--element-width',(config.widthPx||120)+'px');
   else if(config.widthMode==='fill')el.style.setProperty('--element-width','100%');
   else if(config.widthMode==='percent')el.style.setProperty('--element-width',`calc((100% + 12px)*${(config.widthPercent||100)/100} - 12px)`);
   const container=layout.containers?.[button?'contacts':'body'];if(container)el.style.setProperty('--element-grid-position',gridPlacement(config,columns(container),button));
   if(button&&container?.mode==='tiles'){const tile=tileSize(config,container);el.style.setProperty('--element-grid-position','span '+tile.columns);el.style.setProperty('--element-grid-rows','span '+tile.rows);el.style.setProperty('--element-x','0%');el.style.setProperty('--element-y','0px');}
   if(button&&container&&!config.shape)el.dataset.sizeShape='square';
   if(!button&&key==='avatar'&&config.widthMode&&config.widthMode!=='fixed')card.dataset.fixedAvatar='false';
  });
  for(const [role,template]of bank(card))paintIcon(card,role,template);
 }
 return {apply,columns,cellWidth,gridPlacement,tileSize,setTileSize,resizeTile,setBlockIcon};
});
