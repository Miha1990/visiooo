const {test}=require('node:test'),assert=require('node:assert/strict');
const grid=require('../../static/card-responsive.js');

test('moving tiles preserves both row and column in contacts and independent groups',()=>{
 const make=ids=>({clientWidth:286,offsetWidth:286,getBoundingClientRect:()=>({left:20,top:100,width:286}),querySelectorAll:()=>ids.map(id=>({dataset:{layoutButton:id}}))});
 const contacts=make(['0','1']),group=make(['2','3']),layout={buttons:Object.fromEntries(['0','1','2','3'].map((id,i)=>[id,{cells:{width:1,height:1,column:i%2,row:0}}]))};
 for(const [container,id]of [[contacts,'0'],[group,'2']]){
  const position=grid.cellPosition(container,layout,id,168,248);assert.deepEqual(position,{column:2,row:2});
  assert.equal(grid.moveCell(container,layout,id,position),true);
  assert.deepEqual(layout.buttons[id].cells,{width:1,height:1,column:2,row:2});
  assert.deepEqual(grid.placements(container,layout).get(id),layout.buttons[id].cells);
 }
 assert.deepEqual(layout.buttons['1'].cells,{width:1,height:1,column:1,row:0});
 assert.deepEqual(layout.buttons['3'].cells,{width:1,height:1,column:1,row:0});
});

test('dropping on an occupied cell preserves the dragged position and resolves collisions locally',()=>{
 const container={clientWidth:286,querySelectorAll:()=>['a','b'].map(id=>({dataset:{layoutButton:id}}))};
 const layout={buttons:{a:{cells:{width:1,height:1,column:0,row:0}},b:{cells:{width:2,height:1,column:1,row:1}},elsewhere:{cells:{width:1,height:1,column:0,row:0}}}};
 grid.moveCell(container,layout,'a',{column:1,row:1});
 assert.deepEqual(layout.buttons.a.cells,{width:1,height:1,column:1,row:1});
 assert.equal(overlap(layout.buttons.a.cells,layout.buttons.b.cells),false);
 assert.equal(layout.buttons.b.cells.width,2);assert.equal(layout.buttons.elsewhere.cells.column,0);
 const before=JSON.stringify(layout);assert.equal(grid.moveCell(container,layout,'missing',{column:1,row:0}),false);assert.equal(JSON.stringify(layout),before);
});

test('cell destinations account for preview scaling and padding and clamp large tiles to the grid',()=>{
 const previous=global.getComputedStyle;
 try{
  global.getComputedStyle=()=>({paddingLeft:'10px',paddingRight:'10px',paddingTop:'12px'});
  const container={clientWidth:306,offsetWidth:306,getBoundingClientRect:()=>({left:20,top:100,width:153}),querySelectorAll:()=>[{dataset:{layoutButton:'a'}}]};
  const layout={buttons:{a:{cells:{width:2,height:1}}}};
  assert.deepEqual(grid.cellPosition(container,layout,'a',99,180),{column:2,row:2});
  assert.deepEqual(grid.cellPosition(container,layout,'a',-100,-100),{column:0,row:0});
 }finally{if(previous)global.getComputedStyle=previous;else delete global.getComputedStyle;}
});

test('shared cell metrics and snapping use independent axes and a half-step threshold',()=>{
 assert.equal(grid.pixels(1),64);assert.equal(grid.pixels(2),138);assert.equal(grid.pixels(3),212);
 assert.equal(grid.snap(64,36),1);assert.equal(grid.snap(64,37),2);
 assert.equal(grid.snap(138 ,-36),2);assert.equal(grid.snap(138 ,-37),1);assert.equal(grid.snap(138 ,-38),1);
 for(const [x,y,w,h]of [[74,0,2,1],[0,74,1,2],[74,74,2,2],[-74,0,1,1],[0,-74,1,1]]){
  assert.deepEqual([grid.snap(64,x),grid.snap(64,y,8)],[w,h]);
 }
 assert.equal(grid.snap(64,10000,3),3);assert.equal(grid.snap(64,-10000),1);
 assert.equal(grid.gridColumns(285),4);assert.equal(grid.gridColumns(286),4);assert.equal(grid.gridColumns(20),4);
});

