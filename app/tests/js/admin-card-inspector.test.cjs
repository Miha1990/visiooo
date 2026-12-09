const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
test('administrator sidebar selects buttons and persists responsive rows, offsets, typography and icons',async()=>{
 class El{
  constructor(tag='div'){this.tagName=tag.toUpperCase();this.children=[];this.dataset={};this.attrs={};this.events={};this.value='';this._text='';this.hidden=false;this.style={setProperty(){},removeProperty(){}};const classes=new Set();this.classList={add:k=>classes.add(k),remove:k=>classes.delete(k),contains:k=>classes.has(k)};}
  set textContent(value){this._text=value;this.children=[];}get textContent(){return this._text+this.children.map(el=>el.textContent).join('');}
  setAttribute(k,v){this.attrs[k]=String(v);if(k.startsWith('data-'))this.dataset[k.slice(5).replace(/-([a-z])/g,(_,c)=>c.toUpperCase())]=v;else this[k]=v;}
  hasAttribute(k){return k in this.attrs;}
  append(...nodes){for(const el of nodes){el.parentElement=this;this.children.push(el);if(this.tagName==='SELECT'&&!this.value)this.value=el.value;}}
  replaceChildren(...nodes){this.children=[];this.append(...nodes);}
  prepend(el){el.parentElement=this;this.children.unshift(el);}
  addEventListener(type,fn){(this.events[type]??=[]).push(fn);}
  dispatchEvent(event){for(const fn of this.events[event.type]||[])fn(event);}
  async fire(type){for(const fn of this.events[type]||[])await fn({type,target:this});}
  contains(el){return el===this||this.children.some(child=>child.contains(el));}
  closest(selector){if(selector.startsWith('[data-layout-button]'))return this.hasAttribute('data-layout-button')||this.hasAttribute('data-layout-block')||this.hasAttribute('data-layout-element')?this:this.parentElement?.closest(selector)||null;if(selector==='[data-layout-block]')return this.hasAttribute('data-layout-block')?this:this.parentElement?.closest(selector)||null;return selector==='[hidden]'?(this.hidden?this:this.parentElement?.closest(selector)||null):null;}
  all(){return this.children.flatMap(el=>[el,...el.all()]);}
  querySelectorAll(selector){return this.all().filter(el=>selector==='output'?el.tagName==='OUTPUT':selector.startsWith('[aria-label=')?el.attrs['aria-label']===selector.match(/"(.+)"/)[1]:false);}
  querySelector(selector){return this.querySelectorAll(selector)[0]||null;}
 }
 const document={createElement:tag=>new El(tag)},editor=new El(),form=new El('form'),card=new El(),stage=new El(),phone=new El(),contacts=new El(),button=new El('a'),label=new El('span');
 editor.dataset={adminEditor:'true',view:'edit',cardId:'example'};contacts.setAttribute('data-layout-block','contacts');button.setAttribute('data-layout-button','0');label.textContent='Позвонить';button.append(label);contacts.append(button);card.append(contacts);phone.append(card);
 const fields={};for(const name of ['layout_data','typography_data','button_settings','block_settings','csrfmiddlewaretoken']){const el=new El('input');el.value=name==='csrfmiddlewaretoken'?'csrf':'{}';el.dispatchEvent=event=>form.dispatchEvent({type:event.type,target:el});fields[name]=el;}
 form.elements={namedItem:name=>fields[name]};
 card.querySelector=selector=>selector==='[data-layout-button="0"]'?button:selector==='[data-layout-block="contacts"]'?contacts:null;
 card.querySelectorAll=selector=>selector==='.size-selected'?[contacts,button].filter(el=>el.classList.contains('size-selected')):selector.startsWith(':scope')?[contacts]:[contacts,button];
 editor.querySelector=selector=>selector==='.builder-editor'?stage:selector==='.phone-preview'?phone:selector==='.phone-preview .contact-card'?card:null;
 document.querySelector=selector=>selector.startsWith('.editor')?editor:selector.startsWith('script')?{src:'https://example.test/static/admin-card-inspector.hash.js'}:null;document.getElementById=()=>form;
 let layout={},item={kind:'phone',label:'Позвонить',value:'+79289091817'},iconOptions;
 const window={CardResponsive:require('../../static/card-responsive.js'),CardLayout:{get:()=>layout,set:(c,next)=>layout=next,select(c,el){card.dispatchEvent({type:'card:selection',detail:{element:el}});}},
  CardTypography:{...require('../../static/card-typography.js'),nodes:()=>[{key:'button.0',el:label}]},
  CardBuilder:{getButton:()=>structuredClone(item),updateButton(index,patch){item={...item,...patch};if('label' in patch)label.textContent=patch.label;}},
  ButtonIcon:{defaults:{source:'auto'}},IconSettings:{async open(options){iconOptions=options;options.onChange({source:'library',name:'lucide:phone',position:'left'});}}};
 const context={window,document,URL,Event:class{constructor(type){this.type=type;}},structuredClone,queueMicrotask};
 for(const file of ['button-appearance.js','admin-card-inspector.js'])vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../../static',file),'utf8'),context);
 const panel=stage.children.find(el=>el.attrs.class==='admin-card-inspector'),find=title=>panel.querySelector(`[aria-label="${title}"]`);
 const viewport=stage.children.find(el=>el.attrs.class==='inspector-viewport');
 assert.ok(viewport);assert.equal(viewport.contains(panel),false);
 const screen=viewport.querySelector('[aria-label="Экран визитки"]');
 assert.equal(screen.value,'390');
 assert.deepEqual(Array.from(screen.children,el=>el.value),['320','360','390','430','768','1024','1280','1440','1600','1920']);
 const previewStyles={};editor.style.setProperty=(name,value)=>previewStyles[name]=value;
 assert.equal(panel.children.find(el=>el.tagName==='DIV').hidden,true);
 screen.value='1600';await screen.fire('change');
 assert.equal(previewStyles['--inspector-preview-width'],'1600px');
 assert.deepEqual(layout,{});
 screen.value='360';await screen.fire('change');
 assert.equal(previewStyles['--inspector-preview-width'],'360px');
 window.CardInspector.select('contacts');
 const mode=find('Раскладка');mode.value='grid';await mode.fire('change');assert.equal(layout.containers.contacts.columns,3);
 const columns=find('Количество колонок');columns.value='3';await columns.fire('input');
 window.CardInspector.select(undefined,0);
 const transparency=find('Прозрачность фона');transparency.value='60';await transparency.fire('input');assert.equal(item.style.backgroundOpacity,40);
 const width=find('Адаптация ширины');width.value='fill';await width.fire('change');
 const offset=find('Смещение X, %');offset.value='12';await offset.fire('input');
 assert.equal(JSON.parse(fields.layout_data.value).buttons['0'].offsetX,12);assert.equal(layout.containers.contacts.columns,3);
 const font=find('Шрифт');font.value='lora';await font.fire('change');
 assert.equal(JSON.parse(fields.typography_data.value).fields['button.0'].font,'lora');
 const chooseIcon=find('Выбрать / заменить значок'),iconSection=chooseIcon.parentElement;
 assert.equal(iconSection.open,true);assert.equal(iconSection.hidden,false);
 assert.equal(iconSection.parentElement.children[1],iconSection);
 layout.buttons['0'].iconSize=32;
 await chooseIcon.fire('click');
 assert.equal(iconOptions.icon.size,32);
 assert.equal(iconOptions.uploadUrl,'/app/cards/example/icons/upload');assert.equal(item.icon.name,'lucide:phone');
 label.textContent='Я 😀адвокат';window.CardInspector.select(undefined,0);
 const text=find('Выделите текст для оформления');text.selectionStart=2;text.selectionEnd=4;await text.fire('select');
 const weight=find('Начертание');weight.value='bold';await weight.fire('change');
 const italic=find('Наклон');italic.value='italic';await italic.fire('change');
 const size=find('Размер текста, px');size.value='26';await size.fire('input');
 const color=find('Цвет текста');color.value='#123456';await color.fire('input');
 const rich=JSON.parse(fields.typography_data.value).fields['button.0'];
 assert.equal(rich.font,'lora');
 assert.deepEqual(rich.runs,[{start:2,end:3,fontWeight:'bold',fontStyle:'italic',fontSize:26,color:'#123456'}]);
 await panel.all().find(el=>el.tagName==='BUTTON'&&el.textContent==='Применять ко всему тексту').fire('click');
 size.value='18';await size.fire('input');
 const whole=JSON.parse(fields.typography_data.value).fields['button.0'];
 assert.equal(whole.fontSize,18);assert.equal(whole.runs[0].fontSize,undefined);assert.equal(whole.runs[0].fontStyle,'italic');
 const position=find('Положение значка');position.value='bottom';await position.fire('change');assert.equal(item.icon.position,'bottom');
 const iconSize=find('Размер значка, px');iconSize.value='36';await iconSize.fire('input');
 assert.equal(item.icon.size,36);assert.equal(layout.buttons['0'].iconSize,36);
 const effect=find('Эффект значка');effect.value='glass';await effect.fire('change');assert.equal(item.icon.effect,'glass');
 assert.equal(iconSize.value,36);
 await chooseIcon.fire('click');assert.equal(iconOptions.icon.size,36);
 await panel.all().find(el=>el.tagName==='BUTTON'&&el.textContent==='Удалить значок').fire('click');
 assert.equal(item.icon.source,'none');assert.equal(item.icon.enabled,false);
 await chooseIcon.fire('click');assert.equal(item.icon.source,'library');
 // Block icons use their own size, independently of button geometry.
 window.CardInspector.select('contacts');
 window.CardResponsive.setBlockIcon=()=>{};
 await chooseIcon.fire('click');iconSize.value='40';await iconSize.fire('input');
 assert.equal(JSON.parse(fields.button_settings.value).contacts.icon.size,40);
 assert.equal(layout.buttons['0'].iconSize,36);
 window.CardInspector.select(undefined,0);
 // Selecting a different text field within a block must keep the actual range.
 const nameLabel=new El('span');nameLabel.textContent='Я 😀юрист';contacts.append(nameLabel);
 window.CardTypography.nodes=()=>[{key:'button.0',el:label},{key:'name',el:nameLabel}];
 window.CardInspector.select('contacts');
 window.getSelection=()=>({isCollapsed:false,rangeCount:1,getRangeAt:()=>({startContainer:nameLabel,endContainer:nameLabel,startOffset:2,
  cloneRange:()=>({selectNodeContents(){},setEnd(){},toString:()=> 'Я '}),toString:()=> '😀'})});
 await card.fire('pointerup');weight.value='bold';await weight.fire('change');
 assert.deepEqual(JSON.parse(fields.typography_data.value).fields.name.runs,[{start:2,end:3,fontWeight:'bold'}]);
 window.CardInspector.select(undefined,0);
 assert.equal(text.readOnly,false);
 text.value='Новый текст кнопки';await text.fire('input');assert.equal(item.label,'Новый текст кнопки');assert.equal(label.textContent,'Новый текст кнопки');
 text.value='Первая строка\nВторая строка';await text.fire('input');assert.equal(item.label,'Первая строка\nВторая строка');assert.equal(label.textContent,item.label);
 const destination=find('Адрес или номер');destination.value='+7';await destination.fire('input');assert.equal(item.value,'+7');
 destination.value='+74951234567';await destination.fire('input');assert.equal(item.value,'+74951234567');
 const extension=find('Добавочный номер');extension.value='1a23';await extension.fire('input');assert.equal(item.extension,'123');
 const kind=find('Тип кнопки');kind.value='email';await kind.fire('change');assert.equal(item.kind,'email');assert.equal(item.extension,undefined);assert.equal(item.value,'');
 destination.value='mail@example.test';await destination.fire('input');assert.equal(item.value,'mail@example.test');
 assert.equal(panel.all().find(el=>el.tagName==='BUTTON'&&el.textContent==='Редактировать содержимое').hidden,true);
 const disclosure={id:'text-a1234567',type:'disclosure',title:'Что можно заказать?',text:'Одежда и обувь'};
 const disclosureBlock=new El('section');disclosureBlock.setAttribute('data-layout-block',disclosure.id);card.append(disclosureBlock);
 const originalQuery=card.querySelector;card.querySelector=selector=>selector===`[data-layout-block="${disclosure.id}"]`?disclosureBlock:originalQuery(selector);
 const disclosureBody=new El('p');disclosureBody.textContent=disclosure.text;disclosureBlock.append(disclosureBody);
 window.CardTextBlocks={get:()=>[disclosure],updateTitle:(id,value)=>{assert.equal(id,disclosure.id);disclosure.title=value;},update:(id,value)=>{assert.equal(id,disclosure.id);disclosure.text=value;disclosureBody.textContent=value;}};
 window.CardTypography.nodes=()=>[{key:disclosure.id,el:disclosureBody}];
 window.CardBlockTitles={get:key=>key===disclosure.id?disclosure.title:'',set:(key,value)=>{if(key===disclosure.id)disclosure.title=value;}};
 window.CardInspector.select(disclosure.id);
 disclosureBlock.classList.add('block-collapsible');
 const disclosureAppearance=find('Вид элемента');disclosureAppearance.value='glass';await disclosureAppearance.fire('change');
 assert.equal(JSON.parse(fields.block_settings.value)[disclosure.id].style.variant,'glass');
 const disclosureTitle=find('Заголовок блока');assert.equal(disclosureTitle.parentElement.hidden,false);assert.equal(disclosureTitle.value,'Что можно заказать?');
 disclosureTitle.value='Условия заказа';await disclosureTitle.fire('input');assert.equal(disclosure.title,'Условия заказа');
 text.value='Доставка по договорённости';await text.fire('input');assert.equal(disclosure.text,'Доставка по договорённости');assert.equal(disclosure.title,'Условия заказа');
 window.CardInspector.select('contacts');assert.equal(disclosureTitle.parentElement.hidden,false);
 window.CardInspector.select(undefined,0);
 assert.equal(panel.all().some(el=>el.tagName==='BUTTON'&&/^[124]×[124]$/.test(el.textContent)),false);
 layout.containers.contacts.mode='tiles';window.CardInspector.select(undefined,0);
 assert.equal(find('Адаптация ширины').parentElement.hidden,false);
 assert.equal(find('Высота, px · 0 = автоматически').parentElement.hidden,false);
 assert.equal(find('Количество колонок').parentElement.hidden,true);
 const ownWidth=find('Ширина, px');ownWidth.value='83';await ownWidth.fire('input');
 const ownHeight=find('Высота, px · 0 = автоматически');ownHeight.value='127';await ownHeight.fire('input');
 assert.equal(layout.buttons[0].widthPx,83);assert.equal(layout.buttons[0].height,127);
});
