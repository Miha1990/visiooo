const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const drag=require('../../static/card-editor-drag.js');
const rect=(top,height=100,left=0,width=300)=>({top,bottom:top+height,left,right:left+width,width,height});

test('block insertion places documents after the carousel and moves existing blocks without duplicates',()=>{
 assert.deepEqual(drag.insertOrder(['identity','carousel','video'],'document','carousel',true),['identity','carousel','document','video']);
 assert.deepEqual(drag.insertOrder(['document','carousel','video'],'document','carousel',true),['carousel','document','video']);
 assert.deepEqual(drag.insertOrder(['carousel','video'],'map','carousel',false),['map','carousel','video']);
 assert.deepEqual(drag.insertOrder(['carousel','video'],'carousel','carousel',true),['carousel','video']);
 assert.deepEqual(drag.insertOrder(['carousel','video'],'document','missing'),['carousel','video','document']);
 assert.deepEqual(drag.insertOrder([0,1,2],3,0),[0,3,1,2]);
});

test('a bottom block can be dropped before the first block and into gaps',()=>{
 const entries=[{element:'first',rect:rect(150)},{element:'second',rect:rect(300)}];
 assert.deepEqual(drag.destination(entries,150,80),{element:'first',after:false});
 assert.deepEqual(drag.destination(entries,150,270),{element:'first',after:true});
 assert.deepEqual(drag.destination(entries,150,600),{element:'second',after:true});
 assert.equal(drag.destination([],0,0),null);
});

test('contacts can move across rows and edge scrolling continues while held still',()=>{
 const entries=[{element:'left',rect:rect(100,80,0,80)},{element:'right',rect:rect(100,80,90,80)}];
 assert.deepEqual(drag.destination(entries,130,90,true),{element:'right',after:false});
 assert.deepEqual(drag.destination(entries,160,150,true),{element:'right',after:true});
 assert.ok(drag.scrollSpeed(75,70,700)<0);
 assert.ok(drag.scrollSpeed(690,70,700)>0);
 assert.equal(drag.scrollSpeed(350,70,700),0);
});

test('the add-contact tile fills the remaining space in a row',()=>{
 assert.equal(drag.contactGap([6,3]),3);
 assert.equal(drag.contactGap([6,6,4]),8);
 assert.equal(drag.contactGap([6,6]),6);
 assert.equal(drag.contactGap([1,1,1],4),1);
});

test('free contact spaces are detected in every row, including before wrapped buttons',()=>{
 const entries=[{element:'first',rect:rect(100,80,0,140)},{element:'second',rect:rect(200,80,0,210)}];
 const spaces=drag.contactSpaces(entries,{left:0,right:300},40);
 assert.equal(spaces.length,2);
 assert.deepEqual(spaces.map(s=>[s.element,s.after,s.rect.left,s.rect.right]),[['first',true,148,300],['second',true,218,300]]);
 const drop=drag.destination(entries,155,140,true,spaces);
 assert.equal(drop.element,'first');assert.equal(drop.after,true);assert.equal(drop.space,spaces[0]);
});

test('empty space wins near the row edge instead of pushing an occupied contact',()=>{
 const entries=[{element:'contact',rect:rect(100,80,0,140)}],spaces=drag.contactSpaces(entries,{left:0,right:300},28);
 assert.equal(drag.destination(entries,144,140,true,spaces).space,spaces[0]);
 assert.equal(drag.destination(entries,60,140,true,spaces).space,undefined);
 assert.equal(drag.contactSpaces(entries,{left:0,right:160},28).length,0);
});

test('only gaps wide enough for the dragged icon are offered and empty rows are safe',()=>{
 const entries=[{element:'a',rect:rect(100,60,0,28)},{element:'b',rect:rect(100,60,72,28)}];
 const spaces=drag.contactSpaces(entries,{left:0,right:140},28);
 assert.deepEqual(spaces.map(s=>[s.element,s.after,s.rect.left]),[['b',false,36],['b',true,108]]);
 assert.equal(drag.contactSpaces([],{left:0,right:300},28).length,0);
});

