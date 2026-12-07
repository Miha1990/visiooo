const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
test('photos open across the screen without controls and close on tap without interrupting scrolling',()=>{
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
 const dialog=body.children[0],viewport=dialog.children[0],picture=viewport.children[0];
 assert(dialog.open);assert.equal(picture.src,image.src);
 assert.equal(dialog.children.length,1);assert.equal(viewport.children.length,1);assert.equal(picture.tagName,'img');
 picture.naturalWidth=4000;picture.naturalHeight=3000;picture.events.load();
 assert.equal(picture.hidden,false);assert.equal(dialog.attrs['--photo-width'],undefined);
 listeners.pointerdown({clientX:10,clientY:10});dialog.events.click({target:picture,detail:1,clientX:10,clientY:100});assert.equal(dialog.open,true);
 listeners.pointerdown({clientX:10,clientY:10});dialog.events.click({target:picture,detail:1,clientX:10,clientY:10});assert.equal(dialog.open,false);
 image.dataset.photoFull='/private/original.webp';image.src='/private/preview.webp';window.PhotoViewer.open(image);
 assert.equal(picture.src,'/private/original.webp');assert.equal(dialog.dataset.loading,'true');assert.equal(picture.hidden,true);
 picture.events.error();assert.equal(dialog.dataset.loading,'false');assert.equal(dialog.open,false);assert.equal(picture.hidden,true);
 window.PhotoViewer.open(image);assert.equal(picture.src,'/private/original.webp');assert.equal(dialog.dataset.loading,'true');
 picture.events.load();assert.equal(picture.hidden,false);dialog.close();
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
