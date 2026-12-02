const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const api=require('../../static/card-block-titles.js');
test('block headings support addition, edits, explicit deletion and restoring inherited names',()=>{
 let titles={};assert.equal(api.resolve(titles,'carousel','Избранные проекты'),'Избранные проекты');
 titles=api.update(titles,'carousel','Товары');assert.equal(api.resolve(titles,'carousel','Избранные проекты'),'Товары');
 titles=api.update(titles,'carousel','Услуги');assert.equal(titles.carousel,'Услуги');
 titles=api.update(titles,'carousel','');assert.equal(api.resolve(titles,'carousel','Избранные проекты'),'');
 titles=api.reset(titles,'carousel');assert.equal(api.resolve(titles,'carousel','Избранные проекты'),'Избранные проекты');
 titles=api.update(titles,'text-a1234567','О заказе');assert.equal(titles['text-a1234567'],'О заказе');
 assert.deepEqual(api.update(titles,'unknown','x'),titles);assert.equal(api.update({},'map','a\nb').map,'ab');assert.equal(Array.from(api.update({},'bio','😀'.repeat(121)).bio).length,120);
});

test('block editor embeds heading controls without a separate dialog and preserves existing titles',()=>{
 const nodes=[];function node(tag='span'){
  const el={tagName:tag.toUpperCase(),dataset:{},children:[],textContent:'',value:'',events:{},classList:{add(){}},
   setAttribute(key,value){this[key]=value;},querySelector(){return null;},prepend(...children){this.children.unshift(...children);},append(...children){this.children.push(...children);},replaceChildren(...children){this.children=children;},
   addEventListener(type,fn){this.events[type]=fn;},showModal(){this.open=true;},close(){this.open=false;},focus(){}};nodes.push(el);return el;
 }
 const title=node();title.dataset={blockTitle:'carousel',titleDefault:'Избранные проекты'};title.textContent='Избранные проекты';
 const source={value:'{}',dispatchEvent(){}},form=node('form');form.elements={namedItem:name=>name==='block_titles'?source:{value:'[]'}};form.closest=()=>({});
 const card=node('article');card.querySelectorAll=selector=>selector==='[data-layout-block]'?[]:[title];
 const window={},document={getElementById:()=>form,querySelector:()=>card,createElement:node};
 vm.runInNewContext(fs.readFileSync(require.resolve('../../static/card-block-titles.js'),'utf8'),{document,window,Event:class{},queueMicrotask:fn=>fn()});
 const host=node('dialog');host.dataset.blockTitleEditor='carousel';window.CardBlockTitles.enhance(host);
 const input=nodes.find(el=>el['aria-label']==='Заголовок блока');
 assert.equal(window.CardBlockTitles.open,undefined);assert.equal(nodes.filter(el=>el.tagName==='DIALOG').length,1);assert.equal(host.children.length,1);assert.equal(input.value,'Избранные проекты');
 input.value='Товары <img src=x>';input.events.input();assert.equal(title.textContent,input.value);assert.equal(JSON.parse(source.value).carousel,input.value);
 let prevented=false,stopped=false;input.events.keydown({key:'Enter',preventDefault(){prevented=true;},stopPropagation(){stopped=true;}});assert.equal(prevented&&stopped,true);
 nodes.find(el=>el.textContent==='Удалить заголовок').events.click();assert.equal(title.hidden,true);assert.equal(JSON.parse(source.value).carousel,'');
 nodes.find(el=>el.textContent==='Вернуть название из шаблона').events.click();assert.equal(title.textContent,'Избранные проекты');assert.equal(title.hidden,false);assert.deepEqual(JSON.parse(source.value),{});
 host.dataset.blockTitleEditor='video';window.CardBlockTitles.enhance(host);input.value='О работе';input.events.input();
 assert.deepEqual(JSON.parse(source.value),{video:'О работе'});assert.equal(host.children.length,1);
 host.dataset.blockTitleEditor='carousel';window.CardBlockTitles.enhance(host);assert.equal(input.value,'Избранные проекты');
});
