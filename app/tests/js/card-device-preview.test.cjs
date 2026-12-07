const {test}=require('node:test'),assert=require('node:assert/strict');
const preview=require('../../static/card-device-preview.js');

function fixture({desktop=true,saved=null,storageFails=false,inspector=false}={}){
 class Node{
  constructor(){this.children=[];this.dataset={};this.events={};this.attrs={};this.hidden=false;this.value='';this.style={values:{},setProperty:(name,value)=>this.style.values[name]=value};}
  setAttribute(name,value){this.attrs[name]=value;if(name==='value')this.value=value;}
  remove(){if(this.parentElement)this.parentElement.children=this.parentElement.children.filter(n=>n!==this);this.parentElement=null;}
  append(...nodes){for(const node of nodes){node.remove();node.parentElement=this;this.children.push(node);}}
  prepend(node){node.remove();node.parentElement=this;this.children.unshift(node);}
  before(node){const parent=this.parentElement;node.remove();node.parentElement=parent;parent.children.splice(parent.children.indexOf(this),0,node);}
  addEventListener(type,fn){(this.events[type]??=[]).push(fn);}
  dispatchEvent(event){for(const fn of this.events[event.type]||[])fn(event);}
 }
 const editor=new Node(),form=new Node(),host=new Node(),phone=new Node(),oldViewport=inspector?new Node():null;
 const original={layout_data:'{"buttons":{"0":{"cells":{"width":1,"height":1}}}}',draft_version:'10'};
 form.values={...original};phone.selection={id:'button:0'};phone.scrollTop=70;
 editor.append(form);form.append(host);host.append(phone);
 editor.querySelector=selector=>selector==='.phone-preview'?phone:selector==='.inspector-viewport'?oldViewport:null;
 const document={querySelector:selector=>selector==='.card-builder-active'?editor:null,getElementById:()=>form,createElement:()=>new Node()};
 let stored=saved;const events=[],media={matches:desktop,addEventListener(type,fn){this.change=fn;}};
 form.addEventListener('card:preview-resize',()=>events.push('resize'));
 const window={matchMedia:()=>media,Event:class{constructor(type){this.type=type;}},localStorage:{getItem(){if(storageFails)throw Error('Storage disabled');return stored;},setItem(key,value){if(storageFails)throw Error('Storage disabled');stored=value;}}};
 const ui=preview.mount(document,window);
 return {editor,form,phone,original,host,ui,oldViewport,events,document,window,get stored(){return stored;},change(value){ui.select.value=value;ui.select.dispatchEvent({type:'change'});},desktop(value){media.matches=value;media.change();}};
}

test('desktop defaults to a phone screen and changes dimensions without replacing the editable card',()=>{
 const f=fixture();assert.equal(f.editor.dataset.devicePreview,'true');assert.equal(f.ui.controls.hidden,false);
 assert.equal(f.ui.select.value,'iphone-13');assert.equal(f.ui.controls.parentElement,f.editor);
 assert.equal(f.phone.parentElement,f.ui.frame);assert.equal(f.ui.frame.parentElement,f.host);
 for(const device of preview.devices){
  f.change(device.id);
  assert.equal(f.ui.frame.style.values['--device-width'],device.width+'px');assert.equal(f.ui.frame.style.values['--device-height'],device.height+'px');
  assert.equal(f.ui.frame.children[0],f.phone);assert.deepEqual(f.phone.selection,{id:'button:0'});assert.equal(f.phone.scrollTop,70);
  assert.deepEqual(f.form.values,f.original);
 }
 assert.equal(f.events.length,preview.devices.length+1);
 assert.ok(new Set(preview.devices.map(d=>d.width)).size>=6);
});

test('phone selection is restored across visits and can be turned off',()=>{
 const f=fixture({saved:'galaxy-s24'});assert.equal(f.ui.select.value,'galaxy-s24');
 assert.equal(f.ui.frame.style.values['--device-width'],'360px');
 f.change('iphone-16-pro-max');assert.equal(f.stored,'iphone-16-pro-max');
 const reopened=fixture({saved:f.stored});assert.equal(reopened.ui.frame.style.values['--device-width'],'440px');
 reopened.change('none');assert.equal(reopened.editor.dataset.devicePreview,'false');assert.equal(reopened.ui.controls.hidden,false);
 assert.equal(fixture({saved:reopened.stored}).editor.dataset.devicePreview,'false');
});

test('mobile retains its natural viewport and restores the desktop device when returning to PC',()=>{
 const f=fixture({desktop:false,saved:'iphone-se',inspector:true});
 assert.equal(f.ui.controls.hidden,true);assert.equal(f.editor.dataset.devicePreview,'false');assert.equal(f.oldViewport.hidden,false);
 f.desktop(true);assert.equal(f.ui.controls.hidden,false);assert.equal(f.editor.dataset.devicePreview,'true');assert.equal(f.oldViewport.hidden,true);
 assert.equal(f.ui.frame.style.values['--device-width'],'375px');
 f.desktop(false);assert.equal(f.editor.dataset.devicePreview,'false');assert.equal(f.oldViewport.hidden,false);
 f.desktop(true);f.change('none');assert.equal(f.oldViewport.hidden,false);
});

test('unavailable storage and unknown devices fall back safely without disabling the editor',()=>{
 for(const options of [{storageFails:true},{saved:'unknown-model'}]){
  const f=fixture(options);assert.equal(f.ui.select.value,'iphone-13');assert.doesNotThrow(()=>f.change('pixel-7'));
  assert.equal(f.ui.frame.style.values['--device-width'],'412px');
  f.change('invalid');assert.equal(f.ui.select.value,'iphone-13');assert.deepEqual(f.form.values,f.original);
  assert.equal(preview.mount(f.document,f.window),null);assert.equal(f.editor.children.filter(n=>n===f.ui.controls).length,1);
 }
});
