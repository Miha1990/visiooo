/* Blocks move with the card layout; their owned elements can move between blocks. */
(() => {
 const form=document.getElementById('editor-form'),editor=form?.closest('.editor'),api=window.CardTextBlocks;
 if(!form||!api)return;
 const node=(tag,attrs={},text)=>{const el=document.createElement(tag);for(const [k,v]of Object.entries(attrs))el.setAttribute(k,v);if(text!==undefined)el.textContent=text;return el;};
 const button=(label,fn)=>{const b=node('button',{type:'button'},label);b.onclick=fn;return b;};
 const uuid=prefix=>prefix+crypto.randomUUID().replace(/-/g,'').slice(0,8),assetUrl=id=>`/app/cards/${editor.dataset.cardId}/assets/${id}`;
 const safe=value=>window.WebLinks?.normalize(value||'')||'';
 function paint(el,block){
  // Keep the title node stable: heading editing and typography own its contents.
  let title=el.querySelector('[data-block-title]');if(!title){title=node('span',{class:'card-block-title','data-block-title':block.id,'data-title-default':block.title||'',role:'heading','aria-level':'2'});el.prepend(title);}
  title.textContent=window.CardBlockTitles?.get?.(block.id,block.title)??block.title??'';title.hidden=!title.textContent;
  let list=el.querySelector('.card-elements');if(!list){list=node('div',{class:'card-elements'});el.append(list);}
  const signature=JSON.stringify(block.items||[]);if(list.dataset.signature===signature)return;list.dataset.signature=signature;list.replaceChildren();
  for(const item of block.items||[]){const row=node('article',{class:'card-element','data-element-id':item.id}),url=item.assetId?assetUrl(item.assetId):safe(item.url);
   if(item.kind==='image'){const img=node('img',{src:window.PhotoViewer?.previewUrl(url)||url,'data-photo-full':url,alt:item.label||'Фото',loading:'lazy',decoding:'async'}),href=safe(item.href);if(href){const a=node('a',{href,target:'_blank',rel:'noopener noreferrer','data-photo-link':''});a.append(img);row.append(a);}else row.append(img);if(item.label)row.append(node('p',{},item.label));}
   else row.append(node('a',{class:'card-pdf-button',href:url,...(item.kind==='link'?{target:'_blank',rel:'noopener noreferrer'}:{})},item.label||'Открыть файл'));
   list.append(row);
  }
  window.PhotoViewer?.refresh(el);
 }
 const dialog=node('dialog',{class:'builder-dialog element-block-dialog','aria-label':'Блок и элементы'}),head=node('div',{class:'builder-dialog-head'}),title=node('input',{type:'text',maxlength:120,'aria-label':'Название блока'}),list=node('div',{class:'element-editor-list'}),status=node('p',{role:'status','aria-live':'polite'});
 let active='';const blocks=()=>api.get(),current=()=>blocks().find(b=>b.id===active);
 const save=data=>api.set(data),change=fn=>{const data=blocks(),block=data.find(b=>b.id===active);if(!block)return;fn(block,data);save(data);};
 head.append(node('h2',{},'Блок и элементы'),button('Готово',()=>dialog.close()));dialog.append(head,node('label',{},'Название блока'),title,node('p',{class:'helptext'},'Добавляйте PDF, фотографии и ссылки. Меняйте порядок за ручку или стрелками. Любой элемент можно перенести в другой или отдельный блок.'),list);
 title.oninput=()=>{change(b=>b.title=title.value.trim()||'Документы');window.CardBlockTitles?.set?.(active,title.value);};
 const file=node('input',{type:'file',accept:'application/pdf,.pdf,image/jpeg,image/png,image/webp',multiple:'','aria-label':'Добавить PDF или фото'});
 const upload=button('Добавить PDF или фото',()=>file.click());
 file.onchange=async()=>{
  if(!file.files.length)return;const id=active,files=[...file.files];dialog.inert=true;status.textContent='Сохраняем и загружаем файлы…';
  try{
   if(!await form.saveForPublication())throw Error('Сначала исправьте поля визитки и сохраните черновик.');
   for(const upload of files){const body=new FormData();body.set('csrfmiddlewaretoken',form.elements.namedItem('csrfmiddlewaretoken').value);body.set('draft_version',form.elements.namedItem('draft_version').value);body.set('operation','element');body.set('block_id',id);body.set('file',upload);
    const r=await fetch(`/app/cards/${editor.dataset.cardId}/content-media`,{method:'POST',body,headers:{Accept:'application/json'}}),data=await r.json();if(!r.ok)throw Error(data.error||'Не удалось загрузить файл.');
    save(data.blocks);editor.querySelectorAll('input[name=draft_version]').forEach(i=>i.value=data.version);
   }
   status.textContent='Файлы добавлены. Опубликуйте визитку, чтобы показать их посетителям.';
  }catch(e){status.textContent=e.message;}finally{file.value='';dialog.inert=false;draw();}
 };
 dialog.append(upload,file,button('Добавить элемент — ссылку',()=>{if((current()?.items||[]).length>=20){status.textContent='В блоке доступно до 20 элементов.';return;}change(b=>(b.items??=[]).push({id:uuid('item-'),kind:'link',label:'Ссылка',url:'https://example.com'}));draw();}),button('Удалить блок',()=>{dialog.close();api.remove(active);}),status);form.append(dialog);file.hidden=true;
 function move(index,target){change((block,data)=>{if(target==='new'){const b={id:uuid('text-'),type:'elements',title:'Документы',text:'',items:[]};data.push(b);target=b.id;form.dispatchEvent(new CustomEvent('card:insert-block',{detail:{key:target}}));}const dest=data.find(b=>b.id===target);if(!dest||dest.id===block.id)return;if(dest.items.length>=20){status.textContent='В блоке назначения уже 20 элементов.';return;}dest.items.push(block.items.splice(index,1)[0]);});draw();}
 function reorder(from,to){change(b=>{if(to<0||to>=b.items.length)return;b.items.splice(to,0,b.items.splice(from,1)[0]);});draw();}
 function draw(){list.replaceChildren();const block=current();if(!block)return;
  for(const [index,item]of (block.items||[]).entries()){
   const row=node('section',{class:'element-editor-row','data-element-index':index}),grip=button('⠿',()=>{});grip.className='element-grip';grip.setAttribute('aria-label','Перетащить элемент');
   grip.onpointerdown=e=>{if(e.button!==0)return;e.preventDefault();grip.setPointerCapture(e.pointerId);row.classList.add('is-moving');};
   grip.onpointerup=e=>{if(!row.classList.contains('is-moving'))return;row.classList.remove('is-moving');const target=document.elementFromPoint(e.clientX,e.clientY)?.closest('[data-element-index]');if(target&&list.contains(target))reorder(index,Number(target.dataset.elementIndex));};grip.onpointercancel=()=>row.classList.remove('is-moving');
   row.append(grip,node('strong',{},`${index+1}. ${item.kind==='pdf'?'PDF':item.kind==='image'?'Фото':'Ссылка'}`));
   const label=node('input',{type:'text',maxlength:100,'aria-label':'Название элемента'});label.value=item.label;label.oninput=()=>change(b=>b.items[index].label=label.value);row.append(label);
   if(item.kind==='image'||item.kind==='link'){const input=node('input',{type:'url',maxlength:2048,placeholder:'https://example.com','aria-label':item.kind==='image'?'Ссылка при нажатии на фото':'Адрес ссылки'});input.value=item.kind==='image'?item.href||'':item.url||'';input.onchange=()=>{const value=input.value.trim(),url=safe(value);if(value&&!url){input.setCustomValidity('Введите ссылку на сайт.');input.reportValidity();return;}input.setCustomValidity('');change(b=>{const key=item.kind==='image'?'href':'url';if(url)b.items[index][key]=url;else delete b.items[index][key];});};row.append(input);}
   const tools=node('div',{class:'element-actions'}),up=button('↑',()=>reorder(index,index-1)),down=button('↓',()=>reorder(index,index+1));up.disabled=index===0;down.disabled=index===block.items.length-1;
   const target=node('select',{'aria-label':'Куда перенести элемент'});target.append(node('option',{value:'new'},'В отдельный блок'));for(const b of blocks().filter(b=>b.type==='elements'&&b.id!==active))target.append(node('option',{value:b.id},b.title));
   tools.append(up,down,target,button('Перенести',()=>move(index,target.value)),button('Удалить',()=>{change(b=>b.items.splice(index,1));draw();}));row.append(tools);list.append(row);
  }
 }
 function open(id){active=id;title.value=window.CardBlockTitles?.get?.(id,current()?.title)||current()?.title||'';status.textContent='';draw();if(!dialog.open)dialog.showModal();}
 function fromButton(item,{openEditor=true}={}){const data=blocks();if(data.length>=20)return false;const block={id:uuid('text-'),type:'elements',title:item.label||'Документы',text:'',items:[]};
  const oldPdf=editor.querySelector('[data-document-link]')?.getAttribute('href'),match=(!item.value?oldPdf:item.value)?.match(/\/assets\/([a-f0-9-]{36})/i);
  if(match)block.items.push({id:uuid('item-'),kind:'pdf',label:item.label||'PDF',assetId:match[1]});else if(safe(item.value))block.items.push({id:uuid('item-'),kind:'link',label:item.label||'Файл',url:safe(item.value)});else return false;
  data.push(block);save(data);form.dispatchEvent(new CustomEvent('card:insert-block',{detail:{key:block.id}}));if(openEditor)open(block.id);return block.id;
 }
 window.CardElements={paint,open,fromButton};api.set(api.get());
})();
