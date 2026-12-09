/* Administrator inspector; edits the same validated fields as the customer editor. */
(() => {
 const editor=document.querySelector('.editor[data-admin-editor="true"]'),form=document.getElementById('editor-form'),card=editor?.querySelector('.phone-preview .contact-card');
 if(!editor||!form||!card||!window.CardResponsive)return;
 const labels={cover:'Обложка',avatar:'Фото',logo:'Логотип',identity:'Имя и описание',bio:'О себе',save:'Сохранить контакт',contacts:'Контактные кнопки',socials:'Соцсети',carousel:'Карусель фото',video:'Видео',document:'PDF',map:'Адрес',booking:'Запись',business:'График работы',daisy:'Контакты по кругу'};
 const node=(tag,attrs={},text)=>{const el=document.createElement(tag);for(const [k,v]of Object.entries(attrs))el.setAttribute(k,v);if(text!==undefined)el.textContent=text;return el;};
 const field=name=>form.elements.namedItem(name),read=name=>{try{return JSON.parse(field(name)?.value||'{}');}catch{return {};}};
 const emit=name=>field(name)?.dispatchEvent(new Event('input',{bubbles:true}));
 const panel=node('aside',{class:'admin-card-inspector','aria-label':'Свойства выделенного элемента'}),heading=node('h2',{},'Свойства'),hint=node('p',{class:'inspector-hint'},'Выберите блок или кнопку на визитке.'),body=node('div',{hidden:''}),selectionList=node('select',{'aria-label':'Выделенный элемент'});
 const stage=editor.querySelector('.builder-editor');stage.append(panel);panel.append(heading,hint,selectionList,body);editor.classList.add('inspector-active');
 let selectedKey='',loading=false,queued=false,textSelection=null;
 const isTextBlock=()=>selectedKey.startsWith('text-');
 const blockLabel=key=>key.startsWith('text-')?(window.CardTextBlocks?.get().find(block=>block.id===key)?.type==='disclosure'?'Раскрывающийся список':'Текстовый блок'):labels[key]||key;
 const isButton=()=>selectedKey.startsWith('button:');
 const isElement=()=>selectedKey.startsWith('element:');
 const keyFor=el=>el.hasAttribute('data-layout-button')?'button:'+el.dataset.layoutButton:el.hasAttribute('data-layout-element')?'element:'+el.dataset.layoutElement:el.dataset.layoutBlock;
 const element=()=>selectedKey?card.querySelector(isButton()?`[data-layout-button="${selectedKey.split(':')[1]}"]`:isElement()?`[data-layout-element="${selectedKey.split(':')[1]}"]`:`[data-layout-block="${selectedKey}"]`):null;
 const item=()=>isButton()?window.CardBuilder.getButton(Number(selectedKey.split(':')[1])):null;
 function config(layout,create=false){const key=isButton()||isElement()?selectedKey.split(':')[1]:selectedKey,map=isElement()?(create?layout.elements??={}:layout.elements):isButton()?(create?layout.buttons??={}:layout.buttons):(create?layout.blocks??={}:layout.blocks);return create?map[key]??={}:map?.[key]||{};}
 function persistLayout(update){
  if(loading||!selectedKey)return;const layout=structuredClone(window.CardLayout.get(card));update(layout,config(layout,true));
  layout.order??=[...card.querySelectorAll(':scope>[data-layout-block="cover"],:scope>[data-layout-block="avatar"],.contact-body>[data-layout-block]')].filter(el=>!el.hidden&&!el.closest('[hidden]')).map(el=>el.dataset.layoutBlock);
  window.CardLayout.set(card,layout);field('layout_data').value=JSON.stringify(layout);emit('layout_data');
 }
 const section=(title,open=false)=>{const el=node('details',{class:'inspector-section'});el.open=open;el.append(node('summary',{},title));body.append(el);return el;};
 const control=(parent,title,type,attrs,onChange)=>{const label=node('label',{},title),input=node(type==='select'?'select':'input',{'aria-label':title,...(type==='select'?{}:{type}),...attrs}),out=node('output');label.append(input);if(type==='range')label.append(out);parent.append(label);input.addEventListener(type==='select'?'change':'input',()=>{out.textContent=input.value;if(!loading)onChange(input.value);});return input;};
 const select=(parent,title,choices,fn)=>{const el=control(parent,title,'select',{},fn);for(const [value,text]of choices)el.append(node('option',{value},text));return el;};
 const range=(parent,title,min,max,fn)=>control(parent,title,'range',{min,max,step:1},value=>fn(Number(value)));
 const action=(parent,text,fn)=>{const b=node('button',{type:'button',class:'button secondary'},text);b.addEventListener('click',fn);parent.append(b);return b;};
 const viewport=node('section',{class:'inspector-viewport','aria-label':'Размер экрана визитки'});
 stage.prepend(viewport);
 const preview=select(viewport,'Экран визитки',[
  ['320','Компактный телефон · 320 px'],['360','Android · 360 px'],
  ['390','iPhone · 390 px'],['430','Большой телефон · 430 px'],
  ['768','Планшет · 768 px'],['1024','Планшет / ноутбук · 1024 px'],
  ['1280','Ноутбук · 1280 px'],['1440','ПК · 1440 px'],['1600','ПК · 1600 px'],['1920','Full HD · 1920 px']
 ],value=>{editor.style.setProperty('--inspector-preview-width',value+'px');});
 preview.value='390';editor.style.setProperty('--inspector-preview-width','390px');
 viewport.append(node('p',{class:'inspector-hint'},'Выберите ширину экрана. Если визитка шире рабочей области, прокрутите её по горизонтали.'));
 const content=section('Действие кнопки',true);
 let buttonOptions=[];try{const options=JSON.parse(document.getElementById('builder-options')?.textContent||'[]');if(Array.isArray(options))buttonOptions=options;}catch{}
 const kind=select(content,'Тип кнопки',buttonOptions.map(option=>[option.kind,option.label]),value=>{if(isButton())window.CardBuilder.updateButton(Number(selectedKey.split(':')[1]),{kind:value,value:'',extension:undefined});});
 const destination=control(content,'Адрес или номер','text',{maxlength:2048},value=>updateContentValue(value));
 const extension=control(content,'Добавочный номер','text',{maxlength:8,inputmode:'numeric'},value=>{extension.value=value.replace(/[^0-9]/g,'');if(isButton())window.CardBuilder.updateButton(Number(selectedKey.split(':')[1]),{extension:extension.value||undefined});});
 const targetStatus=node('p',{class:'inspector-hint',role:'status'});content.append(targetStatus);
 const deleteButton=action(content,'Удалить кнопку',()=>{if(isButton())window.CardBuilder.removeBlock('contacts',Number(selectedKey.split(':')[1]));});
 const filePanel=node('div',{class:'inspector-file-content'});content.append(filePanel);
 const fileMedia=editor.querySelector('[data-builder-media="document"]'),fileParent=fileMedia?.parentElement;
 function updateContentValue(value){if(isButton())window.CardBuilder.updateButton(Number(selectedKey.split(':')[1]),{value});}
 function updateTextContent(){
  if(loading||textPreview.readOnly)return;textSelection=null;
  if(isButton())window.CardBuilder.updateButton(Number(selectedKey.split(':')[1]),{label:textPreview.value.replace(/\r\n?/g,'\n')});
  else if(isTextBlock())window.CardTextBlocks.update(selectedKey,textPreview.value);
  else if(selectedKey==='save'){const settings=read('button_settings');(settings.save??={}).label=textPreview.value.replace(/\r\n?/g,'\n');field('button_settings').value=JSON.stringify(settings);emit('button_settings');}
 }
 function setValue(input,value){if(input.value!==String(value??''))input.value=value??'';}
 function syncContent(){
  const button=item(),editable=isButton()||isTextBlock()||selectedKey==='save';
  content.hidden=!isButton();kind.parentElement.hidden=!isButton();deleteButton.hidden=!isButton();
  if(isButton()){
   if(!buttonOptions.length&&!kind.children.length)kind.append(node('option',{value:button.kind},button.kind));kind.value=button.kind;
   setValue(destination,button.value);setValue(extension,button.extension);
   extension.parentElement.hidden=!['phone','other_phone'].includes(button.kind);
   destination.placeholder=['phone','other_phone','whatsapp'].includes(button.kind)?'Номер телефона':button.kind==='email'?'Электронная почта':button.kind==='file'?'Ссылка на PDF':'Ссылка или имя пользователя';
   destination.inputMode=['phone','other_phone','whatsapp'].includes(button.kind)?'tel':button.kind==='email'?'email':'url';
   const url=window.CardButtons?.href(button,card.dataset.localFileUrl||'');targetStatus.textContent=url?'Переход: '+url:button.kind==='file'&&!button.value?'Загрузите PDF ниже или укажите ссылку.':editor.dataset.templateMode==='true'&&!button.value?'Пустое поле заполнит пользователь шаблона.':'Укажите полный номер или корректную ссылку. Кнопка остаётся видимой во время ввода.';
  }
  const showFile=isButton()&&button.kind==='file'&&fileMedia;filePanel.hidden=!showFile;
  if(showFile&&fileMedia.parentElement!==filePanel)filePanel.append(fileMedia);else if(!showFile&&fileMedia?.parentElement===filePanel)fileParent.append(fileMedia);
  textPreview.readOnly=!editable;textPreview.maxLength=isTextBlock()?1000:80;
 }
 const geometry=section('Размер и положение',true);
 const blockTitle=control(geometry,'Заголовок блока','text',{maxlength:120},value=>window.CardBlockTitles?.set(selectedKey,value));
 const keepButtonHeight=cfg=>{if(isButton()&&!cfg.height)cfg.height=Math.round(element()?.offsetHeight||44);};
 const widthMode=select(geometry,'Адаптация ширины',[['','Как в оформлении'],['fill','Растянуть по ширине'],['percent','Доля ширины, %'],['fixed','Фиксированный размер, px']],value=>persistLayout((layout,cfg)=>{keepButtonHeight(cfg);if(value)cfg.widthMode=value;else delete cfg.widthMode;if(value==='fixed'&&selectedKey==='avatar'){window.CardLayout.preserveAvatarSize(card,layout);cfg.widthPx=layout.avatarWidth;}}));
 const width=range(geometry,'Ширина, %',5,100,value=>persistLayout((layout,cfg)=>{keepButtonHeight(cfg);cfg.widthMode='percent';cfg.widthPercent=value;}));
 const pixels=range(geometry,'Ширина, px',16,1200,value=>persistLayout((layout,cfg)=>{keepButtonHeight(cfg);cfg.widthMode='fixed';cfg.widthPx=value;if(selectedKey==='avatar')layout.avatarWidth=value;}));
 const height=range(geometry,'Высота, px · 0 = автоматически',0,720,value=>persistLayout((layout,cfg)=>{cfg.height=value;cfg.shape='auto';}));
 const mapHeight=range(geometry,'Высота карты, px',80,720,value=>persistLayout((layout,cfg)=>cfg.height=value));
 const shape=select(geometry,'Форма',[['auto','По содержимому'],['square','Квадрат'],['rounded','Скруглённый квадрат'],['circle','Круг'],['icon','Только значок']],value=>persistLayout((layout,cfg)=>{cfg.shape=value;cfg.height=0;}));
 const x=range(geometry,'Смещение X, %',-50,50,value=>persistLayout((layout,cfg)=>cfg.offsetX=value));
 const y=range(geometry,'Смещение Y, px',-240,240,value=>persistLayout((layout,cfg)=>cfg.offsetY=value));
 action(geometry,'Сбросить смещение',()=>persistLayout((layout,cfg)=>{delete cfg.offsetX;delete cfg.offsetY;}));
 const flow=section('Сетка и адаптация');
 const flowScope=node('p',{class:'inspector-hint'});flow.append(flowScope);
 const containerName=()=>isButton()||selectedKey==='contacts'?'contacts':'body';
 flow.append(node('p',{class:'inspector-hint'},'Ширина и высота каждой плитки настраиваются отдельно. Размеры соседних плиток при этом не меняются. Перетаскивайте кнопки для изменения порядка.'));
 const mode=select(flow,'Раскладка',[['','Как в оформлении'],['column','Вертикальный столбец'],['grid','Ряды с фиксированным числом колонок']],value=>persistLayout(layout=>{const name=containerName();layout.containers??={};if(value)layout.containers[name]={...layout.containers[name],mode:value,columns:layout.containers[name]?.columns||3,gap:layout.containers[name]?.gap??8};else{delete layout.containers[name];if(!Object.keys(layout.containers).length)delete layout.containers;}}));
 const columns=range(flow,'Количество колонок',1,6,value=>persistLayout(layout=>{const name=containerName();(layout.containers??={})[name]={...layout.containers[name],mode:layout.containers[name]?.mode==='tiles'?'tiles':'grid',columns:value};}));
 const gap=range(flow,'Расстояние между элементами, px',0,40,value=>persistLayout(layout=>{const name=containerName();(layout.containers??={})[name]={...(name==='body'?{mode:'grid',columns:3}:{}),...layout.containers[name],gap:value};}));
 const span=range(flow,'Занимать колонок',1,6,value=>persistLayout((layout,cfg)=>cfg.span=value));
 const textSection=section('Текст'),textTarget=select(textSection,'Текст элемента',[],()=>{textSelection=null;syncText();});

 const textPreview=node('textarea',{class:'inspector-text-selection',rows:'3',readonly:'','aria-label':'Выделите текст для оформления'});
 const textScope=node('p',{class:'inspector-text-scope','aria-live':'polite'});
 textSection.append(textPreview,textScope);textPreview.addEventListener('input',updateTextContent);
 function captureTextRange(){const start=Array.from(textPreview.value.slice(0,textPreview.selectionStart)).length,end=Array.from(textPreview.value.slice(0,textPreview.selectionEnd)).length;textSelection=start<end?{key:textTarget.value,start,end,text:textPreview.value}:null;syncText();}
 textPreview.addEventListener('select',captureTextRange);textPreview.addEventListener('keyup',captureTextRange);textPreview.addEventListener('mouseup',captureTextRange);
 const font=select(textSection,'Шрифт',Object.entries(window.CardTypography.fonts).map(([key,[title]])=>[key,title]),value=>textStyle({font:value}));
 const fontSize=range(textSection,'Размер текста, px',8,72,value=>textStyle({fontSize:value}));
 const color=control(textSection,'Цвет текста','color',{},value=>textStyle({color:value}));
 const align=select(textSection,'Выравнивание текста',[['left','Слева'],['center','По центру'],['right','Справа'],['justify','По ширине']],value=>textStyle({align:value}));
 const weight=select(textSection,'Начертание',[['normal','Обычный'],['bold','Жирный']],value=>textStyle({fontWeight:value}));
 const italic=select(textSection,'Наклон',[['normal','Прямой'],['italic','Курсив']],value=>textStyle({fontStyle:value}));
 action(textSection,'Применять ко всему тексту',()=>{textSelection=null;textPreview.setSelectionRange?.(0,0);syncText();});
 function textStyle(patch){
  const key=textTarget.value;if(!key)return;const data=read('typography_data');data.fields??={};const cfg=data.fields[key]??={};
  if(textSelection?.key===key&&!('align' in patch))cfg.runs=window.CardTypography.styleRange(cfg.runs,textSelection.start,textSelection.end,patch);
  else{Object.assign(cfg,patch);if(cfg.runs){cfg.runs=cfg.runs.map(run=>Object.fromEntries(Object.entries(run).filter(([name])=>!(name in patch)))).filter(run=>Object.keys(run).length>2);if(!cfg.runs.length)delete cfg.runs;}}
  field('typography_data').value=JSON.stringify(data);emit('typography_data');
 }
 function syncText(){
  const entry=window.CardTypography.nodes(card).find(entry=>entry.key===textTarget.value),text=entry?.el.textContent||'';
  if(textPreview.value!==text){textPreview.value=text;textSelection=null;}
  if(textSelection?.key!==textTarget.value||textSelection?.text!==text)textSelection=null;
  const base=read('typography_data').fields?.[textTarget.value]||{},run=textSelection?base.runs?.find(run=>run.start<=textSelection.start&&run.end>textSelection.start):null,cfg={...base,...run};
  font.value=cfg.font||'default';setRange(fontSize,cfg.fontSize||item()?.style?.fontSize||14);color.value=cfg.color||'#263342';align.value=base.align||'left';weight.value=cfg.fontWeight||'normal';italic.value=cfg.fontStyle||'normal';
  textScope.textContent=textSelection?'Выделено: «'+Array.from(text).slice(textSelection.start,textSelection.end).join('')+'»':textPreview.readOnly?'Весь текст · выделите слово или буквы выше':isTextBlock()?'Введите текст блока здесь. Выделите буквы для отдельного оформления.':'Введите название кнопки здесь. Выделите буквы для отдельного оформления.';
 }

 const icons=section('Значок',true),iconPreview=node('div',{class:'inspector-icon-preview','aria-label':'Предпросмотр значка'});body.prepend(icons);icons.append(iconPreview);
 const currentIcon=()=>{
  const icon={...window.ButtonIcon.defaults,...(isButton()?item()?.icon:read('button_settings')[selectedKey]?.icon)},size=isButton()?config(window.CardLayout.get(card)).iconSize:undefined;
  if(size)icon.size=Math.max(12,Math.min(48,size));return icon;
 };
 const chooseIcon=action(icons,'Выбрать / заменить значок',async()=>{
  const key=selectedKey,current=currentIcon();
  try{await window.IconSettings.open({item:{kind:isButton()?item().kind:key,value:item()?.value||'',label:item()?.label||labels[key]||''},icon:current,fallback:new URL('icons/link.svg',document.querySelector('script[src*="admin-card-inspector."]').src).href,uploadUrl:`/app/cards/${editor.dataset.cardId}/icons/upload`,csrf:field('csrfmiddlewaretoken').value,onChange:icon=>{if(selectedKey!==key)return;setIcon(icon||{source:'none',enabled:false});}});}catch{hint.textContent='Не удалось открыть библиотеку значков. Повторите попытку.';}
 });
 chooseIcon.setAttribute('aria-label','Выбрать / заменить значок');
 icons.append(node('p',{class:'inspector-hint'},'Выберите значок из библиотеки или загрузите свой с устройства.'));
 const iconSize=range(icons,'Размер значка, px',12,48,value=>setIcon({...currentIcon(),size:value}));
 const iconEffect=select(icons,'Эффект значка',[['none','Обычный'],['glass','Стекло']],value=>setIcon({...currentIcon(),effect:value}));
 const iconPosition=select(icons,'Положение значка',[['left','Слева'],['top','Сверху'],['right','Справа'],['bottom','Снизу']],value=>setIcon({...currentIcon(),position:value}));
 const iconMode=select(icons,'Цвет значка',[['theme','Цвет темы'],['text','Цвет текста'],['brand','Исходный цвет'],['custom','Свой цвет']],value=>setIcon({...currentIcon(),colorMode:value}));
 const iconColor=control(icons,'Свой цвет значка','color',{},value=>setIcon({...currentIcon(),colorMode:'custom',color:value}));
 const iconGap=range(icons,'Отступ значка, px',0,24,value=>setIcon({...currentIcon(),gap:value}));
 action(icons,'Удалить значок',()=>setIcon({source:'none',enabled:false}));
 function setIcon(icon){
  if(isButton()){window.CardBuilder.updateButton(Number(selectedKey.split(':')[1]),{icon});if(icon.size)persistLayout((layout,cfg)=>{cfg.iconSize=icon.size;if(cfg.shape==='icon')cfg.height=icon.size;});}
  else{const data=read('button_settings');(data[selectedKey]??={}).icon=icon;field('button_settings').value=JSON.stringify(data);emit('button_settings');if(!['save','primary'].includes(selectedKey))window.CardResponsive.setBlockIcon(card,selectedKey,icon,new URL('icons/link.svg',document.querySelector('script[src*="admin-card-inspector."]').src).href);}
  sync();
 }
 const appearance=section('Оформление'),styleControls=window.ButtonAppearance.controls(style=>{
  if(isButton())window.CardBuilder.updateButton(Number(selectedKey.split(':')[1]),{style});
  else if(selectedKey==='save'){const data=read('button_settings');(data[selectedKey]??={}).style=style;field('button_settings').value=JSON.stringify(data);emit('button_settings');}
  else if(element()?.classList.contains('block-collapsible')){const data=read('block_settings');(data[selectedKey]??={}).style=style;field('block_settings').value=JSON.stringify(data);emit('block_settings');}
  else persistLayout((layout,cfg)=>{cfg.style=style;delete cfg.backgroundColor;delete cfg.radius;});
 });appearance.append(styleControls.element);body.append(flow);
 const actions=node('div',{class:'inspector-actions'});body.prepend(actions);
 action(actions,'Добавить блок',()=>window.CardBuilder.choose());
 const deleteText=action(actions,'Удалить текстовый блок',()=>window.CardTextBlocks.remove(selectedKey));
 const copyBlock=action(actions,'Создать копированием',()=>window.CardTextBlocks.duplicate(selectedKey));
 const editContent=action(actions,'Редактировать содержимое',()=>{if(isButton())window.CardBuilder.choose('all',Number(selectedKey.split(':')[1]));else if(selectedKey==='save')window.CardActionButtons.open('save');else if(isTextBlock())window.CardTextBlocks.open(selectedKey);else if(isElement())window.CardElements?.open(element()?.closest('[data-layout-block]')?.dataset.layoutBlock);else if(['identity','bio'].includes(selectedKey))window.CardBuilder.profile();else if(['carousel','video','map','document'].includes(selectedKey))window.CardBuilder.openMedia(selectedKey);else if(selectedKey==='booking')window.CardBuilder.editBlock('booking');else if(selectedKey==='business')window.CardBuilder.features();else if(selectedKey==='daisy')window.CardBuilder.daisy();else if(['contacts','socials'].includes(selectedKey))window.CardBuilder.choose(selectedKey==='socials'?'social':'all');else editor.querySelector(`.builder-image-${selectedKey==='cover'?'header':selectedKey} input[type=file]`)?.click();});
 action(actions,'Сбросить размер и положение',()=>persistLayout((layout,cfg)=>{for(const key of ['width','height','iconSize','radius','shape','widthMode','widthPercent','widthPx','offsetX','offsetY','span','cells'])delete cfg[key];if(selectedKey==='avatar')delete layout.avatarWidth;}));
 const variantControl=styleControls.element.querySelector('[aria-label="Вид кнопки"]');if(variantControl){const label=variantControl.parentElement;label.textContent='Вид элемента';label.append(variantControl);variantControl.setAttribute('aria-label','Вид элемента');}
 for(const label of styleControls.element.children){if(label.tagName==='LEGEND')label.hidden=true;const input=label.querySelector?.('[aria-label="Размер текста"],[aria-label="Цвет текста"]');if(input)label.hidden=true;}
 function setRange(input,value){input.value=value;input.parentElement.querySelector('output').textContent=String(value);}
 function selectElement(el){if(!el)return;const nextKey=keyFor(el);if(selectedKey!==nextKey)textSelection=null;selectedKey=nextKey;window.CardLayout.select(card,el);sync();}
 function sync(){
  if(loading)return;loading=true;try{
   panel.hidden=editor.dataset.view==='preview';const el=element();body.hidden=!el;hint.textContent=el?'Изменения видны сразу. Сохраните визитку, чтобы записать их.':'Выберите блок или кнопку на визитке.';
   const choices=[...card.querySelectorAll('[data-layout-block],[data-layout-button],[data-layout-element]')].filter(el=>!el.hidden&&!el.closest('[hidden]'));
   const signature=choices.map(keyFor).join('|');
   if(selectionList.dataset.signature!==signature){selectionList.replaceChildren(node('option',{value:''},'Выделить элемент…'));for(const el of choices){const button=el.hasAttribute('data-layout-button'),key=keyFor(el);selectionList.append(node('option',{value:key},button?'Кнопка '+(Number(el.dataset.layoutButton)+1):el.hasAttribute('data-layout-element')?'Фото / файл / ссылка':blockLabel(key)));}selectionList.dataset.signature=signature;}
   selectionList.value=selectedKey;if(!el){if(fileMedia?.parentElement===filePanel)fileParent.append(fileMedia);return;}card.querySelectorAll('.size-selected').forEach(node=>node.classList.remove('size-selected'));el.classList.add('size-selected');heading.textContent=isButton()?'Кнопка '+(Number(selectedKey.split(':')[1])+1):isElement()?'\u042d\u043b\u0435\u043c\u0435\u043d\u0442':blockLabel(selectedKey);
   const layout=window.CardLayout.get(card),cfg=config(layout),container=layout.containers?.[containerName()]||{};
   window.CardBlockSettings?.enhance(blockTitle.parentElement.parentElement,isButton()||isElement()?'':selectedKey,{appearance:false});blockTitle.parentElement.hidden=isButton()||isElement();setValue(blockTitle,window.CardBlockTitles?.get(selectedKey)||'');
   syncContent();deleteText.hidden=copyBlock.hidden=!isTextBlock();editContent.hidden=isButton()||isTextBlock()||selectedKey==='save';if(isButton()||isTextBlock()||selectedKey==='save')textSection.open=true;
   widthMode.value=cfg.widthMode||'';setRange(width,cfg.widthPercent||cfg.width||100);setRange(pixels,cfg.widthPx||120);setRange(height,cfg.height||0);shape.value=cfg.shape||'auto';setRange(x,cfg.offsetX||0);setRange(y,cfg.offsetY||0);shape.parentElement.hidden=!isButton();
   height.parentElement.hidden=selectedKey==='map';mapHeight.parentElement.hidden=selectedKey!=='map';setRange(mapHeight,cfg.height||320);
   width.parentElement.hidden=widthMode.value!=='percent';pixels.parentElement.hidden=widthMode.value!=='fixed';
    mode.value=container.mode||'';setRange(columns,container.columns||3);setRange(gap,container.gap??8);setRange(span,cfg.span||1);
    mode.parentElement.hidden=columns.parentElement.hidden=span.parentElement.hidden=isButton()||selectedKey==='contacts';
    widthMode.parentElement.hidden=false;
    if(isButton()&&container.mode==='cells'){widthMode.parentElement.hidden=width.parentElement.hidden=pixels.parentElement.hidden=height.parentElement.hidden=x.parentElement.hidden=y.parentElement.hidden=true;}
    gap.parentElement.hidden=containerName()==='contacts'&&container.mode==='cells';
   flowScope.textContent=containerName()==='contacts'?'Контейнер контактных кнопок':'Контейнер блоков визитки';icons.hidden=isElement()||['cover','avatar','logo'].includes(selectedKey);
   const icon=currentIcon();iconEffect.value=icon.effect||'none';iconPosition.value=icon.position==='only'?'top':icon.position||'top';setRange(iconSize,icon.size||22);iconMode.value=icon.colorMode||'text';iconColor.value=icon.color||'#263342';iconColor.parentElement.hidden=iconMode.value!=='custom';setRange(iconGap,icon.gap??8);
   iconPreview.replaceChildren();if(window.ButtonIcon.create){const sample=window.ButtonIcon.create({kind:isButton()?item().kind:selectedKey,value:item()?.value||'',icon},new URL('icons/link.svg',document.querySelector('script[src*="admin-card-inspector."]').src).href);if(sample)iconPreview.append(sample);else iconPreview.textContent='Без значка';}
   const texts=window.CardTypography.nodes(card).filter(entry=>el===entry.el||el.contains(entry.el));const old=textTarget.value;
   if(textTarget.dataset.keys!==texts.map(entry=>entry.key).join('|')){textTarget.replaceChildren();for(const entry of texts)textTarget.append(node('option',{value:entry.key},entry.el.textContent.slice(0,45)||entry.key));textTarget.dataset.keys=texts.map(entry=>entry.key).join('|');if(texts.some(entry=>entry.key===old))textTarget.value=old;}
   textSection.hidden=!texts.length;syncText();
   const legacyOpacity=isButton()?read('block_settings')[el.closest('[data-layout-block]')?.dataset.layoutBlock]?.opacity:read('block_settings')[selectedKey]?.opacity;
   styleControls.set({...(legacyOpacity!==undefined?{backgroundOpacity:legacyOpacity}:{}),...(isButton()?item()?.style||{}:selectedKey==='save'?read('button_settings').save?.style||{}:el.classList.contains('block-collapsible')?read('block_settings')[selectedKey]?.style??cfg.style??{variant:'filled'}:cfg.style||{...(cfg.backgroundColor?{backgroundColor:cfg.backgroundColor}:{}),...(cfg.radius!==undefined?{radius:cfg.radius}:{})})});
  }finally{loading=false;}
 }
 function captureCanvasText(){
  const selection=window.getSelection?.();if(!selection||selection.isCollapsed||!selection.rangeCount){textSelection=null;syncText();return;}
  const range=selection.getRangeAt(0),entry=window.CardTypography.nodes(card).find(entry=>entry.el.contains(range.startContainer)&&entry.el.contains(range.endContainer));if(!entry)return;
  const el=entry.el.closest('[data-layout-button],[data-layout-block],[data-layout-element]');if(!el)return;selectElement(el);textTarget.value=entry.key;syncText();
  const prefix=range.cloneRange();prefix.selectNodeContents(entry.el);prefix.setEnd(range.startContainer,range.startOffset);
  const start=Array.from(prefix.toString()).length,end=start+Array.from(range.toString()).length;
  textSelection={key:entry.key,start,end,text:entry.el.textContent};textSection.open=true;syncText();
 }
 card.addEventListener('pointerup',captureCanvasText);card.addEventListener('keyup',captureCanvasText);
 selectionList.addEventListener('change',()=>{selectedKey=selectionList.value;selectElement(element());});
 editor.querySelector('.phone-preview').addEventListener('click',event=>{if(editor.dataset.view==='preview'||event.target.closest('.size-handle,[data-inline-media],.inline-remove-block,.inline-add-contact,input,select,textarea'))return;const el=event.target.closest('[data-layout-button],[data-layout-block],[data-layout-element]');if(!el)return;event.preventDefault();event.stopPropagation();selectElement(el);const target=window.CardTypography.nodes(card).find(entry=>entry.el===event.target||entry.el.contains(event.target));if(target){textTarget.value=target.key;textSection.open=true;syncText();}captureCanvasText();},true);
 card.addEventListener('card:selection',event=>{selectedKey=keyFor(event.detail.element);sync();});
 const schedule=()=>{if(queued)return;queued=true;queueMicrotask(()=>{queued=false;sync();});};form.addEventListener('input',schedule);card.addEventListener('card:layout-applied',schedule);form.addEventListener('card:editor-view',sync);
 window.CardInspector={select(key,index){selectElement(card.querySelector(index!==undefined?`[data-layout-button="${index}"]`:`[data-layout-block="${key}"]`));}};editor.querySelector('[data-edit-mode="advanced"]')?.click();sync();
})();