function fixture(contacts=false,keys=['identity','bio','video']){
 class Element{
  constructor(attrs={}){this.attrs={};this.dataset={};this.children=[];this.events={};this.style={values:{},setProperty(key,value){this.values[key]=value;},removeProperty(key){delete this.values[key];},getPropertyValue(key){return this.values[key]||'';},getPropertyPriority(){return '';}};this.hidden=false;this.isConnected=true;this.rect=rect(0);const classes=new Set();this.classList={add:v=>classes.add(v),remove:v=>classes.delete(v),contains:v=>classes.has(v),toggle(v,on){if(on)classes.add(v);else classes.delete(v);}};for(const [key,value]of Object.entries(attrs))this.setAttribute(key,value);}
  setAttribute(key,value){this.attrs[key]=value;if(key.startsWith('data-'))this.dataset[key.slice(5).replace(/-([a-z])/g,(_,c)=>c.toUpperCase())]=value;if(key==='class')value.split(' ').forEach(v=>this.classList.add(v));}
  hasAttribute(key){return key in this.attrs;}
  removeAttribute(key){delete this.attrs[key];if(key.startsWith('data-'))delete this.dataset[key.slice(5).replace(/-([a-z])/g,(_,c)=>c.toUpperCase())];}
  cloneNode(){const el=new Element(this.attrs);el.rect={...this.rect};return el;}
  get nextSibling(){const siblings=this.parentElement?.children||[];return siblings[siblings.indexOf(this)+1]||null;}
  insertBefore(el,before){el.remove();el.parentElement=this;const index=before?this.children.indexOf(before):-1;if(index<0)this.children.push(el);else this.children.splice(index,0,el);}
  append(...children){for(const child of children){child.parentElement=this;this.children.push(child);}}
  replaceChildren(...children){this.children=[];this.append(...children);}
  prepend(...children){this.append(...children);}
  addEventListener(key,fn){(this.events[key]??=[]).push(fn);}
  fire(key,event={}){for(const fn of this.events[key]||[])fn(event);}
  dispatchEvent(event){this.fire(event.type,event);}
  remove(){if(this.parentElement)this.parentElement.children=this.parentElement.children.filter(el=>el!==this);}
  getBoundingClientRect(){return this.rect;}
  closest(selector){if(selector.includes('data-element-id')&&this.dataset.elementId)return this;if(selector.includes('data-slide-id')&&this.dataset.slideId)return this;if(selector==='[hidden]')return this.hidden?this:this.parentElement?.closest(selector)||null;if(selector.includes('data-layout-button')&&this.hasAttribute('data-layout-button'))return this;if(selector.includes('data-layout-block')&&this.dataset.layoutBlock)return this;if(selector.includes('block-move-grip')&&this.classList.contains('block-move-grip'))return this;return this.parentElement?.closest(selector)||null;}
  querySelector(selector){if(selector===':scope>.block-move-grip')return this.children.find(el=>el.classList.contains('block-move-grip'))||null;if(selector===':scope>.inline-edit-block')return this.children.find(el=>el.classList.contains('inline-edit-block'))||null;return null;}
  querySelectorAll(selector){return selector==='button'?this.children.filter(el=>el.tagName==='button'):[];}
 }
 const body=new Element(),editor=new Element(),form=new Element(),card=new Element(),preview=new Element();card.parentElement=body;card.rect=rect(0,1800);
 editor.dataset.view='edit';
 const blocks=keys.map((key,i)=>{const el=new Element({'data-layout-block':key});el.rect=rect(150+i*300,200);card.append(el);return el;});
 const buttons=Array.from({length:contacts===true?1:Number(contacts)||0},(_,index)=>new Element({'data-layout-button':String(index)}));for(const [index,button]of buttons.entries()){button.rect=rect(150,28,index*40,28);card.append(button);}
 const fields={layout_data:{value:'{}',dispatchEvent(){}},map_address:{value:''},daisy_data:{value:'{}'},button_items:{value:'[]'}};
 form.elements={namedItem:key=>fields[key]};
 const originalQuery=card.querySelector.bind(card);
 card.querySelector=selector=>{if(selector==='.carousel-slide'&&keys.includes('carousel'))return {};if(selector.startsWith('[data-layout-block='))return blocks.find(el=>el.dataset.layoutBlock===selector.match(/"([\w-]+)"/)[1])||null;if(selector.startsWith('[data-layout-button='))return buttons.find(el=>el.dataset.layoutButton===selector.match(/"(\d+)"/)[1])||null;return originalQuery(selector);};
 card.querySelectorAll=selector=>selector==='.carousel-slide'?(keys.includes('carousel')?[{hidden:false}]:[]):selector.includes('[data-layout-block')?[...blocks,...buttons]:selector===':scope>[data-layout-button]'?card.children.filter(el=>el.hasAttribute('data-layout-button')):selector.includes('.inline-remove-block')?blocks.flatMap(el=>el.children.filter(c=>c.classList.contains('inline-edit-block')||c.classList.contains('inline-remove-block')||c.classList.contains('block-move-grip'))):[];
 editor.querySelector=selector=>selector==='.phone-preview'?preview:null;preview.querySelector=()=>card;
 const config={},selected=[];let editingOptions;let frame,timer,scroll=0;
 const window={CardEditorDrag:drag,CardBuilder:{isRemoved:()=>false},CardVideos:{fromForm:()=>[{url:'video'}]},CardLayout:{get:()=>config,refresh(){},setEditing(card,value,options){editingOptions={value,...options};},select(card,el){selected.push(el);},set(c,next){Object.assign(config,next);}},scrollY:200,scrollBy({top}){scroll+=top;this.scrollY+=top;},events:{},addEventListener(key,fn){(this.events[key]??=[]).push(fn);}};
 const document={body,getElementById:()=>form,querySelector:()=>editor,createElement(tag){const el=new Element();el.tagName=tag;return el;}};
 const event=target=>({target,button:0,pointerId:1,pointerType:'mouse',clientX:150,clientY:800,cancelable:true,preventDefault(){},stopPropagation(){}});
 vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../../static/card-inline.js'),'utf8'),{window,document,innerHeight:900,navigator:{},getComputedStyle:()=>({overflowY:'visible'}),MutationObserver:class{observe(){}},Event:class{constructor(type){this.type=type;}},setTimeout:fn=>(timer=fn,1),clearTimeout(){},requestAnimationFrame:fn=>(frame=fn,1),cancelAnimationFrame(){}});
 return {editor,form,card,blocks,buttons,selected,get editingOptions(){return editingOptions;},fields,config,event,window,hold:()=>timer(),runFrame:()=>frame(),get scroll(){return scroll;},fire(key,event){for(const fn of window.events[key]||[])fn(event);}};
}

