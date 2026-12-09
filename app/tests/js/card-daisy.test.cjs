const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
class Element {
  constructor(tag='div',attrs={}){this.tag=tag;this.attrs={...attrs};this.children=[];this.dataset={};this.handlers={};this.clientWidth=320;this.style={setProperty(){}};}
  setAttribute(k,v){this.attrs[k]=String(v);}
  getAttribute(k){return this.attrs[k];}
  append(...children){this.children.push(...children);}
  replaceChildren(...children){this.children=[...children];}
  get childElementCount(){return this.children.length;}
  addEventListener(type,fn){this.handlers[type]=fn;}
  querySelector(selector){return this.querySelectorAll(selector)[0]||null;}
  querySelectorAll(selector){const match=el=>selector.startsWith('.')?(el.attrs.class||'').split(' ').includes(selector.slice(1)):selector.startsWith('[')?Object.hasOwn(el.attrs,selector.slice(1,-1)):el.tag===selector;return this.children.flatMap(el=>[...(match(el)?[el]:[]),...el.querySelectorAll(selector)]);}
}
function fixture(globals={}){
  const card=new Element(),daisy=new Element('section',{'data-daisy':''}),toggle=new Element('button',{'data-daisy-toggle':''}),petals=new Element('div',{class:'daisy-petals'});daisy.append(toggle,petals);card.append(daisy);
  const document={currentScript:{src:'https://visiooo.ru/static/card-layout.abc123.js'},createElement:tag=>new Element(tag),createElementNS:(_,tag)=>new Element(tag),querySelectorAll:()=>[],querySelector:()=>null,getElementById:()=>null,addEventListener(){}};
  const window={CardButtons:require('../../static/card-buttons.js')};vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../../static/card-layout.js'),'utf8'),{window,document,URL,location:{href:'https://visiooo.ru/c/mike'},Event,...globals});
  return {card,daisy,toggle,petals,layout:window.CardLayout};
}

test('moving a sized photo freezes its own dimensions rather than its header row',()=>{
 const {layout}=fixture(),config={blocks:{avatar:{width:33,height:120,radius:18}}};
 const photo={offsetWidth:137,offsetHeight:120,getBoundingClientRect:()=>({width:109.6,height:96})};
 const card={offsetWidth:400,getBoundingClientRect:()=>({width:320}),querySelector:()=>photo};
 layout.preserveAvatarSize(card,config);
 assert.equal(config.avatarWidth,137);assert.equal(config.blocks.avatar.height,120);
 assert.equal(config.blocks.avatar.radius,18);
 // A new parent or another drag must never overwrite the chosen size.
 photo.offsetWidth=360;photo.offsetHeight=220;
 layout.preserveAvatarSize(card,config);
 assert.equal(config.avatarWidth,137);assert.equal(config.blocks.avatar.height,120);
 assert.equal(JSON.parse(JSON.stringify(config)).avatarWidth,137);
});

test('photo alignment remains stable across scaled previews, repeated renders and parent resizing',()=>{
 for(const scale of [1,.75,.5])for(const overlap of [false,true])for(const align of ['left','center','right']){
  let resize;const observed=new Set(),{layout}=fixture({getComputedStyle:()=>({paddingLeft:'20px',paddingRight:'20px'}),ResizeObserver:class{constructor(fn){resize=fn;}observe(el){observed.add(el);}}});
  const props=new Map(),style={setProperty:(key,value)=>props.set(key,value),getPropertyValue:key=>props.get(key)||'',removeProperty:key=>props.delete(key)},classes=new Set();let width=400;
  const body={getBoundingClientRect:()=>({left:0,width:width*scale})},cover={dataset:{layoutBlock:'cover'},getBoundingClientRect:body.getBoundingClientRect};
  const photo={getBoundingClientRect:()=>({left:(40+(parseFloat(props.get('--avatar-offset-x'))||0))*scale,width:100*scale,height:100*scale})};
  const avatar={dataset:{},style,parentElement:body,previousElementSibling:overlap?cover:null,querySelector:()=>photo,classList:{toggle(){}}};
  const card={dataset:{},style,offsetWidth:400,getBoundingClientRect:()=>({width:400*scale}),querySelectorAll:()=>[],querySelector:s=>s==='.contact-body>[data-layout-block="avatar"]'||s==='[data-layout-block="avatar"]'?avatar:null,classList:{toggle(key,value){if(value)classes.add(key);else classes.delete(key);},contains:key=>classes.has(key)},dispatchEvent(){}};
  layout.set(card,{avatarAlign:align,avatarOverlap:50,avatarX:{left:0,center:50,right:100}[align]});
  const check=()=>{const padding=overlap?0:20,expected=(padding+(width-2*padding-100)*{left:0,center:.5,right:1}[align])*scale;assert.ok(Math.abs(photo.getBoundingClientRect().left-expected)<.01,`${scale}, ${align}, overlap ${overlap}`);};
  for(let i=0;i<5;i++){layout.refresh(card);check();}
  if(overlap)assert.equal(props.get('--avatar-overlap'),'50px');
  assert.ok(observed.has(body));width=320;resize();check();
 }
});

