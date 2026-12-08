const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');

function fixture(count=1,{reduced=false}={}){
 let clock=0,serial=0;const timers=new Map(),listeners={},editor={dataset:{view:'preview'}};
 class Element{
  constructor(tag='img'){this.tagName=tag;this.children=[];this.attrs={};this.dataset={};this.events={};this.clientWidth=390;this.scrollLeft=0;this.hidden=false;this.style={values:{},setProperty:(k,v)=>this.style.values[k]=v};const classes=new Set();this.classList={add:k=>classes.add(k),remove:k=>classes.delete(k),contains:k=>classes.has(k)};}
  setAttribute(k,v){this.attrs[k]=v;}
  getAttribute(k){return this.attrs[k];}
  append(...children){this.children.push(...children);}
  replaceChildren(...children){this.children=children;}
  addEventListener(type,fn){this.events[type]=fn;}
  matches(){return Boolean(this.inCard);}
  closest(selector){return selector==='[data-layout-button]'&&this.contactIcon?{}:selector==='.editor'&&this.inCard?editor:selector==='[data-photo-link]'&&this.linked?{}:selector==='[hidden]'&&this.hidden?{}:selector==='.contact-card'&&this.inCard?card:null;}
  showModal(){this.open=true;}
  close(){if(!this.open)return;this.open=false;this.events.close?.();}
  scrollTo(options){this.scrollLeft=options.left;this.scrollTop=options.top||0;}
 }
 const images=Array.from({length:count},(_,i)=>{const image=new Element();image.inCard=true;image.src='/preview-'+i+'.webp';image.dataset.photoFull='/full-'+i+'.webp';image.alt='Photo '+i;image.setAttribute('src',image.src);return image;}),card={querySelectorAll:()=>images},body=new Element('body');
 let focused=0;
 const document={body,activeElement:{focus(){focused++;}},createElement:tag=>new Element(tag),querySelectorAll:()=>images,addEventListener:(type,fn)=>listeners[type]=fn};
 const window={matchMedia:()=>({matches:reduced})};
 vm.runInNewContext(fs.readFileSync(require.resolve('../../static/photo-viewer.js'),'utf8'),{document,window,Element,Math,setTimeout(fn,delay){const id=++serial;timers.set(id,{fn,time:clock+delay});return id;},clearTimeout:id=>timers.delete(id)});
 const f={images,editor,body,listeners,api:window.PhotoViewer,get dialog(){return body.children[0];},get track(){return f.dialog.children[0];},get rail(){return f.track.children[0];},get photos(){return f.rail.children.map(slide=>slide.children[0]);},get focused(){return focused;},open(i=0){window.PhotoViewer.open(images[i]);},load(i=0){f.photos[i].events.load();},advance(ms){clock+=ms;for(const [id,timer]of [...timers])if(timer.time<=clock){timers.delete(id);timer.fn();}},scroll(i){f.track.scrollLeft=i*f.track.clientWidth;f.track.events.scroll();},press(x=0,y=0){listeners.pointerdown({clientX:x,clientY:y});f.track.events.pointerdown();},click(x=0,y=0){f.dialog.events.click({detail:1,clientX:x,clientY:y});}};
 return f;
}

test('viewer keeps full-width photos free of controls and closes by tapping, not by scrolling',()=>{
 const f=fixture();f.editor.dataset.view='edit';f.open();assert.equal(f.body.children.length,0);
 f.editor.dataset.view='preview';f.open();f.load();
 assert.equal(f.dialog.open,true);assert.equal(f.photos[0].src,'/full-0.webp');assert.equal(f.photos[0].hidden,false);
 const all=node=>[node,...node.children.flatMap(all)];assert.equal(all(f.dialog).filter(node=>node.tagName==='button').length,0);
 assert.equal(all(f.dialog).filter(node=>node.tagName==='img').length,1);
 f.press(10,10);f.click(10,100);assert.equal(f.dialog.open,true);
 f.press(10,10);f.click(10,10);assert.equal(f.dialog.open,false);assert.equal(f.focused,1);
 f.open();f.photos[0].events.error();assert.equal(f.dialog.open,false);
 f.open();f.load();assert.equal(f.dialog.open,true);
});

