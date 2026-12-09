const {test}=require('node:test'),assert=require('node:assert/strict');
const responsive=require('../../static/card-responsive.js');

test('button content follows its geometry instead of a legacy left or right icon setting',()=>{
 for(const [width,height,expected]of [[64,64,'stack'],[120,120,'stack'],[100,160,'stack'],[160,120,'stack'],[300,56,'row'],[240,80,'row'],[160,64,'row'],[80,48,'row']]){
  assert.equal(responsive.buttonContentMode({width,height}),expected,`${width} x ${height}`);
 }
 assert.equal(responsive.buttonContentMode({width:0,height:0}),'stack');
});

test('unlabelled and icon-only tiles always centre just the icon at every aspect ratio',()=>{
 for(const [width,height]of [[64,64],[320,56],[80,160]]){
  assert.equal(responsive.buttonContentMode({width,height,hasText:false}),'icon');
  assert.equal(responsive.buttonContentMode({width,height,iconOnly:true}),'icon');
  assert.equal(responsive.buttonContentMode({width,height,hasIcon:false}),'text');
 }
});

test('rendered content switches after resize and ignores empty, hidden and missing labels',()=>{
 const label={textContent:'Telegram',hidden:false},icon={offsetHeight:24},button={dataset:{iconPosition:'left'},clientWidth:100,clientHeight:100,querySelector:s=>s.includes('data-text-key')?label:icon};
 responsive.paintButtonContent(button);assert.equal(button.dataset.buttonContent,'stack');
 button.clientWidth=300;button.clientHeight=56;responsive.paintButtonContent(button);assert.equal(button.dataset.buttonContent,'row');
 label.textContent=' \n ';responsive.paintButtonContent(button);assert.equal(button.dataset.buttonContent,'icon');
 label.textContent='Telegram';label.hidden=true;responsive.paintButtonContent(button);assert.equal(button.dataset.buttonContent,'icon');
 label.hidden=false;icon.hidden=true;responsive.paintButtonContent(button);assert.equal(button.dataset.buttonContent,'text');
 icon.hidden=false;button.dataset.iconPosition='only';responsive.paintButtonContent(button);assert.equal(button.dataset.buttonContent,'icon');
});

test('content observer responds to individual button resizing and releases replaced buttons',()=>{
 const fs=require('node:fs'),vm=require('node:vm');let callback;const watched=new Set();
 const window={ResizeObserver:class{constructor(fn){callback=fn;}observe(el){watched.add(el);}unobserve(el){watched.delete(el);}}};
 vm.runInNewContext(fs.readFileSync(require.resolve('../../static/card-responsive.js'),'utf8'),{window});
 const label={textContent:'Telegram'},button={dataset:{},clientWidth:80,clientHeight:80,querySelector:s=>s.includes('data-text-key')?label:{offsetHeight:22}};
 let buttons=[button];const card={querySelectorAll:()=>buttons};
 window.CardResponsive.refreshButtonContent(card);assert.equal(button.dataset.buttonContent,'stack');assert.ok(watched.has(button));
 button.clientWidth=240;button.clientHeight=56;callback([{target:button}]);assert.equal(button.dataset.buttonContent,'row');
 buttons=[];window.CardResponsive.refreshButtonContent(card);assert.equal(watched.size,0);
});

test('four logical columns preserve authored positions across phone and desktop widths',()=>{
 const buttons=Array.from({length:8},(_,index)=>({dataset:{layoutButton:String(index)}}));
 const layout={buttons:Object.fromEntries(buttons.map((el,index)=>[String(index),{cells:{width:1,height:1,column:index%4,row:Math.floor(index/4)}}]))};
 const saved=JSON.stringify(layout),positions=[];
 for(const width of [220,286,320,390,480,768,1440]){
  const grid={clientWidth:width,querySelectorAll:()=>buttons};
  positions.push([...responsive.placements(grid,layout)]);
  assert.equal(responsive.gridColumns(width),4);
  const metrics=responsive.gridMetrics(width);assert.ok(Math.abs(metrics.cell*4+metrics.gap*3-width)<0.001);
 }
 positions.forEach(value=>assert.deepEqual(value,positions[0]));assert.equal(JSON.stringify(layout),saved);
 assert.match(responsive.buttonSize({},{}).width,/0\.25/);
});

