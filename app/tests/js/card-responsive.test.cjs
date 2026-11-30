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
