const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
function fixture(initial=[]){
 let blocks=structuredClone(initial),counter=0;const events=[];
 class Node{constructor(){this.children=[];this.value='';this.dataset={};}setAttribute(key,value){(this.attrs??={})[key]=value;}append(...nodes){for(const node of nodes){node.remove();node.parentElement=this;this.children.push(node);}}prepend(...nodes){for(const node of [...nodes].reverse()){node.remove();node.parentElement=this;this.children.unshift(node);}}remove(){if(this.parentElement)this.parentElement.children=this.parentElement.children.filter(n=>n!==this);this.parentElement=null;}addEventListener(){}querySelector(){return null;}querySelectorAll(){return [];}replaceChildren(...nodes){for(const node of [...this.children])node.remove();this.append(...nodes);}showModal(){this.open=true;}close(){this.open=false;}}
 const editor=new Node(),form=new Node(),input={value:'[]',dispatchEvent:e=>events.push(e.type)};
 editor.append(form);
 form.closest=()=>editor;form.elements={namedItem:()=>input};
 const api={get:()=>structuredClone(blocks),set:data=>blocks=structuredClone(data)};
 const window={CardTextBlocks:api,CardBuilder:{getButton:index=>({kind:index?'telegram':'phone',label:index?'Telegram':'Телефон',value:'+79991234567',icon:{source:'auto',size:24},style:{backgroundColor:'#2457db'}})}};
 form.dispatchEvent=e=>events.push(e.detail?.key||e.type);
 vm.runInNewContext(fs.readFileSync(require.resolve('../../static/card-elements.js'),'utf8'),{window,document:{getElementById:()=>form,createElement:()=>new Node()},crypto:{randomUUID:()=>String(++counter).padStart(8,'0')+'0'.repeat(24)},structuredClone,Event:class{constructor(type){this.type=type;}},CustomEvent:class{constructor(type,options){this.type=type;this.detail=options.detail;}}});
 return {Node,editor,form,api:window.CardElements,get blocks(){return blocks;},events,window};
}
const group=(id,items=[])=>({id,type:'elements',title:'Элементы',text:'',items});

test('opening a moved PDF stays visible after the builder hides original form children',()=>{
 const f=fixture(),dialog=[...f.editor.children,...f.form.children].find(n=>n.attrs?.class?.includes('element-block-dialog'));
 assert.ok(dialog);
 f.window.CardBuilder.getButton=()=>({kind:'file',label:'PDF',value:''});
 // CardElements loads before CardBuilder wraps all original form children.
 const source=new f.Node();source.hidden=true;
 for(const child of [...f.form.children])source.append(child);
 f.form.append(source);
 const id=f.api.fromButton({kind:'file'},{index:0,openEditor:true});
 assert.ok(id);assert.equal(dialog.open,true);
 for(let parent=dialog;parent;parent=parent.parentElement)assert.notEqual(parent.hidden,true,'modal must not have a hidden ancestor');
 assert.equal(dialog.parentElement,f.editor);
 const done=dialog.children[0].children.find(n=>n.textContent==='Готово');
 done.onclick();assert.equal(dialog.open,false);
 f.api.open(id);assert.equal(dialog.open,true);done.onclick();assert.equal(dialog.open,false);
});

test('PDF contact coordinates reset before the destination is painted',()=>{
 const f=fixture(),layout={buttons:{0:{cells:{width:1,height:1,column:3,row:5}}}};
 f.window.CardBuilder.getButton=()=>({kind:'file',label:'PDF',value:''});
 f.window.CardLayout={get:()=>layout};
 let painted=false;
 // set() is the synchronous paint boundary used by CardTextBlocks.
 f.window.CardTextBlocks.set=data=>{painted=true;assert.equal(layout.buttons[0].cells.column,undefined);assert.equal(layout.buttons[0].cells.row,undefined);};
 assert.ok(f.api.fromButton({}, {index:0,openEditor:false}));assert.ok(painted);
 assert.equal(layout.buttons[0].cells.width,1);
});