test('four tiles fit a narrow element block and resizing keeps neighbours in the same row',()=>{
 const count=responsive.gridColumns(286);assert.equal(count,4);
 const items=Array.from({length:4},(_,i)=>({id:String(i),width:1,height:1,column:0,row:0}));
 for(const anchor of [null,'0','1','3']){
  const positions=responsive.pack(items,count,anchor);
  assert.equal(new Set([...positions.values()].map(p=>p.column)).size,4);
  assert.ok([...positions.values()].every(p=>p.row===0));
 }
});

test('cell observer ignores height-only changes caused by its own rendering',()=>{
 const fs=require('node:fs'),vm=require('node:vm');let callback;
 const window={ResizeObserver:class{constructor(fn){callback=fn;}observe(){}}};
 vm.runInNewContext(fs.readFileSync(require.resolve('../../static/card-responsive.js'),'utf8'),{window});
 let writes=0;const grid={dataset:{},clientWidth:320,style:{setProperty(){writes++;}},querySelectorAll:()=>[],querySelector:()=>null};
 const card={querySelectorAll:s=>s==='.builder-contact-buttons'?[grid]:[]};
 window.CardResponsive.apply(card,{containers:{contacts:{mode:'cells'}}});
 const initial=writes;callback();callback();assert.equal(writes,initial);
 grid.clientWidth=360;callback();assert.ok(writes>initial);
 const resized=writes;callback();assert.equal(writes,resized);
});
test('contact add control fills an existing empty cell without adding a row',()=>{
 const positions=[{column:0,row:0,width:1,height:1},{column:1,row:0,width:2,height:1},{column:0,row:1,width:4,height:1}];
 assert.deepEqual(responsive.emptyCell(positions,4),{column:3,row:0});
 assert.equal(responsive.emptyCell([{column:0,row:0,width:3,height:2}],3),null);
 assert.equal(responsive.emptyCell([],4),null);
 assert.deepEqual(responsive.emptyCell([{column:0,row:0,width:2,height:2}],3),{column:2,row:0});
});
test('three columns keep their count and grow proportionally at different screen widths',()=>{
 const settings={mode:'grid',columns:3,gap:8};
 const widths=[320,390,480,768].map(width=>responsive.cellWidth(width,settings));
 for(const [i,width]of [320,390,480,768].entries())assert.ok(Math.abs(widths[i]*3+16-width)<0.001);
 assert.ok(widths.every((width,i)=>i===0||width>widths[i-1]));
 assert.equal(responsive.columns({mode:'column',columns:3}),1);
 assert.equal(responsive.gridPlacement({widthMode:'fill'},3),'1 / -1');
 assert.equal(responsive.gridPlacement({widthMode:'fill'},3,true),'span 1');
 assert.equal(responsive.gridPlacement({span:6},3,true),'span 3');
});
test('published layout applies grid settings, element offsets and resets without fixed screen coordinates',()=>{
 const node=dataset=>({dataset,style:{values:{},setProperty(k,v){this.values[k]=String(v);},removeProperty(k){delete this.values[k];}},hasAttribute:k=>k==='data-layout-button'&&dataset.layoutButton!==undefined});
 const body=node({}),grid=node({}),button=node({layoutButton:'0'}),bio=node({layoutBlock:'bio'});
 const card={querySelector:selector=>selector==='.contact-body'?body:selector==='.builder-contact-buttons'?grid:null,querySelectorAll:selector=>selector==='.contact-body'?[body]:selector==='.builder-contact-buttons'?[grid]:selector.startsWith('[data-block-icon-bank]')?[]:[button,bio]};
 const layout={containers:{contacts:{mode:'grid',columns:3,gap:12},body:{mode:'grid',columns:2,gap:16}},blocks:{bio:{widthMode:'fill',offsetX:5,offsetY:12}},buttons:{0:{span:1}}};
 responsive.apply(card,layout);
 assert.equal(grid.dataset.responsiveLayout,'grid');assert.equal(grid.style.values['--responsive-columns'],'3');
 assert.equal(button.style.values['--element-grid-position'],'span 1');assert.equal(button.dataset.sizeShape,'square');
 assert.equal(bio.style.values['--element-grid-position'],'1 / -1');assert.equal(bio.style.values['--element-x'],'5%');
 responsive.apply(card,{});assert.equal(grid.dataset.responsiveLayout,'');assert.equal(bio.style.values['--element-x'],'0%');
});

