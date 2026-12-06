const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
function node(){return {dataset:{},style:{values:{},setProperty(key,value){this.values[key]=value;}},events:{},attrs:{},hidden:false,tabIndex:0,
 addEventListener(name,fn){this.events[name]=fn;},removeEventListener(name,fn){if(this.events[name]===fn)delete this.events[name];},
 setAttribute(key,value){this.attrs[key]=value;},removeAttribute(key){delete this.attrs[key];},focus(){this.focused=true;},contains(target){return target===this;},
 classList:{values:new Set(),toggle(key,value){if(value)this.values.add(key);else this.values.delete(key);}}};}
function setup({autoplay=true,reduced=false,radial=false,peek=false}={}){
 const card=node();card.clientWidth=360;card.dataset={socialMode:radial?'radial':'both',canvasHeight:'1200'};
 const gallery=node(),track=node(),prev=node(),next=node(),pause=node(),status=node(),empty=node(),controls=node();
 gallery.dataset={visible:'2',peek:String(peek),autoplay:String(autoplay),interval:'5'};track.scrollLeft=0;
 const slides=Array.from({length:5},()=>({getBoundingClientRect:()=>({width:90})}));
 track.querySelectorAll=()=>slides;track.scrollTo=({left})=>{track.scrollLeft=left;track.events.scroll?.();};
 gallery.querySelector=selector=>({'.carousel-track':track,'[data-carousel-status]':status,'[data-carousel-prev]':prev,'[data-carousel-next]':next,'[data-carousel-pause]':pause,'.carousel-empty':empty,'.carousel-controls':controls})[selector];
 const sun=node(),toggle=node(),links=Array.from({length:4},()=>node());sun.clientWidth=280;sun.querySelector=()=>toggle;sun.querySelectorAll=()=>links;
 card.querySelectorAll=selector=>selector==='[data-card-carousel]'?[gallery]:selector==='[data-contact-sun]'?[sun]:[];
 const document=node();document.hidden=false;document.querySelectorAll=()=>[card];
 const timers=new Map();let id=0;
 const window={matchMedia:()=>({matches:reduced})};
 vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../../static/card-widgets.js'),'utf8'),{document,window,setInterval(fn,ms){timers.set(++id,{fn,ms});return id;},clearInterval(key){timers.delete(key);}});
 return {card,gallery,track,prev,next,pause,status,document,timers,sun,toggle,links,window};
}

test('external embeds defer offscreen loading, preserve players and reject other hosts or hidden blocks',()=>{
 const card=node(),box=node(),frames=[];let hidden=false;
 box.dataset={embedUrl:'https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ',embedTitle:'Видео'};
 box.querySelector=selector=>selector==='iframe'?frames[0]||null:null;box.closest=()=>hidden?{}:null;box.append=frame=>frames.push(frame);
 card.clientWidth=360;card.querySelectorAll=selector=>selector==='[data-external-embed]'?[box]:[];
 const document={querySelectorAll:()=>[card],createElement:tag=>({tag,getAttribute(name){return this[name];},remove(){frames.splice(frames.indexOf(this),1);}})};
 const window={};
 vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../../static/card-widgets.js'),'utf8'),{document,window});
 assert.equal(frames.length,1);const first=frames[0];
 assert.equal(first.src,box.dataset.embedUrl);assert.equal(first.allowFullscreen,true);assert.equal(first.loading,'lazy');
 window.CardWidgets.refresh();assert.equal(frames[0],first);
 hidden=true;window.CardWidgets.refresh();assert.equal(frames.length,0);
 hidden=false;box.dataset.embedUrl='https://evil.test/embed/anything';window.CardWidgets.refresh();assert.equal(frames.length,0);
 box.dataset.embedUrl='https://vk.ru/video_ext.php?oid=-243793209&id=456239017&hash=18d01ce3990d425a';window.CardWidgets.refresh();assert.equal(frames.length,1);
 box.dataset.embedUrl='https://vk.ru.evil.test/video_ext.php?oid=-243793209&id=456239017';window.CardWidgets.refresh();assert.equal(frames.length,0);
 box.dataset.embedUrl='https://yandex.ru/map-widget/v1/?text=test';window.CardWidgets.refresh();assert.equal(frames.length,1);
});

function videoFixture(width=320,count=5,{autoplay=false,reduced=true}={}){
 const card=node(),section=node(),track=node();
 track.clientWidth=width;track.scrollLeft=0;card.clientWidth=width;
 const visible=()=>Number(track.style.values['--video-visible']||2.5),gaps=()=>Math.ceil(visible())-1,slideWidth=()=>(track.clientWidth-gaps()*12)/visible();
 const frames=Array.from({length:count},()=>null),slides=frames.map((_,i)=>{
  const slide=node(),box=node();slide.dataset.videoActive=String(i===0);
  Object.defineProperty(slide,'offsetLeft',{get:()=>i*(slideWidth()+12)});slide.getBoundingClientRect=()=>({width:slideWidth()});
  box.dataset.embedUrl='https://player.vimeo.com/video/'+(123+i);
  box.closest=()=>slide.dataset.videoActive==='false'?slide:null;
  box.querySelector=selector=>selector==='iframe'?frames[i]:null;
  box.append=frame=>{frames[i]=frame;frame.remove=()=>{frames[i]=null;};};
  slide.querySelectorAll=()=>[box];return slide;
 });
 Object.defineProperty(track,'scrollWidth',{get:()=>count*slideWidth()+Math.max(0,count-1)*12});
 track.querySelectorAll=()=>slides;track.scrollTo=({left})=>{track.scrollLeft=left;track.events.scroll();};
 const pause=node(),timers=new Map();let sequence=0;section.dataset.autoplay=String(autoplay);
 section.querySelector=selector=>selector==='[data-video-track]'?track:selector==='[data-video-pause]'?pause:null;
 card.querySelectorAll=selector=>selector==='[data-video-block]'?[section]:[];
 const document={...node(),querySelectorAll:()=>[card],createElement:()=>({getAttribute(name){return this[name];}})},window={matchMedia:()=>({matches:reduced})};
 vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../../static/card-widgets.js'),'utf8'),{document,window,setInterval(fn,delay){timers.set(++sequence,{fn,delay});return sequence;},clearInterval(id){timers.delete(id);}});
 return {frames,slides,track,window,slideWidth,timers,section,pause,document};
}

