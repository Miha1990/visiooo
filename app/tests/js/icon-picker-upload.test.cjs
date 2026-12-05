const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const code=fs.readFileSync(path.join(__dirname,'../../static/icon-picker.js'),'utf8').replace('export async function open','globalThis.open=async function');
function setup(){
 const nodes=[];
 class Element{
  constructor(tag){this.tagName=tag;this.children=[];this.attrs={};this.events={};this.style={setProperty(){}};this.dataset={};nodes.push(this);}
  setAttribute(k,v){this.attrs[k]=v;if(k==='class')this.className=v;}
  append(...children){this.children.push(...children);}
  replaceChildren(...children){this.children=children;}
  addEventListener(type,fn){(this.events[type]??=[]).push(fn);}
  fire(type){for(const fn of this.events[type]||[])fn({preventDefault(){}});}
  querySelectorAll(){return [];}
  querySelector(){return null;}
  showModal(){this.open=true;}
  close(){this.open=false;}
  remove(){this.removed=true;}
  focus(){}
  setCustomValidity(){}
 }
 let resolveUpload,last;
 const context={document:{createElement:tag=>new Element(tag),body:new Element('body')},ButtonIcon:{defaults:{enabled:false,source:'none',size:22,colorMode:'brand'},metadata:new Map(),detect:()=>['lucide:link'],apply(){}},structuredClone,URL,AbortController,setTimeout,clearTimeout,localStorage:{getItem:()=>null,setItem(){}},FormData:class{append(){}},fetch:async url=>url==='/upload'?await new Promise(r=>resolveUpload=r):{ok:true,json:async()=>({collections:[],categories:[],icons:[],available:false})}};
 vm.runInNewContext(code,context);
 const result=context.open({item:{kind:'website',label:'Сайт'},uploadUrl:'/upload',csrf:'test',onChange:value=>last=value});
 const upload=nodes.find(n=>n.attrs.type==='file'),done=nodes.find(n=>n.tagName==='button'&&n.textContent==='Готово'),dialog=nodes.find(n=>n.tagName==='dialog');
 return {nodes,upload,done,dialog,result,get last(){return last;},reply:response=>resolveUpload(response)};
}
test('Done waits for an SVG upload and commits the uploaded icon rather than the old selection',async()=>{
 const s=setup();s.upload.files=[{size:120,name:'icon.svg'}];s.upload.fire('change');assert.equal(s.done.disabled,true);
 s.done.fire('click');assert.equal(s.dialog.open,true);
 s.reply({ok:true,json:async()=>({id:'asset-svg',monochrome:true,url:'/icon.svg'})});await new Promise(r=>setImmediate(r));
 assert.equal(s.done.disabled,false);assert.equal(s.last.source,'custom');assert.equal(s.last.customAssetId,'asset-svg');assert.equal(s.last.enabled,true);
 s.done.fire('click');const result=await s.result;assert.equal(result.customAssetId,'asset-svg');assert.equal(s.dialog.removed,true);
});
test('a failed upload keeps the dialog usable and does not replace the previous icon',async()=>{
 const s=setup();s.upload.files=[{size:120}];s.upload.fire('change');s.reply({ok:false,json:async()=>({error:'Ошибка загрузки'})});await new Promise(r=>setImmediate(r));
 assert.equal(s.done.disabled,false);assert.equal(s.dialog.open,true);assert.equal(s.last,undefined);
 s.nodes.find(n=>n.textContent==='Отмена').fire('click');await s.result;
});
