const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
class Node {
 constructor(){this.children=[];this.listeners={};this.value='';this.hidden=false;this.isConnected=true;this.classList={toggle(){}};}
 append(...nodes){this.children.push(...nodes);}
 replaceChildren(...nodes){this.children=nodes;}
 setAttribute(){}
 addEventListener(name,fn){(this.listeners[name]??=[]).push(fn);}
 async fire(name,extra={}){for(const fn of this.listeners[name]||[])await fn({preventDefault(){},stopPropagation(){},...extra});}
}
function fixture(){
 const input=new Node(),parent=new Node(),saved=[],timers=[];
 let location={address:'Москва'},pending=[],urls=[],map,marker;
 const L={
  map(){map={events:{},on(name,fn){this.events[name]=fn;return this;},setView(p){this.center=p;return this;},invalidateSize(){},remove(){}};return map;},
  tileLayer(){return {addTo(){return this;},on(){return this;}};},divIcon(){return {};},
  marker(position){marker={events:{},position,addTo(){return this;},on(name,fn){this.events[name]=fn;return this;},setLatLng(p){this.position=p;},getLatLng(){return {lat:56,lng:38};},remove(){this.removed=true;}};return marker;}
 };
 const context={window:{L},L,document:{body:new Node(),getElementById(){return null;},createElement(){return new Node();}},
  MutationObserver:class {observe(){}},ResizeObserver:class {observe(){} disconnect(){}},
  AbortController,URLSearchParams,Number,Event,
  setTimeout(fn){timers.push(fn);return timers.length;},clearTimeout(id){if(id)timers[id-1]=null;},
  fetch(url){urls.push(url);return new Promise(resolve=>pending.push(resolve));}
 };
 vm.runInNewContext(fs.readFileSync('app/static/card-map-editor.js','utf8'),context);
 input.value=location.address;
 context.window.CardMapEditor.mount(input,parent,()=>location,place=>{location=place;input.value=place.address;saved.push(place);});
 const box=parent.children[0],suggestions=box.children[0],show=box.children[1];
 return {input,box,suggestions,show,saved,pending,urls,get map(){return map;},get marker(){return marker;},
  async search(query){input.value=query;await input.fire('input');const fn=timers.at(-1);if(fn)fn();},
  async respond(index,results){pending[index]({ok:true,json:async()=>({results})});await new Promise(resolve=>setImmediate(resolve));}
 };
}
test('suggestion selection saves address and pin; click and drag save the new point',async()=>{
 const f=fixture();await f.search('Москва, Тверская');
 await f.respond(0,[{label:'Москва, Тверская, 1',latitude:55.75,longitude:37.61}]);
 assert.equal(f.suggestions.hidden,false);await f.suggestions.children[0].fire('click');
 assert.equal(f.input.value,'Москва, Тверская, 1');assert.equal(f.saved.at(-1).latitude,55.75);
 assert.deepEqual(Array.from(f.map.center),[55.75,37.61]);
 f.map.events.click({latlng:{lat:55.76,lng:37.62}});assert.ok(Math.abs(f.saved.at(-1).longitude-37.62)<1e-9);
 f.marker.events.dragend();assert.equal(f.saved.at(-1).latitude,56);
 await f.search('Новый адрес');assert.equal(f.saved.at(-1).latitude,undefined);assert.equal(f.marker.removed,true);
});
test('old search responses cannot replace newer suggestions and Enter selects the address',async()=>{
 const f=fixture();await f.search('Старый адрес');await f.search('Новый адрес');
 await f.respond(1,[{label:'Новый адрес, 1',latitude:50,longitude:40}]);
 await f.respond(0,[{label:'Старый адрес, 1',latitude:20,longitude:10}]);
 assert.equal(f.suggestions.children[0].textContent,'Новый адрес, 1');
 await f.input.fire('keydown',{key:'Enter'});assert.equal(f.saved.at(-1).address,'Новый адрес, 1');
});
test('typing a space between street and city preserves it in the field and search query',async()=>{
 const f=fixture();
 f.input.value='Зорге ';await f.input.fire('input');assert.equal(f.input.value,'Зорге ');
 f.input.value+='Ростов';await f.search(f.input.value);
 assert.equal(f.input.value,'Зорге Ростов');assert.equal(f.saved.at(-1).address,'Зорге Ростов');
 assert.equal(new URL(f.urls.at(-1),'https://visiooo.ru').searchParams.get('q'),'Зорге Ростов');
});