test('adding a block inserts after the selection captured before opening the chooser',()=>{
 const f=fixture();
 f.card.fire('card:selection',{detail:{element:f.blocks[0]}});f.form.fire('card:begin-insert');
 // Opening a new editor must not replace the anchor captured by Add block.
 f.card.fire('card:selection',{detail:{element:f.blocks[2]}});
 f.form.fire('card:insert-block',{detail:{key:'text-a1234567'}});
 assert.deepEqual(JSON.parse(f.fields.layout_data.value).order,['identity','text-a1234567','bio','video']);
});

test('reusing a block after itself keeps it in order and missing selections append safely',()=>{
 const f=fixture();f.card.fire('card:selection',{detail:{element:f.blocks[1]}});f.form.fire('card:begin-insert');
 f.form.fire('card:insert-block',{detail:{key:'bio'}});
 assert.deepEqual(JSON.parse(f.fields.layout_data.value).order,['identity','bio','video']);
 const g=fixture();g.form.fire('card:begin-insert');g.form.fire('card:insert-block',{detail:{key:'map'}});
 assert.deepEqual(JSON.parse(g.fields.layout_data.value).order,['identity','bio','video','map']);
});

test('a contact selection anchors block insertion to the contact group and new buttons to its selected contact',()=>{
 const f=fixture(2,['identity','contacts','bio']);
 f.card.fire('card:selection',{detail:{element:f.buttons[0]}});f.form.fire('card:begin-insert');
 f.form.fire('card:insert-block',{detail:{key:'carousel'}});
 assert.deepEqual(JSON.parse(f.fields.layout_data.value).order,['identity','contacts','carousel','bio']);
 // Seed existing button count, then add a contact after the first one (index 0).
 f.form.fire('input',{target:{name:'button_items',value:'[{},{}]'}});
 f.form.fire('card:begin-insert');f.form.fire('input',{target:{name:'button_items',value:'[{},{},{}]'}});
 assert.deepEqual(JSON.parse(f.fields.layout_data.value).buttonOrder,[0,2,1]);
});

