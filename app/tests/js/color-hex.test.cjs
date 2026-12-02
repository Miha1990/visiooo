const {test}=require('node:test'),assert=require('node:assert/strict');
const {normalize,bind}=require('../../static/color-hex.js');

test('pasted HEX accepts a hash or six bare digits and rejects invalid colors',()=>{
 for(const [input,wanted]of [['#A1B2C3','#a1b2c3'],['2457DB','#2457db'],['  #0099ff  ','#0099ff']])assert.equal(normalize(input),wanted);
 for(const input of ['', '#abc', '#12345678', 'rgb(1,2,3)', '<script>', 'GG0000'])assert.equal(normalize(input),null);
});

test('HEX edits use existing color handlers, native picking syncs back and invalid input preserves the color',()=>{
 const element=()=>({value:'',disabled:false,events:{},children:[],attrs:{},append(...nodes){this.children.push(...nodes);},after(node){this.sibling=node;},getAttribute(key){return this.attrs[key]||null;},setAttribute(key,value){this.attrs[key]=value;},removeAttribute(key){delete this.attrs[key];},setCustomValidity(value){this.error=value;},addEventListener(type,fn){(this.events[type]??=[]).push(fn);},dispatchEvent(event){for(const fn of this.events[event.type]||[])fn(event);}});
 const color=element();color.value='#2457db';color.attrs['aria-label']='Цвет фона';
 const doc={createElement:element,activeElement:null};const {hex,sync}=bind(color,doc);let inputs=0,changes=0;
 color.addEventListener('input',()=>inputs++);color.addEventListener('change',()=>changes++);
 assert.equal(hex.value,'#2457DB');assert.equal(hex.attrs['aria-label'],'Цвет фона HEX');assert.equal(hex.name,undefined);
 hex.value='0099ff';hex.dispatchEvent(new Event('input'));assert.equal(color.value,'#0099ff');assert.equal(inputs,1);assert.equal(changes,1);
 hex.value='invalid';hex.dispatchEvent(new Event('input'));assert.equal(color.value,'#0099ff');assert.equal(inputs,1);assert.ok(hex.error);
 color.value='#abcdef';color.dispatchEvent(new Event('input'));assert.equal(hex.value,'#ABCDEF');assert.equal(hex.error,'');
 doc.activeElement=hex;hex.value='#12';sync();assert.equal(hex.value,'#12');
 color.disabled=true;sync();assert.equal(hex.disabled,true);
});
