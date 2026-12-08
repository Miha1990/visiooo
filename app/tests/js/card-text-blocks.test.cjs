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
 const fields=Object.fromEntries(['text_blocks_data','typography_data','button_settings','block_settings','block_titles','media_links','layout_data','button_items'].map(name=>[name,{value:['text_blocks_data','button_items'].includes(name)?'[]':'{}',dispatchEvent(event){form.dispatchEvent({type:event.type,target:this});}}]));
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
 fields.block_settings.value=JSON.stringify({[disclosure]:{opacity:35,style:{variant:'glass',backgroundOpacity:40,radius:28,glassBlur:17}}});
 fields.button_settings.value=JSON.stringify({[disclosure]:{icon:{source:'auto',size:36,effect:'glass'}}});
 fields.block_titles.value=JSON.stringify({[disclosure]:'Каталог'});
 fields.typography_data.value=JSON.stringify({fields:{[disclosure]:{fontSize:22,runs:[{start:0,end:3,color:'#112233'}]}}});
 layout.blocks[disclosure]={width:75,height:200,offsetX:20,style:{backgroundOpacity:40}};layout.order.push(disclosure);
 const inherited=api.add('disclosure');
 assert.equal(api.get().find(block=>block.id===inherited).title,'Что можно заказать?');
 assert.deepEqual(JSON.parse(fields.block_settings.value)[inherited],JSON.parse(fields.block_settings.value)[disclosure]);
 assert.deepEqual(JSON.parse(fields.button_settings.value)[inherited],JSON.parse(fields.button_settings.value)[disclosure]);
 assert.equal(JSON.parse(fields.block_titles.value)[inherited],undefined);
 assert.equal(JSON.parse(fields.typography_data.value).fields[inherited].fontSize,22);assert.equal(JSON.parse(fields.typography_data.value).fields[inherited].runs,undefined);
 assert.equal(layout.blocks[inherited].width,75);assert.equal(layout.blocks[inherited].offsetX,undefined);
 const copied=api.duplicate(disclosure);assert.notEqual(copied,disclosure);
 assert.equal(api.get().find(block=>block.id===copied).text,'Подробности\nВторая строка');assert.equal(JSON.parse(fields.block_titles.value)[copied],'Каталог');
 assert.deepEqual(JSON.parse(fields.typography_data.value).fields[copied],JSON.parse(fields.typography_data.value).fields[disclosure]);
 assert.equal(layout.order[layout.order.indexOf(disclosure)+1],copied);
 api.update(copied,'Независимая копия');assert.equal(api.get().find(block=>block.id===disclosure).text,'Подробности\nВторая строка');
 layout.blocks[copied].style.backgroundOpacity=10;assert.equal(layout.blocks[disclosure].style.backgroundOpacity,40);
 api.remove(copied);api.remove(inherited);
 api.remove(disclosure);assert.equal(card.querySelector(`[data-text-block="${disclosure}"]`),null);
 // Owned images, links and grouped contact buttons receive independent element IDs and settings.
 window.CardElements={paint(){},open(){}};window.CardBuilder={duplicateButtons(indices){const values=JSON.parse(fields.button_items.value),result=indices.map(index=>{const next=values.length;values.push(structuredClone(values[index]));return next;});fields.button_items.value=JSON.stringify(values);return result;}};
 fields.button_items.value=JSON.stringify([{kind:'phone',label:'Телефон',value:'+79991234567',style:{radius:20}}]);
 const group='text-abcdef12';api.set([...api.get(),{id:group,type:'elements',title:'Товары',text:'',items:[{id:'item-12345678',kind:'photo',photoId:'photo-id',label:'Фото'},{id:'item-abcdef12',kind:'button',buttonIndex:0,label:''},{id:'item-abcdef13',kind:'link',url:'https://example.com',label:'Сайт'}]}]);
 fields.media_links.value=JSON.stringify({'photo-id':'https://example.com/photo'});layout.elements={'item-12345678':{widthPercent:60,style:{radius:30}}};layout.buttons={0:{cells:{column:2,row:1,width:2,height:2}}};
 const groupCopy=api.duplicate(group),items=api.get().find(block=>block.id===groupCopy).items;
 assert.equal(new Set(api.get().flatMap(block=>(block.items||[]).map(item=>item.id))).size,6);
 assert.equal(items[0].kind,'image');assert.equal(items[0].assetId,'photo-id');assert.equal(items[0].photoId,undefined);assert.equal(items[0].href,'https://example.com/photo');
 assert.equal(items[1].buttonIndex,1);assert.deepEqual(JSON.parse(fields.button_items.value)[1],JSON.parse(fields.button_items.value)[0]);
 assert.equal(layout.elements[items[0].id].style.radius,30);assert.equal(layout.buttons[1].cells.column,undefined);assert.equal(layout.buttons[1].cells.width,2);
 api.remove(groupCopy);assert.equal(api.get().find(block=>block.id===group).items.length,3);api.remove(group);
 while(api.get().length<20)api.add();assert.equal(api.get().length,20);assert.equal(api.add(),null);assert.equal(api.duplicate(second),null);
});