test('simple mode drags a newly added bottom block to the top and persists its order',()=>{
 const f=fixture();assert.equal(f.editor.dataset.editMode,'simple');
 const down=f.event(f.blocks[2]);f.card.fire('pointerdown',down);
 f.fire('pointermove',{...down,clientY:80});
 f.runFrame();assert.ok(f.scroll<0);
 // Keeping the pointer still continues scrolling on the next animation frame.
 const before=f.scroll;f.runFrame();assert.ok(f.scroll<before);
 f.fire('pointerup',{...down,clientY:80});
 assert.deepEqual(Array.from(f.config.order),['video','identity','bio']);
 assert.deepEqual(JSON.parse(f.fields.layout_data.value).order,['video','identity','bio']);
});

test('a document block can be dragged immediately below a photo carousel',()=>{
 const f=fixture(false,['document','carousel','video']),down={...f.event(f.blocks[0]),clientY:200};
 f.card.fire('pointerdown',down);f.fire('pointermove',{...down,clientY:640});f.fire('pointerup',{...down,clientY:640});
 assert.deepEqual(JSON.parse(f.fields.layout_data.value).order,['carousel','document','video']);
 const g=fixture(false,['document','carousel','video']),touch={identifier:2,clientX:150,clientY:200},event={...g.event(g.blocks[0]),touches:[touch]};
 g.card.fire('touchstart',event);g.hold();g.fire('touchmove',{...event,touches:[{...touch,clientY:640}]});g.fire('touchend',{...event,changedTouches:[{...touch,clientY:640}]});
 assert.deepEqual(JSON.parse(g.fields.layout_data.value).order,['carousel','document','video']);
});

test('all blocks stay free of six-dot drag handles',()=>{
 const f=fixture();
 for(const block of f.blocks)assert.equal(block.querySelector(':scope>.block-move-grip'),null);
});

test('blocks remain movable with Alt and arrow keys without an extra drag icon',()=>{
 const f=fixture(),block=f.blocks[2];
 block.fire('keydown',{target:block,altKey:true,key:'ArrowUp',preventDefault(){}});
 assert.deepEqual(Array.from(f.config.order),['identity','video','bio']);
});

test('holding a block on touch moves it while a regular swipe keeps scrolling',()=>{
 const f=fixture(),touch={identifier:2,clientX:150,clientY:800};
 const event={...f.event(f.blocks[2]),touches:[touch]};
 f.card.fire('touchstart',event);f.hold();
 f.fire('touchmove',{...event,touches:[{...touch,clientY:90}]});
 f.fire('touchend',{...event,changedTouches:[touch]});
 assert.deepEqual(Array.from(f.config.order),['video','identity','bio']);
 const g=fixture(),swipe={...g.event(g.blocks[2]),touches:[touch]};
 g.card.fire('touchstart',swipe);
 g.fire('touchmove',{...swipe,touches:[{...touch,clientY:750}]});
 g.fire('touchend',{...swipe,changedTouches:[touch]});
 assert.equal(g.config.order,undefined);
});

test('contact icons have no overlay symbols and a long press selects them in simple mode',()=>{
 const f=fixture(true),icon=f.buttons[0];
 assert.equal(icon.querySelector(':scope>.block-move-grip'),null);
 assert.equal(icon.querySelector(':scope>.inline-edit-block'),null);
 assert.equal(f.editingOptions.value,true);assert.equal(f.editingOptions.simple,true);
 const touch={identifier:2,clientX:14,clientY:164},event={...f.event(icon),touches:[touch]};
 f.card.fire('touchstart',event);f.hold();
 assert.equal(f.selected.at(-1),icon);
 f.fire('touchend',{...event,changedTouches:[touch]});
 assert.equal(f.selected.at(-1),icon);
});

test('dragging previews the insertion slot before release and only then persists order',()=>{
 const f=fixture(3),icon=f.buttons[2],down={...f.event(icon),clientX:94,clientY:164};
 f.card.fire('pointerdown',down);f.fire('pointermove',{...down,clientX:4});
 const slot=f.card.children.find(el=>el.classList.contains('contact-insert-placeholder'));
 assert.ok(slot);assert.equal(f.card.children.indexOf(slot)+1,f.card.children.indexOf(f.buttons[0]));
 assert.equal(icon.style.values.position,'absolute');assert.equal(f.config.buttonOrder,undefined);
 assert.equal(f.fields.layout_data.value,'{}');
 // Once the pointer enters the new slot, keep it stable even as neighbours move.
 slot.rect=rect(150,28,0,28);f.runFrame();
 f.fire('pointerup',{...down,clientX:4});
 assert.deepEqual(Array.from(f.config.buttonOrder),[2,0,1]);
 assert.equal(f.card.children.includes(slot),false);assert.equal(icon.style.values.position,undefined);
});

