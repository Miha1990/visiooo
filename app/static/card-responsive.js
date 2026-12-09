/* Responsive constraints are shared by the editor and published cards. */
(function(root,factory){const api=factory(root);if(typeof module==='object')module.exports=api;else root.CardResponsive=api;})(typeof window==='object'?window:globalThis,function(root){
 const banks=new WeakMap(),tileObservers=new WeakMap(),tileSettings=new WeakMap(),contentObservers=new WeakMap();
 const GRID=Object.freeze({cell:64,gap:10,maxColumns:16,maxRows:8});
 const integer=(value,min,max)=>Math.max(min,Math.min(max,Math.round(Number.isFinite(Number(value))?Number(value):min)));
 const pixels=(count,cell=GRID.cell,gap=GRID.gap)=>count*cell+(count-1)*gap;
 function innerWidth(el){const style=root.getComputedStyle?.(el);return Math.max(0,el.clientWidth-(parseFloat(style?.paddingLeft)||0)-(parseFloat(style?.paddingRight)||0));}
 // Four logical columns preserve the authored arrangement at every viewport width.
 const gridColumns=width=>4;
 function gridMetrics(width){const columns=gridColumns(width),gap=Math.min(GRID.gap,Math.max(0,width)/(columns*2-1)),cell=Math.max(0,(width-(columns-1)*gap)/columns);return {columns,cell,gap,step:cell+gap};}
 const snap=(size,delta=0,max=GRID.maxColumns,cell=GRID.cell,gap=GRID.gap)=>integer(Math.floor((size+gap)/(cell+gap)+0.5)+Math.sign(delta)*Math.floor(Math.abs(delta)/(cell+gap)+0.5),1,max);
 function pack(items,count,anchor=null){
  count=integer(count,1,GRID.maxColumns);
  const occupied=new Set(),result=new Map();let bottom=0;
  const free=p=>{for(let y=p.row;y<p.row+p.height;y++)for(let x=p.column;x<p.column+p.width;x++)if(occupied.has(x+','+y))return false;return true;};
  const reserve=(id,p)=>{result.set(id,p);bottom=Math.max(bottom,p.row+p.height);for(let y=p.row;y<p.row+p.height;y++)for(let x=p.column;x<p.column+p.width;x++)occupied.add(x+','+y);};
  const fit=item=>({width:integer(item.width||1,1,count),height:integer(item.height||1,1,GRID.maxRows),column:integer(item.column||0,0,count-integer(item.width||1,1,count)),row:integer(item.row||0,0,240)});
  if(anchor){const item=items.find(item=>item.id===anchor);if(item)reserve(item.id,fit(item));}
  let displacedRow=0;
  for(const item of items){if(result.has(item.id))continue;const p=fit(item);if(!free(p)){let row=Math.max(p.row,displacedRow),found=false,end=Math.max(row,bottom);for(;!found&&row<=end;row++)for(let offset=0;offset<=count-p.width;offset++){const column=(p.column+offset)%(count-p.width+1),candidate={...p,column,row};if(free(candidate)){Object.assign(p,candidate);found=true;break;}}displacedRow=p.row;}reserve(item.id,p);}
  return result;
 }
 function contactElements(grid){return [...grid.querySelectorAll(':scope>[data-layout-button]')];}
 function emptyCell(positions,count){
  const rows=Math.max(0,...positions.map(p=>p.row+p.height));
  for(let row=0;row<rows;row++)for(let column=0;column<count;column++)if(!positions.some(p=>column>=p.column&&column<p.column+p.width&&row>=p.row&&row<p.row+p.height))return {column,row};
  return null;
 }
 function placements(grid,layout,anchor=null){const count=gridColumns(innerWidth(grid));return pack(contactElements(grid).map(el=>({id:el.dataset.layoutButton,...layout.buttons?.[el.dataset.layoutButton]?.cells})),count,anchor);}
 function enableCells(grid,layout){
  if(layout.containers?.contacts?.mode==='cells')return;
  const bounds=grid.getBoundingClientRect(),scale=bounds.width/Math.max(1,grid.offsetWidth||bounds.width),metrics=gridMetrics(innerWidth(grid));
  for(const el of contactElements(grid)){const r=el.getBoundingClientRect(),cfg=(layout.buttons??={})[el.dataset.layoutButton]??={};cfg.cells={width:snap(r.width/scale,0,GRID.maxColumns,metrics.cell,metrics.gap),height:snap(r.height/scale,0,GRID.maxRows,metrics.cell,metrics.gap),column:Math.max(0,Math.round((r.left-bounds.left)/scale/metrics.step)),row:Math.max(0,Math.round((r.top-bounds.top)/scale/metrics.step))};}
  ((layout.containers??={}).contacts??={}).mode='cells';
  commitCells(grid,layout);
 }
 function commitCells(grid,layout,anchor=null){for(const [id,p]of placements(grid,layout,anchor)){const cfg=(layout.buttons??={})[id]??={};cfg.cells={...p,width:cfg.cells?.width||p.width,height:cfg.cells?.height||p.height};}}
 function cellPosition(grid,layout,id,left,top){
  const p=placements(grid,layout).get(String(id));if(!p)return null;
  const bounds=grid.getBoundingClientRect(),scale=bounds.width/Math.max(1,grid.offsetWidth||bounds.width),metrics=gridMetrics(innerWidth(grid)),style=root.getComputedStyle?.(grid);
  return {column:integer((left-bounds.left)/scale/metrics.step-(parseFloat(style?.paddingLeft)||0)/metrics.step,0,metrics.columns-p.width),row:integer((top-bounds.top)/scale/metrics.step-(parseFloat(style?.paddingTop)||0)/metrics.step,0,240)};
 }
 function moveCell(grid,layout,id,position){
  id=String(id);if(!placements(grid,layout).has(id))return false;
  // Save the displayed positions before reserving the dragged tile's destination.
  commitCells(grid,layout);const cfg=layout.buttons[id],count=gridColumns(innerWidth(grid));
  cfg.cells={...cfg.cells,column:integer(position.column,0,count-Math.min(count,cfg.cells.width)),row:integer(position.row,0,240)};
  commitCells(grid,layout,id);return true;
 }
 function renderCells(grid,layout){
  const enabled=layout.containers?.contacts?.mode==='cells';grid.dataset.cellGrid=String(enabled);if(!enabled)return;
  const metrics=gridMetrics(innerWidth(grid)),positions=placements(grid,layout,grid.dataset.resizeAnchor||null);
  grid.style.setProperty('--tile-columns',metrics.columns);grid.style.setProperty('--tile-cell',metrics.cell+'px');grid.style.setProperty('--tile-gap',metrics.gap+'px');
  for(const el of contactElements(grid)){const p=positions.get(el.dataset.layoutButton),cfg=layout.buttons?.[el.dataset.layoutButton]||{};el.dataset.cellWidth=p.width;el.dataset.cellHeight=p.height;el.style.setProperty('--tile-column',p.column+1);el.style.setProperty('--tile-row',p.row+1);el.style.setProperty('--tile-width',p.width);el.style.setProperty('--tile-height',p.height);const shape=cfg.shape||'square';el.style.setProperty('--tile-radius',shape==='circle'?(p.width===1||p.height===1?'999px':'24px'):shape==='square'?'0px':(cfg.radius??14)+'px');}
  const add=grid.querySelector?.(':scope>[data-empty-contact]');if(add){const free=emptyCell([...positions.values()],metrics.columns);add.hidden=!free;if(free){add.style.setProperty('--add-cell-column',free.column+1);add.style.setProperty('--add-cell-row',free.row+1);}}
 }
 function columns(settings={}){return settings.mode==='column'?1:Math.max(1,Math.min(6,settings.columns||(settings.mode==='tiles'?4:3)));}
 function cellWidth(width,settings){return Math.max(0,(width-(columns(settings)-1)*(settings.gap??8))/columns(settings));}
 function gridPlacement(config,count,button=false){return !button&&config.widthMode==='fill'?'1 / -1':'span '+Math.max(1,Math.min(count,config.span||1));}
 function tileSize(config={},settings={}){return {columns:Math.max(1,Math.min(columns(settings),config.span||1)),rows:Math.max(1,Math.min(4,config.rowSpan||1))};}
 function resizeButton(config,width,height,parentWidth){
  config.widthMode='fixed';config.widthPx=Math.round(Math.max(16,Math.min(1200,parentWidth||1200,width)));
  config.height=Math.round(Math.max(16,Math.min(720,height)));config.shape=config.shape==='icon'?'icon':'auto';
  for(const key of ['span','rowSpan','width','widthPercent'])delete config[key];
 }
 function buttonSize(config={},settings={},index=0){
  const legacy=settings.mode==='tiles'||settings.mode==='grid',gap=settings.gap??8;
  const fraction=percent=>`calc((100% + ${gap}px) * ${percent/100} - ${gap}px)`;
  let width;
  if(config.widthMode==='fixed')width=(config.widthPx||120)+'px';
  else if(config.widthMode==='fill')width='100%';
  else if(config.widthMode==='percent')width=fraction(config.widthPercent||100);
  else if(config.width)width=fraction(config.width);
  else if(legacy)width=fraction(tileSize(config,settings).columns/columns(settings)*100);
  else if(config.shape==='icon')width=(config.iconSize||28)+'px';
  else width=fraction(settings.mode==='column'?100:25);
  let height=config.height?config.height+'px':null;
  if(!height&&settings.mode==='tiles'&&!config.widthMode){const rows=tileSize(config,settings).rows;height=`calc(var(--responsive-cell,64px) * ${rows} + ${gap*(rows-1)}px)`;}
  else if(!height&&config.shape==='icon')height=(config.iconSize||28)+'px';
  return {width,height:height||'auto',aspect:height||config.shape==='auto'?'auto':'1',minHeight:height||config.shape==='icon'?'0px':'44px'};
 }
 // Saved icon positions used to force every tile into a row, even empty tiles.
 // Use the rendered box so resizing and scaled editor previews share one layout.
 function buttonContentMode({width,height,hasIcon=true,hasText=true,iconOnly=false,iconHeight=22,lineHeight=16,gap=8,padding=16}){
  if(!hasText||iconOnly)return 'icon';
  if(!hasIcon)return 'text';
  if(!(width>0&&height>0))return 'stack';
  const fitsStack=height>=iconHeight+lineHeight+gap+padding;
  return width>=height*1.6||(!fitsStack&&width>height*1.15)?'row':'stack';
 }
 function paintButtonContent(button){
  if(!button.querySelector)return;
  const edge=Math.min(button.clientWidth||100,button.clientHeight||100),padding=Math.max(6,Math.min(12,edge*.08)).toFixed(2)+'px';
  if(button.style?.getPropertyValue('--button-content-padding')!==padding)button.style?.setProperty('--button-content-padding',padding);
  const label=button.querySelector(':scope>[data-text-key],:scope>span:not(.size-handle):not(.block-move-grip)'),icon=button.querySelector(':scope>.button-icon,:scope>img,:scope>svg');
  const style=root.getComputedStyle?.(button),textStyle=label&&root.getComputedStyle?.(label),iconStyle=icon&&root.getComputedStyle?.(icon);
  const mode=buttonContentMode({width:button.clientWidth,height:button.clientHeight,hasText:Boolean(label&&!label.hidden&&label.textContent.trim()),hasIcon:Boolean(icon&&!icon.hidden&&iconStyle?.display!=='none'),iconOnly:button.dataset.iconPosition==='only'||button.dataset.sizeShape==='icon'||button.dataset.buttonAppearance==='plain',iconHeight:icon?.offsetHeight||22,lineHeight:parseFloat(textStyle?.lineHeight)||parseFloat(textStyle?.fontSize)*1.3||16,gap:parseFloat(style?.gap)||8,padding:(parseFloat(style?.paddingTop)||0)+(parseFloat(style?.paddingBottom)||0)});
  if(button.dataset.buttonContent!==mode)button.dataset.buttonContent=mode;
 }
 function refreshButtonContent(card){
  const buttons=[...card.querySelectorAll('.builder-contact-buttons>[data-layout-button]')].filter(button=>button.querySelector);
  for(const button of buttons)paintButtonContent(button);
  if(!root.ResizeObserver)return;
  let state=contentObservers.get(card);
  if(!state&&!buttons.length)return;
  if(!state){state={buttons:new Set(),observer:new root.ResizeObserver(entries=>{for(const entry of entries)paintButtonContent(entry.target);})};contentObservers.set(card,state);}
  const current=new Set(buttons);
  for(const button of state.buttons)if(!current.has(button))state.observer.unobserve(button);
  for(const button of current)if(!state.buttons.has(button))state.observer.observe(button);
  state.buttons=current;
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
   for(const el of card.querySelectorAll(selector)){const config=layout.containers?.[key];
   el.dataset.responsiveLayout=config?.mode||'';
   if(config){el.style.setProperty('--responsive-columns',columns(config));el.style.setProperty('--responsive-gap',(config.gap??(key==='body'?12:8))+'px');el.style.setProperty('--responsive-align',config.align||'stretch');}
   if(key==='contacts'){el.dataset.independentTiles='true';tileSettings.set(el,config);measureTiles(el);}
   }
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
   if(button){const size=buttonSize(config,container||{},Number(key));for(const [name,value]of Object.entries(size))el.style.setProperty('--independent-'+name,value);}
   if(button&&container&&!config.shape)el.dataset.sizeShape='square';
   if(!button&&key==='avatar'&&config.widthMode&&config.widthMode!=='fixed')card.dataset.fixedAvatar='false';
  });
  for(const contacts of card.querySelectorAll('.builder-contact-buttons')){measureTiles(contacts);renderCells(contacts,layout);tileSettings.set(contacts,{...tileSettings.get(contacts),layout});if(root.ResizeObserver&&!tileObservers.has(contacts)){let width=innerWidth(contacts);const observer=new root.ResizeObserver(()=>{const next=innerWidth(contacts);if(next===width)return;width=next;const settings=tileSettings.get(contacts);measureTiles(contacts);if(settings?.layout)renderCells(contacts,settings.layout);});observer.observe(contacts);tileObservers.set(contacts,observer);}}
  for(const [role,template]of bank(card))paintIcon(card,role,template);
  refreshButtonContent(card);
 }
 return {apply,columns,cellWidth,gridPlacement,tileSize,buttonSize,buttonContentMode,paintButtonContent,refreshButtonContent,resizeButton,setBlockIcon,GRID,pixels,innerWidth,gridColumns,gridMetrics,snap,pack,placements,enableCells,commitCells,cellPosition,moveCell,emptyCell,refreshCells:renderCells};
});
