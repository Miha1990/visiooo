const {test}=require('node:test'),assert=require('node:assert/strict');
const responsive=require('../../static/card-responsive.js');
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
 const card={querySelector:selector=>selector==='.contact-body'?body:selector==='.builder-contact-buttons'?grid:null,querySelectorAll:selector=>selector.startsWith('[data-block-icon-bank]')?[]:[button,bio]};
 const layout={containers:{contacts:{mode:'grid',columns:3,gap:12},body:{mode:'grid',columns:2,gap:16}},blocks:{bio:{widthMode:'fill',offsetX:5,offsetY:12}},buttons:{0:{span:1}}};
 responsive.apply(card,layout);
 assert.equal(grid.dataset.responsiveLayout,'grid');assert.equal(grid.style.values['--responsive-columns'],'3');
 assert.equal(button.style.values['--element-grid-position'],'span 1');assert.equal(button.dataset.sizeShape,'square');
 assert.equal(bio.style.values['--element-grid-position'],'1 / -1');assert.equal(bio.style.values['--element-x'],'5%');
 responsive.apply(card,{});assert.equal(grid.dataset.responsiveLayout,'');assert.equal(bio.style.values['--element-x'],'0%');
});

test('mixed tiles use 1, 2 and 4 cells independently of glyph size and keep saved order',()=>{
 const layout={buttonOrder:[2,0,1],buttons:{0:{iconSize:16,offsetX:12,widthMode:'fixed',widthPx:20}}};
 responsive.setTileSize(layout,'0',1,1);responsive.setTileSize(layout,'1',2,1);responsive.setTileSize(layout,'2',2,2);
 assert.deepEqual(layout.buttonOrder,[2,0,1]);assert.equal(layout.containers.contacts.mode,'tiles');
 assert.equal(layout.buttons[0].iconSize,16);assert.equal(layout.buttons[0].widthPx,undefined);assert.equal(layout.buttons[0].offsetX,undefined);
 assert.deepEqual(responsive.tileSize(layout.buttons[0],layout.containers.contacts),{columns:1,rows:1});
 assert.deepEqual(responsive.tileSize(layout.buttons[1],layout.containers.contacts),{columns:2,rows:1});
 assert.deepEqual(responsive.tileSize(layout.buttons[2],layout.containers.contacts),{columns:2,rows:2});
 const config={iconSize:18},settings={mode:'tiles',columns:4,gap:8};
 for(const width of [280,360,600]){
  const cell=responsive.cellWidth(width,settings);
  responsive.resizeTile(config,settings,cell*2+8,cell*2+8,width);
  assert.equal(config.span,2);assert.equal(config.rowSpan,2);assert.equal(config.iconSize,18);
 }
 responsive.resizeTile(config,settings,0,0,360);assert.equal(config.span,1);assert.equal(config.rowSpan,1);
 responsive.resizeTile(config,settings,10000,10000,360);assert.equal(config.span,4);assert.equal(config.rowSpan,4);
 assert.deepEqual(responsive.tileSize({span:6,rowSpan:4},{mode:'tiles',columns:2}),{columns:2,rows:4});
});

test('tile renderer measures square units and reserves a full tile around small icons',()=>{
 const node=dataset=>({dataset,clientWidth:360,style:{values:{},setProperty(k,v){this.values[k]=String(v);},removeProperty(k){delete this.values[k];}},hasAttribute:k=>k==='data-layout-button'&&dataset.layoutButton!==undefined});
 const grid=node({}),button=node({layoutButton:'0',sizeShape:'icon'});
 const card={querySelector:s=>s==='.builder-contact-buttons'?grid:null,querySelectorAll:s=>s.startsWith('[data-block-icon-bank]')?[]:[button]};
 responsive.apply(card,{containers:{contacts:{mode:'tiles',columns:4,gap:8}},buttons:{0:{span:2,rowSpan:2,iconSize:12,shape:'icon',offsetX:10,offsetY:50}}});
 assert.equal(grid.style.values['--responsive-cell'],'84px');assert.equal(button.style.values['--element-grid-position'],'span 2');
 assert.equal(button.style.values['--element-grid-rows'],'span 2');assert.equal(button.style.values['--element-x'],'0%');assert.equal(button.style.values['--element-y'],'0px');
});