test('cancelling a live insertion restores the original flow without saving',()=>{
 const f=fixture(3),icon=f.buttons[2],down={...f.event(icon),clientX:94,clientY:164};
 f.card.fire('pointerdown',down);f.fire('pointermove',{...down,clientX:4});
 assert.ok(f.card.children.some(el=>el.classList.contains('contact-insert-placeholder')));
 f.fire('pointercancel',down);
 assert.equal(f.card.children.some(el=>el.classList.contains('contact-insert-placeholder')),false);
 assert.equal(icon.style.values.position,undefined);assert.equal(f.config.buttonOrder,undefined);
 assert.deepEqual(f.card.children.filter(el=>el.hasAttribute('data-layout-button')).map(el=>el.dataset.layoutButton),['0','1','2']);
});

function fileFixture(){
 const f=fixture(2,['identity','contacts','carousel','video']),group=f.blocks[1];
 group.rect=rect(450,100);for(const b of f.buttons)group.append(b);
 const query=f.card.querySelectorAll;f.card.querySelectorAll=selector=>selector.includes('[data-layout-block')?f.blocks:query(selector);
 group.querySelectorAll=selector=>selector===':scope>[data-layout-button]'?f.buttons:[];
 f.window.CardBuilder.getButton=()=>({kind:'file'});
 const calls=[];
 f.window.CardBuilder.detachFileButton=(index,options)=>{
  calls.push({index,options});const el=new group.constructor({'data-layout-block':'text-12345678'});el.rect=rect(1100);f.card.append(el);f.blocks.push(el);f.buttons[index].remove();return 'text-12345678';
 };
 return Object.assign(f,{calls});
}

function cellFixture(grouped){
 const f=fixture(3,['identity',grouped?'text-12345678':'contacts','video']),grid=f.blocks[1];
 grid.rect=rect(450,222,0,286);grid.clientWidth=286;grid.offsetWidth=286;grid.dataset.cellGrid='true';
 for(const [i,el]of f.buttons.entries()){
  el.remove();grid.append(el);el.rect=rect(450,64,i*74,64);
  if(grouped)el.setAttribute('data-element-id','item-'+i);
 }
 grid.querySelectorAll=selector=>selector===':scope>[data-layout-button]'?grid.children.filter(el=>el.hasAttribute('data-layout-button')):[];
 f.window.CardResponsive=require('../../static/card-responsive.js');
 f.config.containers={contacts:{mode:'cells'}};
 f.config.buttons=Object.fromEntries(f.buttons.map((el,i)=>[i,{cells:{width:1,height:1,column:i,row:0}}]));
 f.window.CardElements={transfer(){throw Error('same-grid moves must not transfer ownership');}};
 return Object.assign(f,{grid});
}

test('contacts and moved elements share row and column dragging with mouse and touch',()=>{
 for(const grouped of [false,true])for(const touch of [false,true]){
  const f=cellFixture(grouped),icon=f.buttons[0],start={identifier:2,clientX:32,clientY:482},end={...start,clientX:180,clientY:630},down={...f.event(icon),...start,touches:[start]};
  const before=JSON.stringify(f.config);
  if(touch){f.card.fire('touchstart',down);f.hold();f.fire('touchmove',{...down,touches:[end]});}
  else{f.card.fire('pointerdown',down);f.fire('pointermove',{...down,...end});}
  assert.equal(JSON.stringify(f.config),before,'preview must not save a move');
  const placeholder=f.grid.children.find(el=>el.classList.contains('contact-insert-placeholder'));
  assert.equal(placeholder.style.values['--tile-column'],'3');assert.equal(placeholder.style.values['--tile-row'],'3');
  assert.ok(f.grid.children.some(el=>el.classList.contains('contact-grid-extension')));
  // Release inside the preview slot must still commit the move.
  placeholder.rect=rect(598,64,148,64);
  if(touch)f.fire('touchend',{...down,changedTouches:[end]});else f.fire('pointerup',{...down,...end});
  const saved=JSON.parse(f.fields.layout_data.value);
  assert.deepEqual(saved.buttons['0'].cells,{width:1,height:1,column:2,row:2});
  assert.deepEqual(saved.buttons['1'].cells,{width:1,height:1,column:1,row:0});
  assert.equal(f.selected.at(-1),icon);assert.equal(f.card.classList.contains('block-dragging'),false);
  assert.equal(f.grid.children.some(el=>el.classList.contains('contact-insert-placeholder')||el.classList.contains('contact-grid-extension')),false);
 }
});