test('native swipes move through the card without closing the viewer and retain the opened photo',()=>{
 const f=fixture(3);f.open(1);f.load(1);
 assert.equal(f.track.scrollLeft,390);assert.deepEqual(f.photos.map(p=>p.src),['/full-0.webp','/full-1.webp','/full-2.webp']);
 f.press(250,150);f.scroll(2);f.click(10,150);assert.equal(f.dialog.open,true);assert.equal(f.track.scrollLeft,780);
 f.press(10,150);f.scroll(1);f.click(250,150);assert.equal(f.dialog.open,true);assert.equal(f.track.scrollLeft,390);
 f.press(100,100);f.click(100,100);assert.equal(f.dialog.open,false);
});

test('hint waits three seconds and reveals the loaded neighbouring photo once per opening',()=>{
 const f=fixture(3);f.open();f.load(0);f.load(1);
 f.advance(2999);assert.equal(f.rail.classList.contains('is-hinting'),false);
 f.advance(1);assert.equal(f.rail.classList.contains('is-hinting'),true);assert.equal(f.rail.style.values['--photo-hint-offset'],'-24px');
 assert.equal(f.track.scrollLeft,0);assert.equal(f.dialog.open,true);
 f.rail.events.animationend();f.load(0);f.advance(6000);assert.equal(f.rail.classList.contains('is-hinting'),false);
 f.dialog.close();f.open(2);f.load(2);f.load(1);f.advance(3000);
 assert.equal(f.rail.classList.contains('is-hinting'),true);assert.equal(f.rail.style.values['--photo-hint-offset'],'24px');assert.equal(f.track.scrollLeft,780);
});

test('a late neighbour never peeks as a blank edge and stale loads cannot affect a reopened viewer',()=>{
 const f=fixture(2);f.open();f.load(0);f.advance(3000);assert.equal(f.rail.classList.contains('is-hinting'),false);
 f.load(1);assert.equal(f.rail.classList.contains('is-hinting'),true);
 const stale=f.photos[0];f.dialog.close();f.open(1);stale.events.error();stale.events.load();assert.equal(f.dialog.open,true);
 f.advance(3000);assert.equal(f.rail.classList.contains('is-hinting'),false);
});

test('interaction, closing, a single photo and reduced motion suppress the hint',()=>{
 for(const cancel of ['pointer','wheel','close']){
  const f=fixture(2);f.open();f.load(0);f.load(1);f.advance(1000);
  if(cancel==='pointer')f.press();else if(cancel==='wheel')f.track.events.wheel();else f.dialog.close();
  f.advance(5000);assert.equal(f.rail.classList.contains('is-hinting'),false);
 }
 for(const f of [fixture(),fixture(2,{reduced:true})]){f.open();f.photos.forEach((p,i)=>f.load(i));f.advance(3000);assert.equal(f.rail.classList.contains('is-hinting'),false);}
});

test('hidden and linked photos and contact icons stay out of the gallery and duplicate sources are skipped',()=>{
 const f=fixture(5);f.images[1].linked=true;f.images[2].contactIcon=true;f.images[3].hidden=true;f.images[4].dataset.photoFull=f.images[0].dataset.photoFull;
 f.open();assert.equal(f.photos.length,1);f.dialog.close();
 let intercepted=false;f.listeners.click({target:f.images[1],detail:0,preventDefault(){intercepted=true;}});assert.equal(intercepted,false);
 f.editor.dataset.view='edit';f.listeners.keydown({target:f.images[0],key:'Enter',preventDefault(){intercepted=true;}});assert.equal(intercepted,false);
});

test('keyboard navigation uses the same gallery without showing arrows or wrapping at the ends',()=>{
 const f=fixture(3);f.open();
 const key=value=>f.dialog.events.keydown({key:value,preventDefault(){},stopPropagation(){}});
 key('ArrowRight');assert.equal(f.track.scrollLeft,390);key('ArrowRight');assert.equal(f.track.scrollLeft,780);
 key('ArrowRight');assert.equal(f.track.scrollLeft,780);key('ArrowLeft');assert.equal(f.track.scrollLeft,390);assert.equal(f.dialog.open,true);
});
