const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
test('photos open only outside editing, retain their source and intrinsic size, and support fitting',()=>{
 class Element {
  constructor(tag='img'){this.tagName=tag;this.children=[];this.attrs={};this.dataset={};this.events={};this.style={setProperty:(key,value)=>this.attrs[key]=value};}
  setAttribute(key,value){this.attrs[key]=value;}
  getAttribute(key){return this.attrs[key];}
  removeAttribute(key){delete this.attrs[key];}
  append(...children){this.children.push(...children);}
  addEventListener(type,fn){this.events[type]=fn;}
  matches(){return this.tagName==='img';}
  closest(selector){return selector==='[data-layout-button]'&&this.contactIcon?{}:selector==='.editor'?editor:selector==='[data-photo-link]'&&this.linked?{}:null;}
  querySelector(){return this.children.find(el=>el.attrs.class==='photo-viewer-scroll');}
  showModal(){this.open=true;}
  close(){this.open=false;}
 }
 const editor={dataset:{view:'edit'}},image=new Element(),body=new Element('body'),listeners={};
 image.setAttribute('src','/private/full.webp');image.src='/private/full.webp';image.alt='Photo';
 const document={body,activeElement:null,createElement:tag=>new Element(tag),querySelectorAll:()=>[image],addEventListener:(type,fn)=>listeners[type]=fn};
 const window={};vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../../static/photo-viewer.js'),'utf8'),{document,window,Element,Math});
 window.PhotoViewer.open(image);assert.equal(body.children.length,0);
 editor.dataset.view='preview';window.PhotoViewer.open(image);
 const dialog=body.children[0],head=dialog.children[0],picture=dialog.children[1].children[0];
 assert(dialog.open);assert.equal(picture.src,image.src);assert.equal(dialog.dataset.fit,'false');
 picture.naturalWidth=4000;picture.naturalHeight=3000;picture.events.load();
 assert.equal(head.children[0].textContent,'4000 × 3000 px');assert.equal(dialog.attrs['--photo-width'],'4000px');
 head.children[1].events.click();assert.equal(dialog.dataset.fit,'true');assert.equal(head.children[1].attrs['aria-pressed'],'true');
 head.children[2].events.click();assert.equal(dialog.open,false);
 image.dataset.photoFull='/private/original.webp';image.src='/private/preview.webp';window.PhotoViewer.open(image);
 assert.equal(picture.src,'/private/original.webp');assert.equal(dialog.dataset.loading,'true');assert.equal(picture.hidden,true);
 picture.events.error();assert.equal(dialog.dataset.loading,'false');assert.equal(head.children[3].hidden,false);assert.equal(picture.hidden,true);
 head.children[3].events.click();assert.equal(picture.src,'/private/original.webp');assert.equal(dialog.dataset.loading,'true');
 picture.events.load();assert.equal(picture.hidden,false);assert.equal(head.children[3].hidden,true);dialog.close();
 listeners.pointerdown({clientX:0,clientY:0});let intercepted=false;
 listeners.click({target:image,detail:1,clientX:90,clientY:0,preventDefault:()=>intercepted=true});
 assert.equal(intercepted,false);assert.equal(dialog.open,false);
 editor.dataset.view='edit';listeners.keydown({target:image,key:'Enter',preventDefault:()=>intercepted=true});assert.equal(intercepted,false);
 editor.dataset.view='preview';image.linked=true;intercepted=false;
 listeners.click({target:image,detail:0,preventDefault:()=>intercepted=true,stopImmediatePropagation(){}});
 assert.equal(intercepted,false);assert.equal(dialog.open,false);
 image.linked=false;image.contactIcon=true;listeners.click({target:image,detail:0,preventDefault:()=>intercepted=true,stopImmediatePropagation(){}});
 assert.equal(intercepted,false);assert.equal(dialog.open,false);
});