test('reordering grouped buttons clears saved coordinates so horizontal order can change',()=>{
 const items=[0,1,2,3].map(i=>({id:'item-'+i,kind:'button',buttonIndex:i}));
 const f=fixture([group('text-11111111',items)]),layout={buttons:Object.fromEntries(items.map((item,i)=>[i,{cells:{width:1,height:1,column:0,row:i}}]))};
 f.window.CardLayout={get:()=>layout};
 f.api.transfer('item-3','text-11111111',{targetItem:'item-0',after:false});
 assert.deepEqual(f.blocks[0].items.map(i=>i.buttonIndex),[3,0,1,2]);
 for(const cfg of Object.values(layout.buttons)){assert.equal(cfg.cells.column,undefined);assert.equal(cfg.cells.row,undefined);assert.equal(cfg.cells.width,1);}
});
test('every contact is referenced by index without losing its icon, style or original data',()=>{
 const f=fixture(),before=JSON.stringify(f.window.CardBuilder.getButton(0));
 const id=f.api.fromButton(f.window.CardBuilder.getButton(0),{index:0,openEditor:false});
 assert.ok(id);assert.equal(f.blocks[0].items[0].kind,'button');assert.equal(f.blocks[0].items[0].buttonIndex,0);
 assert.equal(JSON.stringify(f.window.CardBuilder.getButton(0)),before);assert.deepEqual([...f.api.groupedButtons()],[0]);
 assert.ok(f.events.includes(id));
});
test('contact moves between groups and back to contacts without duplicates',()=>{
 const f=fixture([group('text-11111111'),group('text-22222222')]);
 f.api.fromButton({}, {index:1,target:'text-11111111',openEditor:false});
 f.api.fromButton({}, {index:1,target:'text-22222222',openEditor:false});
 assert.equal(f.blocks[0].items.length,0);assert.equal(f.blocks[1].items.length,1);
 f.api.transfer(f.blocks[1].items[0].id,'contacts');
 assert.equal(f.blocks[1].items.length,0);assert.equal(f.api.groupedButtons().size,0);
});
test('PDFs, images and links can change group and be placed relative to a neighbouring element',()=>{
 for(const kind of ['pdf','image','link']){
  const item={id:'item-11111111',kind,label:'Тест',assetId:'asset'},target={id:'item-22222222',kind:'link',label:'Сайт',url:'https://example.com'};
  const f=fixture([group('text-11111111',[item]),group('text-22222222',[target])]);
  f.api.transfer(item.id,'text-22222222',{targetItem:target.id,after:false});
  assert.equal(f.blocks[0].items.length,0);assert.deepEqual(f.blocks[1].items,[item,target]);
  f.api.transfer(item.id,'text-22222222',{targetItem:target.id,after:true});
  assert.deepEqual(f.blocks[1].items,[target,item]);
  f.api.transfer(item.id,'new');assert.equal(f.blocks.length,3);assert.deepEqual(f.blocks[2].items,[item]);
 }
});
test('failed transfers leave the source intact and removing a contact remaps references',()=>{
 const item={id:'item-11111111',kind:'button',label:'',buttonIndex:1};
 const full=Array.from({length:20},(_,i)=>({id:'item-'+i,kind:'link',label:'Сайт'}));
 const f=fixture([group('text-11111111',[item]),group('text-22222222',full)]);
 assert.equal(f.api.transfer(item.id,'text-22222222'),null);assert.deepEqual(f.blocks[0].items,[item]);
 f.api.removeButton(0);assert.equal(f.blocks[0].items[0].buttonIndex,0);
 f.api.removeButton(0);assert.equal(f.blocks[0].items.length,0);
 const g=fixture(Array.from({length:20},(_,i)=>group('text-'+i,i===0?[item]:[])));
 assert.equal(g.api.transfer(item.id,'new'),null);assert.deepEqual(g.blocks[0].items,[item]);
});

test('gallery photos move into groups, between groups and return to the carousel without copying the file',()=>{
 const f=fixture([group('text-11111111'),group('text-22222222')]);
 const photoId='12345678-1234-1234-1234-123456789012';
 f.api.transfer(null,'text-11111111',{photoId});
 const item=f.blocks[0].items[0];assert.equal(item.kind,'photo');assert.equal(item.photoId,photoId);
 f.api.transfer(item.id,'text-22222222');assert.equal(f.blocks[0].items.length,0);assert.deepEqual(f.blocks[1].items,[item]);
 f.api.transfer(item.id,'carousel');assert.equal(f.blocks[1].items.length,0);
});

test('consecutive contact tiles render side by side in one grid and media breaks start a new grid',()=>{
 const f=fixture(),host=new f.Node();f.window.CardButtons={create:()=>new f.Node()};
 f.api.paint(host,group('text-11111111',[
  {id:'item-11111111',kind:'button',buttonIndex:0},{id:'item-22222222',kind:'button',buttonIndex:1},
  {id:'item-33333333',kind:'pdf',assetId:'pdf',label:'PDF'},
  {id:'item-44444444',kind:'button',buttonIndex:2}
 ]));
 const list=host.children.find(n=>n.attrs?.class==='card-elements');
 assert.equal(list.children.length,3);assert.equal(list.children[0].children.length,2);
 assert.equal(list.children[0].children[0].dataset.elementId,'item-11111111');assert.equal(list.children[0].children[1].dataset.elementId,'item-22222222');
 assert.equal(list.children[2].children.length,1);
});