test('cancelling a cell move or moving back to the original cell works in every group',()=>{
 for(const grouped of [false,true])for(const cancel of [false,true]){
  const f=cellFixture(grouped),icon=f.buttons[0],down={...f.event(icon),clientX:32,clientY:482},before=JSON.stringify(f.config);
  f.card.fire('pointerdown',down);f.fire('pointermove',{...down,clientX:180,clientY:630});
  if(cancel)f.fire('pointercancel',down);
  else{f.fire('pointermove',down);f.fire('pointerup',down);}
  assert.equal(JSON.stringify(f.config),before);
  assert.equal(f.grid.children.some(el=>el.classList.contains('contact-grid-extension')),false);
 }
});

test('dragging a PDF out of contacts previews a block destination and detaches only on release',()=>{
 const f=fileFixture(),down={...f.event(f.buttons[0]),clientX:14,clientY:164};
 f.card.fire('pointerdown',down);f.fire('pointermove',{...down,clientY:960});
 assert.equal(f.calls.length,0);assert.ok(f.blocks[2].classList.contains('block-drop-target'));
 f.fire('pointerup',down);
 assert.equal(f.calls.length,1);assert.equal(f.calls[0].index,0);assert.equal(f.calls[0].options.openEditor,false);
 assert.deepEqual(JSON.parse(f.fields.layout_data.value).order,['identity','contacts','carousel','text-12345678','video']);
});

test('a held PDF can leave contacts on touch, while cancellation keeps the PDF in contacts',()=>{
 const f=fileFixture(),touch={identifier:2,clientX:14,clientY:164},event={...f.event(f.buttons[0]),touches:[touch]};
 f.card.fire('touchstart',event);f.hold();f.fire('touchmove',{...event,touches:[{...touch,clientY:80}]});
 f.fire('touchend',{...event,changedTouches:[touch]});
 assert.equal(f.calls.length,1);assert.equal(JSON.parse(f.fields.layout_data.value).order[0],'text-12345678');
 const g=fileFixture(),down={...g.event(g.buttons[0]),clientX:14,clientY:164};
 g.card.fire('pointerdown',down);g.fire('pointermove',{...down,clientY:960});g.fire('pointercancel',down);
 assert.equal(g.calls.length,0);assert.equal(g.buttons[0].parentElement,g.blocks[1]);
});

test('phone, email, social and website tiles can leave contacts just like PDF files',()=>{
 for(const kind of ['phone','email','telegram','instagram','whatsapp','website','link']){
  const f=fileFixture();f.window.CardBuilder.getButton=()=>({kind});
  const down={...f.event(f.buttons[0]),clientX:14,clientY:164};
  f.card.fire('pointerdown',down);f.fire('pointermove',{...down,clientY:960});f.fire('pointerup',down);
  assert.equal(f.calls.length,1,kind);assert.equal(JSON.parse(f.fields.layout_data.value).order[3],'text-12345678');
 }
});