test('resizing one tile stores its own dimensions without changing neighbours, container or glyph size',()=>{
 const layout={buttonOrder:[2,0,1],containers:{contacts:{mode:'tiles',columns:4,gap:8}},buttons:{0:{span:1,rowSpan:1,shape:'icon',iconSize:16},1:{span:2,rowSpan:2,iconSize:24}}};
 const before=JSON.stringify(layout.buttons[1]),container=JSON.stringify(layout.containers.contacts);
 responsive.resizeButton(layout.buttons[0],95,137,360);
 assert.equal(layout.buttons[0].widthMode,'fixed');assert.equal(layout.buttons[0].widthPx,95);assert.equal(layout.buttons[0].height,137);
 assert.equal(layout.buttons[0].span,undefined);assert.equal(layout.buttons[0].rowSpan,undefined);assert.equal(layout.buttons[0].iconSize,16);
 assert.equal(JSON.stringify(layout.buttons[1]),before);assert.equal(JSON.stringify(layout.containers.contacts),container);assert.deepEqual(layout.buttonOrder,[2,0,1]);
 assert.deepEqual(responsive.buttonSize(layout.buttons[0],layout.containers.contacts),{width:'95px',height:'137px',aspect:'auto',minHeight:'0px'});
 responsive.resizeButton(layout.buttons[0],0,0,360);assert.equal(layout.buttons[0].widthPx,16);assert.equal(layout.buttons[0].height,16);
 responsive.resizeButton(layout.buttons[0],10000,10000,360);assert.equal(layout.buttons[0].widthPx,360);assert.equal(layout.buttons[0].height,720);
});

test('legacy tile sizes render independently and explicit sizes override old cell settings',()=>{
 const settings={mode:'tiles',columns:4,gap:8};
 assert.equal(responsive.buttonSize({span:2,rowSpan:2},settings).height,'calc(var(--responsive-cell,64px) * 2 + 8px)');
 const own=responsive.buttonSize({span:2,rowSpan:2,widthMode:'fixed',widthPx:70,height:110},settings);
 assert.equal(own.width,'70px');assert.equal(own.height,'110px');
});

test('published contacts use independent dimensions even when a saved layout used a cell grid',()=>{
 const node=dataset=>({dataset,clientWidth:360,style:{values:{},setProperty(k,v){this.values[k]=String(v);},removeProperty(k){delete this.values[k];}},hasAttribute:k=>k==='data-layout-button'&&dataset.layoutButton!==undefined});
 const grid=node({}),button=node({layoutButton:'0',sizeShape:'icon'});
 const card={querySelector:s=>s==='.builder-contact-buttons'?grid:null,querySelectorAll:s=>s==='.contact-body'?[]:s==='.builder-contact-buttons'?[grid]:s.startsWith('[data-block-icon-bank]')?[]:[button]};
 responsive.apply(card,{containers:{contacts:{mode:'tiles',columns:4,gap:8}},buttons:{0:{widthMode:'fixed',widthPx:75,height:123,iconSize:12,shape:'icon'}}});
 assert.equal(grid.dataset.independentTiles,'true');assert.equal(grid.style.values['--responsive-cell'],'84px');
 assert.equal(button.style.values['--independent-width'],'75px');assert.equal(button.style.values['--independent-height'],'123px');
});

test('all element groups receive the same responsive grid settings as contacts',()=>{
 const grid=()=>({dataset:{},clientWidth:360,style:{values:{},setProperty(k,v){this.values[k]=String(v);},removeProperty(k){delete this.values[k];}}});
 const grids=[grid(),grid(),grid()];
 const card={querySelectorAll:s=>s==='.builder-contact-buttons'?grids:[]};
 responsive.apply(card,{containers:{contacts:{mode:'tiles',columns:4,gap:8}}});
 for(const el of grids){assert.equal(el.dataset.independentTiles,'true');assert.equal(el.style.values['--responsive-cell'],'84px');assert.equal(el.style.values['--responsive-columns'],'4');}
});

test('temporary zero or invalid grid measurements cannot leave tile packing in an endless search',()=>{
 const items=[{id:'one',width:2,height:1},{id:'two',width:2,height:1},{id:'three',width:1,height:2}];
 for(const count of [0,-5,NaN,Infinity,undefined]){
  const packed=responsive.pack(items,count);assert.equal(packed.size,3);
  for(const p of packed.values()){assert.ok(Number.isFinite(p.row));assert.equal(p.width,1);}
 }
});