test('photo capture handles scaled previews and skips hidden photos',()=>{
 const {layout}=fixture(),config={},photo={getBoundingClientRect:()=>({width:60,height:50})};
 const card={offsetWidth:400,getBoundingClientRect:()=>({width:200}),querySelector:()=>photo};
 layout.preserveAvatarSize(card,config);
 assert.equal(config.avatarWidth,120);assert.equal(config.blocks.avatar.height,100);
 photo.getBoundingClientRect=()=>({width:0,height:0});
 const hidden={};layout.preserveAvatarSize(card,hidden);assert.deepEqual(hidden,{});
});
test('daisy logos resolve from the fingerprinted static script, not the public card URL',()=>{
  const {card,petals,layout}=fixture();layout.setDaisy(card,{label:'Написать',items:[{kind:'telegram',label:'Telegram',value:'https://t.me/mike'},{kind:'vk',label:'VK',value:'https://vk.com/mike'}]});
  assert.deepEqual(petals.children.map(el=>el.querySelector('img').attrs.src),['https://visiooo.ru/static/icons/telegram.svg','https://visiooo.ru/static/icons/vk.svg']);
  assert.equal(petals.children[0].attrs.href,'https://t.me/mike');
});
test('center keeps its contact icon when the caption changes and opens the social buttons',()=>{
  const {card,daisy,toggle,petals,layout}=fixture(),items=[{kind:'email',label:'Почта',value:'test@example.test'}];
  layout.setDaisy(card,{label:'Контакты',items});layout.setDaisy(card,{label:'Связаться',items});
  assert.equal(toggle.querySelectorAll('.daisy-center-icon').length,1);assert.equal(toggle.querySelector('.daisy-center-label').textContent,'Связаться');
  toggle.handlers.click();assert.equal(daisy.dataset.open,'true');assert.equal(toggle.attrs['aria-expanded'],'true');assert.equal(petals.children[0].tabIndex,0);
  toggle.handlers.click();assert.equal(daisy.dataset.open,'false');assert.equal(petals.children[0].tabIndex,-1);
});
test('empty daisy caption keeps only the icon and an accessible name',()=>{
  const {card,toggle,petals,layout}=fixture();
  layout.setDaisy(card,{label:'',items:[{kind:'email',label:'',value:'test@example.test'}]});
  assert.equal(toggle.querySelector('.daisy-center-label').textContent,'');
  assert.equal(toggle.querySelector('.daisy-center-label').hidden,true);
  assert.equal(toggle.querySelectorAll('.daisy-center-icon').length,1);
  assert.ok(toggle.attrs['aria-label']);assert.ok(petals.children[0].attrs['aria-label']);
});
test('frameless daisy logos retain their appearance and action after rendering',()=>{
  const {card,petals,layout}=fixture();
  layout.setDaisy(card,{label:'Контакты',items:[{kind:'telegram',label:'Написать',value:'https://t.me/person',appearance:'plain'}]});
  assert.equal(petals.children[0].dataset.buttonAppearance,'plain');
  assert.equal(petals.children[0].attrs.href,'https://t.me/person');
  assert.equal(petals.children[0].attrs['aria-label'],'Написать');
});
test('a button can shrink to its icon and grow back without retaining a large minimum height',()=>{
  const {layout}=fixture(),size={width:50,height:160,shape:'auto'};
  layout.resizeButton(size,28,320);
  assert.equal(size.shape,'icon');assert.equal(size.height,28);assert.equal(size.width,undefined);
  layout.resizeButton(size,110,320);
  assert.equal(size.shape,'square');assert.equal(size.width,33);assert.equal(size.height,0);
  layout.resizeButton(size,42,320);assert.equal(size.shape,'icon');
  assert.equal(size.iconSize,42);
  layout.resizeButton(size,16,320);assert.equal(size.iconSize,16);assert.equal(size.height,16);
  layout.resizeButton(size,-10,320);assert.equal(size.iconSize,16);
});

test('resizing a compact icon preserves its shape and clamps size to 12–48 px',()=>{
 const {layout}=fixture(),size={shape:'icon',iconSize:22,height:22,width:50};
 layout.resizeIcon(size,36);assert.equal(size.shape,'icon');assert.equal(size.iconSize,36);assert.equal(size.height,36);assert.equal(size.width,undefined);
 layout.resizeIcon(size,5);assert.equal(size.iconSize,12);assert.equal(size.shape,'icon');
 layout.resizeIcon(size,200);assert.equal(size.iconSize,48);assert.equal(size.height,48);assert.equal(size.shape,'icon');
});