test('PDF, image and link elements drag between groups, reorder within a group and cancel safely',()=>{
 for(const kind of ['pdf','image','link','button','photo']){
  const f=fileFixture(),source=f.blocks[1],dest=f.blocks[2],item=new source.constructor({'data-element-id':'item-11111111'}),neighbour=new source.constructor({'data-element-id':'item-22222222'});
  source.rect=rect(450,200);dest.rect=rect(750,200);item.rect=rect(460,60);neighbour.rect=rect(540,60);
  source.append(item,neighbour);source.querySelectorAll=()=>[item,neighbour];dest.querySelectorAll=()=>[];
  f.window.CardTextBlocks={get:()=>[{id:'contacts',type:'elements',items:[{id:item.dataset.elementId,kind}]},{id:'carousel',type:'elements',items:[]}]};
  // Use real dynamic group IDs in production; the fixture uses these existing block names.
  const calls=[];f.window.CardElements={transfer:(...args)=>{calls.push(args);return 'carousel';}};
  const down={...f.event(item),clientY:480};f.card.fire('pointerdown',down);f.fire('pointermove',{...down,clientY:820});
  assert.equal(calls.length,0);f.fire('pointerup',down);assert.equal(calls[0][0],item.dataset.elementId,kind);assert.equal(calls[0][1],'carousel',kind);
  calls.length=0;f.card.fire('pointerdown',down);f.fire('pointermove',{...down,clientY:580});f.fire('pointerup',down);
  assert.equal(calls[0][2].targetItem,neighbour.dataset.elementId);assert.equal(calls[0][2].after,true);
  calls.length=0;f.card.fire('pointerdown',down);f.fire('pointermove',{...down,clientY:820});f.fire('pointercancel',down);assert.equal(calls.length,0);
 }
});

test('a photo can be dragged from the carousel into a standalone block with mouse or touch',()=>{
 for(const touch of [false,true]){
  const f=fileFixture(),carousel=f.blocks[2],slide=new carousel.constructor({'data-slide-id':'12345678-1234-1234-1234-123456789012'});
  carousel.rect=rect(750,200);slide.rect=rect(760,160);carousel.append(slide);carousel.querySelectorAll=()=>[slide];
  const calls=[];f.window.CardElements={transfer:(...args)=>{calls.push(args);const el=new carousel.constructor({'data-layout-block':'text-12345678'});el.rect=rect(1100);f.card.append(el);f.blocks.push(el);return 'text-12345678';}};
  const point={identifier:2,clientX:150,clientY:800},down={...f.event(slide),clientY:800,touches:[point]};
  if(touch){f.card.fire('touchstart',down);f.hold();f.fire('touchmove',{...down,touches:[{...point,clientY:80}]});f.fire('touchend',{...down,changedTouches:[point]});}
  else{f.card.fire('pointerdown',down);f.fire('pointermove',{...down,clientY:80});f.fire('pointerup',down);}
  assert.equal(calls.length,1);assert.equal(calls[0][1],'new');assert.equal(calls[0][2].photoId,slide.dataset.slideId);assert.equal(JSON.parse(f.fields.layout_data.value).order[0],'text-12345678');
 }
});

test('a detached tile and a failed final hit test always release drag state and keep mode switching available',()=>{
 for(const detach of [false,true]){
  const f=fileFixture(),icon=f.buttons[0],down={...f.event(icon),clientX:14,clientY:164};
  f.card.fire('pointerdown',down);f.fire('pointermove',{...down,clientY:260});
  assert.ok(f.card.classList.contains('block-dragging'));
  if(detach)icon.isConnected=false;else f.buttons[1].getBoundingClientRect=()=>{throw Error('repainted tile');};
  assert.doesNotThrow(()=>f.fire('pointerup',down));
  assert.equal(f.card.classList.contains('block-dragging'),false);assert.equal(icon.classList.contains('block-moving'),false);
  assert.doesNotThrow(()=>f.fire('blur'));assert.equal(f.calls.length,0);
  const all=node=>[node,...(node.children||[]).flatMap(all)],advanced=all(f.form).find(node=>node.dataset?.editMode==='advanced');advanced.fire('click');assert.equal(f.editor.dataset.editMode,'advanced');
 }
});
test('grid insertion placeholders keep the tile dimensions and input refreshes wait for the drag to finish',()=>{
 const f=fileFixture(),icon=f.buttons[0],down={...f.event(icon),clientX:14,clientY:164};
 f.card.fire('pointerdown',down);f.fire('pointermove',{...down,clientY:260});
 const placeholder=f.blocks[1].children.find(el=>el.classList.contains('contact-insert-placeholder'));
 assert.equal(placeholder.style.values.width,'28px');assert.equal(placeholder.style.values.height,'28px');
 let refreshes=0;f.window.CardLayout.refresh=()=>refreshes++;
 f.form.fire('input',{target:{name:'layout_data'}});assert.equal(refreshes,0);
 f.fire('pointercancel',down);assert.ok(refreshes>0);assert.equal(f.card.classList.contains('block-dragging'),false);
});
