const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');

function setup(count=0,limit=10,transfer=true){
 const handlers={},submit={},status={},capacity={},button={};let changed;
 const file={files:[],disabled:false,error:'',addEventListener:(name,fn)=>handlers[name]=fn,setCustomValidity(message){this.error=message;},checkValidity(){return !this.error;},reportValidity(){}};
 const upload={querySelector:s=>s==='input[type="file"]'?file:button,addEventListener:(name,fn)=>submit[name]=fn};
 const editor={},section={dataset:{galleryLimit:String(limit)},querySelector:s=>({'[data-gallery-upload]':upload,'[data-gallery-capacity]':capacity,'[data-gallery-status]':status})[s],querySelectorAll:()=>[],closest:()=>null};
 let photos=Array.from({length:count},(_,i)=>({dataset:{galleryId:String(i)}}));
 const grid={closest:s=>s==='.editor'?editor:section,querySelectorAll:()=>photos,addEventListener(){}};
 class Transfer{constructor(){this.files=[];this.items={add:file=>this.files.push(file)};}}
 class Observer{constructor(fn){changed=fn;}observe(){}}
 vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../../static/client-gallery.js'),'utf8'),{document:{querySelector:()=>grid},window:{addEventListener(){}},MutationObserver:Observer,DataTransfer:transfer?Transfer:undefined});
 return {file,button,status,capacity,choose(n){file.files=Array.from({length:n},(_,i)=>({name:`${i}.jpg`}));handlers.change();},remove(){photos.pop();changed();},submit(){let prevented=false;submit.submit({preventDefault(){prevented=true;}});return prevented;}};
}

test('eleventh selected photo is excluded while the first ten stay in selection order',()=>{
 const f=setup();f.choose(11);assert.equal(f.file.files.length,10);assert.equal(f.file.files[9].name,'9.jpg');assert.equal(f.submit(),false);assert.match(f.status.textContent,/Лишние фотографии/);
});
test('uploaded photos consume capacity and deleting a photo enables adding again',()=>{
 const f=setup(9);f.choose(3);assert.equal(f.file.files.length,1);
 const full=setup(10);assert.equal(full.file.disabled,true);assert.equal(full.button.disabled,true);assert.equal(full.submit(),true);
 full.remove();assert.equal(full.file.disabled,false);assert.equal(full.button.disabled,false);full.choose(2);assert.equal(full.file.files.length,1);
});
test('configured limits apply and browsers without file-list replacement block oversized selections',()=>{
 const f=setup(2,4);f.choose(3);assert.equal(f.file.files.length,2);
 const fallback=setup(0,10,false);fallback.choose(11);assert.equal(fallback.submit(),true);assert.match(fallback.file.error,/10/);fallback.choose(10);assert.equal(fallback.submit(),false);
});
