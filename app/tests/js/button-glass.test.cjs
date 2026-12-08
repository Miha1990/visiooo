const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
function render(effect){
 class El{
  constructor(){this.dataset={};this.children=[];this.events={};this.values={};this.style={setProperty:(key,value)=>this.values[key]=value};this.classList={remove:name=>{this.className=this.className.replace(name,'').trim();}};}
  setAttribute(){}append(el){el.parent=this;this.children.push(el);}addEventListener(type,fn){this.events[type]=fn;}
  closest(){return this.parent;}querySelector(){return this.children.find(el=>el.className==='button-icon-glyph');}
  remove(){this.parent.children=this.parent.children.filter(el=>el!==this);}
 }
 const window={},document={querySelectorAll:()=>[],createElement:()=>new El()};
 vm.runInNewContext(fs.readFileSync(require.resolve('../../static/button-icons.js'),'utf8'),{window,document,URL});
 const box=window.ButtonIcon.create({kind:'phone',icon:{source:'auto',effect}},'/static/icons/phone.svg');
 return {box,img:box.children.at(-1),glyph:box.querySelector()};
}
test('glass phone keeps its shaped highlight when the library icon falls back to the local SVG',()=>{
 const {box,img,glyph}=render('glass');assert.equal(box.dataset.iconEffect,'glass');
 img.events.error();assert.equal(box.querySelector(),glyph);assert.equal(box.hidden,undefined);
 assert.equal(glyph.values['--icon-url'],'url("/static/icons/phone.svg")');assert.equal(img.className,'button-icon-probe');
 img.events.error();assert.equal(box.hidden,true);
});
test('ordinary icon fallback retains its original image behaviour',()=>{
 const {box,img}=render('none');img.events.error();assert.equal(box.querySelector(),undefined);
 assert.equal(img.className,'');assert.equal(img.src,'/static/icons/phone.svg');
});