test('column count excludes the contact container padding',()=>{
 const previous=global.getComputedStyle;
 try{global.getComputedStyle=()=>({paddingLeft:'24px',paddingRight:'24px'});assert.equal(grid.innerWidth({clientWidth:340}),292);assert.equal(grid.gridColumns(grid.innerWidth({clientWidth:340})),4);}
 finally{if(previous)global.getComputedStyle=previous;else delete global.getComputedStyle;}
});

test('adaptive square cells fill both container edges and resizing snaps to their visible step',()=>{
 for(const width of [20,288,300,317,318,358,398,600]){
  const metrics=grid.gridMetrics(width);
  assert.equal(metrics.columns,grid.gridColumns(width));
  assert.ok(Math.abs(grid.pixels(metrics.columns,metrics.cell,metrics.gap)-width)<0.001);
  assert.ok(metrics.gap<=10);
  assert.equal(grid.snap(metrics.cell,metrics.step/2-0.01,metrics.columns,metrics.cell,metrics.gap),1);
  if(metrics.columns>1){
   assert.equal(grid.snap(metrics.cell,metrics.step/2,metrics.columns,metrics.cell,metrics.gap),2);
   assert.equal(grid.snap(grid.pixels(2,metrics.cell,metrics.gap),-metrics.step/2,metrics.columns,metrics.cell,metrics.gap),1);
  }
 }
});

const overlap=(a,b)=>a.column<b.column+b.width&&b.column<a.column+a.width&&a.row<b.row+b.height&&b.row<a.row+a.height;
test('resizing reserves the anchor and fills horizontal space before adding rows',()=>{
 const items=[{id:'a',width:2,height:2,column:1,row:0},{id:'b',width:1,height:1,column:2,row:0},{id:'c',width:2,height:1,column:1,row:1},{id:'d',width:1,height:1,column:0,row:0}];
 const snapshot=structuredClone(items),p=grid.pack(items,4,'a');
 assert.deepEqual(p.get('a'),{width:2,height:2,column:1,row:0});
 assert.deepEqual(p.get('b'),{width:1,height:1,column:3,row:0});assert.ok(p.get('c').row>=p.get('b').row);assert.equal(p.get('c').width,2);
 // The neighbour outside the growing rectangle also keeps its own size.
 assert.deepEqual(p.get('d'),{width:1,height:1,column:0,row:0});assert.deepEqual(items,snapshot);
 const values=[...p.values()];for(let i=0;i<values.length;i++)for(let j=i+1;j<values.length;j++)assert.equal(overlap(values[i],values[j]),false);
});

test('narrow containers clamp rendering only and restore the saved dimensions when widened',()=>{
 const items=[{id:'a',width:4,height:2,column:0,row:0},{id:'b',width:2,height:1,column:2,row:2}],before=JSON.stringify(items);
 for(const count of [4,3,2,1,4]){
  const p=grid.pack(items,count);assert.equal(p.get('a').width,Math.min(4,count));assert.equal(p.get('a').height,2);
  for(const item of p.values())assert.ok(item.column+item.width<=count);
  assert.equal(overlap(...p.values()),false);
 }
 assert.equal(JSON.stringify(items),before);assert.equal(grid.pack(items,4).get('a').width,4);
});

test('committing rearranged positions preserves neighbours saved widths on a narrow phone',()=>{
 const elements=['a','b','c'].map(id=>({dataset:{layoutButton:id}}));
 const container={clientWidth:236,querySelectorAll:()=>elements};
 const layout={buttons:{a:{cells:{width:4,height:2,column:0,row:0}},b:{cells:{width:4,height:1,column:0,row:2}},c:{}}};
 grid.commitCells(container,layout,'a');
 assert.equal(layout.buttons.a.cells.width,4);assert.equal(layout.buttons.b.cells.width,4);
 assert.equal(layout.buttons.c.cells.width,1);assert.equal(layout.buttons.c.cells.height,1);
 assert.equal(grid.placements(container,layout).get('a').width,4);
});

test('packing mixed sizes never overlaps or exceeds the available columns',()=>{
 for(let columns=1;columns<=6;columns++){
  const items=Array.from({length:30},(_,i)=>({id:String(i),width:1+i%4,height:1+i%3,column:i%5,row:Math.floor(i/5)}));
  for(const anchor of [null,'0','15','29']){
   const p=[...grid.pack(items,columns,anchor).values()];
   for(let i=0;i<p.length;i++){assert.ok(p[i].column+p[i].width<=columns);for(let j=i+1;j<p.length;j++)assert.equal(overlap(p[i],p[j]),false);}
  }
 }
});