test('video autoplay defaults to three seconds, pauses on interaction and stops in hidden tabs',()=>{
 const f=videoFixture(320,5,{autoplay:true,reduced:false});
 assert.equal(f.timers.size,1);const timer=[...f.timers.values()][0];assert.equal(timer.delay,3000);
 timer.fn();assert(f.track.scrollLeft>0);
 f.track.events.pointerdown();assert.equal(f.timers.size,0);assert.equal(f.pause.textContent,'Продолжить');
 f.pause.onclick();assert.equal(f.timers.size,1);
 f.document.hidden=true;f.document.events.visibilitychange();assert.equal(f.timers.size,0);
 assert.equal(videoFixture(320,5,{autoplay:true,reduced:true}).timers.size,0);
});

test('video carousel shows two videos and part of the next and unloads scrolled-away players',()=>{
 const {frames,slides,track,window}=videoFixture();
 assert.equal(track.style.values['--video-visible'],'2.5');
 assert(frames[0]);assert(frames[1]);assert(frames[2]);assert.equal(frames[3],null);
 assert.ok(slides[2].offsetLeft<track.clientWidth);assert.ok(slides[2].offsetLeft+slides[2].getBoundingClientRect().width>track.clientWidth);
 track.scrollLeft=slides[1].offsetLeft;track.events.scroll();assert.equal(frames[0],null);assert(frames[3]);
 const before=track.scrollLeft;window.CardWidgets.refresh();assert.equal(track.scrollLeft,before);
 track.events.keydown({target:track,key:'ArrowRight',preventDefault(){}});assert(frames[4]);assert.equal(frames[1],null);
 track.scrollLeft=0;track.events.scroll();assert(frames[0]);assert.equal(frames[4],null);
});

test('video carousel adapts the visible count to available width and retains single-video sizing',()=>{
 assert.equal(videoFixture(720).track.style.values['--video-visible'],'3.5');
 assert.equal(videoFixture(200).track.style.values['--video-visible'],'1.5');
 const two=videoFixture(320,2);assert.equal(two.track.style.values['--video-visible'],'2');assert(two.frames.every(Boolean));
 const single=videoFixture(320,1);assert.equal(single.track.style.values['--video-visible'],'1');assert.equal(single.track.dataset.videoMultiple,'false');
});

test('fractional carousel preserves the next-photo cue and wraps from its partial final position',()=>{
 const {gallery,track,next}=setup({peek:true});
 assert.equal(gallery.style.values['--slides-visible'],'2.5');
 track.clientWidth=300;track.scrollWidth=545;track.scrollLeft=245;
 next.onclick();assert.equal(track.scrollLeft,0);
});

test('carousel advances manually, wraps and pauses its automatic timer',()=>{
 const {next,prev,track,pause,timers,status}=setup();
 assert.equal(timers.size,1);assert.equal([...timers.values()][0].ms,5000);
 next.onclick();assert.equal(track.scrollLeft,100);assert.equal(status.textContent,'2 / 5');
 prev.onclick();assert.equal(track.scrollLeft,0);prev.onclick();assert.equal(track.scrollLeft,300);
 pause.onclick();assert.equal(timers.size,0);pause.onclick();assert.equal(timers.size,1);
});

test('narrow gallery fits one readable slide and can reach its final photo',()=>{
 const {gallery,window,prev,track}=setup();gallery.clientWidth=280;window.CardWidgets.refresh();
 assert.equal(gallery.style.values['--slides-visible'],'1');prev.onclick();assert.equal(track.scrollLeft,400);
});
test('autoplay stops while hidden or focused and does not start with reduced motion',()=>{
 const {gallery,document,timers}=setup();gallery.events.focusin();assert.equal(timers.size,0);
 gallery.events.focusout({relatedTarget:null});assert.equal(timers.size,1);
 document.hidden=true;document.events.visibilitychange();assert.equal(timers.size,0);
 assert.equal(setup({reduced:true}).timers.size,0);
 assert.equal(setup({autoplay:false}).timers.size,0);
});
test('sun contacts open by button, support keyboard access and close with Escape',()=>{
 const {sun,toggle,links}=setup({radial:true});
 assert.equal(toggle.hidden,false);assert.equal(toggle.attrs['aria-expanded'],'false');
 assert.ok(links.every(link=>link.tabIndex===-1));
 toggle.onclick();assert.equal(sun.dataset.expanded,'true');assert.ok(links.every(link=>link.tabIndex===0));
 assert.notEqual(links[0].style.values['--sun-y'],links[1].style.values['--sun-y']);
 sun.events.keydown({key:'Escape'});assert.equal(toggle.attrs['aria-expanded'],'false');assert.equal(toggle.focused,true);
});
test('refresh replaces old timers and listeners instead of duplicating them',()=>{
 const {window,document,timers,toggle}=setup();assert.equal(toggle.hidden,true);
 window.CardWidgets.refresh(document);window.CardWidgets.refresh(document);assert.equal(timers.size,1);
});
