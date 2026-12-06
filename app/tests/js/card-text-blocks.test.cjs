const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
test('text blocks add independent stable IDs, keep plain multiline Unicode, and delete their own styles',()=>{
 class El{
  constructor(){this.children=[];this.dataset={};this.events={};this.textContent='';}
  setAttribute(key,value){if(key.startsWith('data-'))this.dataset[key.slice(5).replace(/-([a-z])/g,(_,letter)=>letter.toUpperCase())]=value;}
  append(...nodes){for(const node of nodes){node.parentElement=this;this.children.push(node);}}
  prepend(node){node.parentElement=this;this.children.unshift(node);}
  remove(){this.parentElement.children=this.parentElement.children.filter(el=>el!==this);}
  all(){return this.children.flatMap(el=>[el,...el.all()]);}
  querySelectorAll(selector){return this.all().filter(el=>selector==='[data-text-block]'?el.dataset.textBlock!==undefined:false);}
  querySelector(selector){return this.all().find(el=>selector==='[data-disclosure-title]'?el.dataset.disclosureTitle!==undefined:selector==='[data-text-block-content]'?el.dataset.textBlockContent!==undefined:selector==='[data-text-block-limit]'?el.dataset.textBlockLimit!==undefined:selector.startsWith('[data-text-block=')?el.dataset.textBlock===selector.match(/"(.+)"/)[1]:false)||null;}
  addEventListener(type,fn){(this.events[type]??=[]).push(fn);}
  dispatchEvent(event){for(const fn of this.events[event.type]||[])fn(event);}
 }
 const editor=new El(),form=new El(),card=new El(),body=new El();editor.dataset.adminEditor='true';editor.append(form,card);card.append(body);
 const fields=Object.fromEntries(['text_blocks_data','typography_data','button_settings','layout_data','button_items'].map(name=>[name,{value:name==='text_blocks_data'?'[]':'{}',dispatchEvent(event){form.dispatchEvent({type:event.type,target:this});}}]));
 form.elements={namedItem:name=>fields[name]};const original=editor.querySelector.bind(editor);editor.querySelector=selector=>selector==='.phone-preview .contact-card'?card:original(selector);const cardQuery=card.querySelector.bind(card);card.querySelector=selector=>selector==='.contact-body'?body:cardQuery(selector);
 const selected=[],inserted=[];let layout={},counter=0;
 const window={CardInspector:{select:key=>selected.push(key)},CardLayout:{get:()=>layout,set:(card,value)=>layout=value}};
 form.addEventListener('card:insert-block',event=>inserted.push(event.detail.key));
 const context={window,document:{querySelector:()=>editor,getElementById:()=>form,createElement:()=>new El()},crypto:{randomUUID:()=> (++counter).toString(16).padStart(8,'0')+'-0000'},structuredClone,Event:class{constructor(type){this.type=type;}},CustomEvent:class{constructor(type,options){this.type=type;this.detail=options.detail;}}};
 vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../../static/card-text-blocks.js'),'utf8'),context);
 const api=window.CardTextBlocks,first=api.add(),second=api.add();assert.notEqual(first,second);assert.deepEqual(selected,[first,second]);assert.deepEqual(inserted,[first,second]);
 api.update(first,'Первая строка\n<script>текст</script> 😀');assert.equal(api.get()[0].text,'Первая строка\n<script>текст</script> 😀');
 assert.equal(card.querySelector(`[data-text-block="${first}"]`).querySelector('[data-text-block-content]').textContent,'Первая строка\n<script>текст</script> 😀');
 api.update(second,'😀'.repeat(1001));assert.equal(Array.from(api.get()[1].text).length,1000);
 fields.typography_data.value=JSON.stringify({fields:{[first]:{fontSize:24},[second]:{color:'#123456'}}});fields.button_settings.value=JSON.stringify({[first]:{icon:{source:'none'}},save:{label:'Сохранить'}});layout={order:[second,first],blocks:{[first]:{offsetY:8},[second]:{widthMode:'fill'}}};
 let contactRefreshes=0;fields.button_items.dispatchEvent=()=>contactRefreshes++;
 api.remove(first);assert.equal(contactRefreshes,1);assert.equal(api.get().length,1);assert.equal(api.get()[0].id,second);assert.equal(card.querySelector(`[data-text-block="${first}"]`),null);
 assert.deepEqual(JSON.parse(fields.typography_data.value),{fields:{[second]:{color:'#123456'}}});assert.deepEqual(JSON.parse(fields.button_settings.value),{save:{label:'Сохранить'}});assert.deepEqual(Array.from(layout.order),[second]);assert.equal(layout.blocks[first],undefined);
 const disclosure=api.add('disclosure');assert.equal(api.get()[1].title,'Что можно заказать?');assert.equal(api.get()[1].type,'disclosure');
 api.updateTitle(disclosure,'Условия <script> 😀');api.update(disclosure,'Подробности\nВторая строка');
 const disclosureElement=card.querySelector(`[data-text-block="${disclosure}"]`);
 assert.equal(disclosureElement.querySelector('[data-disclosure-title]').textContent,'Условия <script> 😀');
 assert.equal(disclosureElement.querySelector('[data-text-block-content]').textContent,'Подробности\nВторая строка');
 api.updateTitle(disclosure,'😀'.repeat(121));assert.equal(Array.from(api.get()[1].title).length,120);
 api.updateTitle(disclosure,'Заголовок\nбез перевода');assert.equal(api.get()[1].title,'Заголовокбез перевода');
 api.remove(disclosure);assert.equal(card.querySelector(`[data-text-block="${disclosure}"]`),null);
 for(let i=1;i<20;i++)api.add();assert.equal(api.get().length,20);assert.equal(api.add(),null);
});
