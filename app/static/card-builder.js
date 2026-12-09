/* Progressive customer UI. Existing forms keep server validation and upload/version handling. */
(() => {
  const editor=document.querySelector('.editor'),form=document.getElementById('editor-form'),config=document.getElementById('builder-options');
  if(!editor||!form||!config||typeof HTMLDialogElement==='undefined')return;
  const templateMode=editor.dataset.templateMode==='true';
  const options=JSON.parse(config.textContent),types=new Map(options.map(item=>[item.kind,item]));
  const source=form.elements.namedItem('button_items');if(!source)return;
  if(editor.querySelector('.contact-card')?.dataset.buttonLayout!=='tiles')form.dataset.pendingBuilder='true';
  let items;try{items=JSON.parse(source.value||'[]');}catch{return;}
  const daisySource=form.elements.namedItem('daisy_data');let daisy;try{daisy=JSON.parse(daisySource?.value||'{}');}catch{daisy={};}daisy={label:daisy.label??'Контакты',items:daisy.items||[]};let editingDaisy=false;
  const activeItems=()=>editingDaisy?daisy.items:items;
  const node=(tag,attrs={},text)=>{const el=document.createElement(tag);for(const [key,value]of Object.entries(attrs))el.setAttribute(key,value);if(text!==undefined)el.textContent=text;return el;};
  const button=(text,fn,cls='')=>{const el=node('button',{type:'button',class:cls},text);if(fn)el.addEventListener('click',fn);return el;};
  const field=name=>form.elements.namedItem(name);
  const removedSource=field('removed_blocks');
  let removed;try{removed=new Set(JSON.parse(removedSource?.value||'[]'));}catch{removed=new Set();}
  const iconBase=new URL('icons/',document.querySelector('script[src*="card-builder."]').src).href;
  const image=kind=>node('img',{src:iconBase+(types.get(kind)?.icon||'link')+'.svg',width:28,height:28,alt:''});
  const built=node('div',{class:'builder-editor'}),cover=node('div',{class:'builder-cover'}),identity=button('',()=>profile.showModal(),'builder-identity'),tiles=node('div',{class:'builder-tiles'}),rows=node('div',{class:'builder-rows'});
  identity.setAttribute('aria-label','Изменить имя, должность, компанию и информацию о себе');
  const socials=node('section',{class:'builder-socials'}),socialGrid=node('div',{class:'builder-social-grid'});
  socials.append(node('h2',{},'Соцсети и мессенджеры'),socialGrid);
  const oldChildren=[...form.children],sourceBox=node('div',{class:'builder-source',hidden:''});
  for(const child of oldChildren)sourceBox.append(child);form.append(sourceBox);form.noValidate=true;
  const mode=node('input',{type:'hidden',name:'builder_mode',value:'tiles'});form.append(mode);form.action=location.pathname;
  const errors=[...sourceBox.querySelectorAll('.errorlist')].map(el=>el.textContent.trim()).filter(Boolean);
  editor.prepend(built);built.append(cover,form);form.prepend(identity,tiles,rows,socials);
  const categoryNav=editor.querySelector('[data-template-categories]');if(categoryNav)built.prepend(categoryNav);
  const chatControls=editor.querySelector('[data-card-chat-controls]');if(chatControls)built.append(chatControls);
  const dialog=(title,parent=editor)=>{
    const el=node('dialog',{class:'builder-dialog','aria-label':title}),head=node('div',{class:'builder-dialog-head'});
    head.append(node('h2',{},title),button('Закрыть',()=>el.close(),'builder-close'));el.append(head);parent.append(el);
    window.DialogBackdrop?.bind(el);
    return el;
  };
  const profile=dialog('Информация о себе',form);
  for(const key of ['name','title','company','bio']){const input=field(key);if(input)profile.append(input.closest('div'));}
  profile.append(button('Готово',()=>{if(field('name').reportValidity())profile.close();},'button'));
  profile.addEventListener('keydown',event=>{if(event.key==='Enter'&&event.target.tagName==='INPUT'){event.preventDefault();if(field('name').reportValidity())profile.close();}});
  const settings=dialog('Оформление и настройки');
  const styling=editor.querySelector('#styling-fields');if(styling)settings.append(styling);
  const backgroundPanel=styling?.querySelector('[data-image-slot="background"]'),background=backgroundPanel?dialog('Фон визитки'):null;
  if(backgroundPanel){background.append(backgroundPanel);const input=backgroundPanel.querySelector('input[type=file]'),upload=backgroundPanel.querySelector('form[enctype]');input?.addEventListener('change',()=>{if(input.files.length)upload.requestSubmit();});}
  const templateLink=editor.querySelector('a[href$="/templates"]');if(templateLink)settings.append(templateLink);
  const saveTemplate=editor.querySelector('form[action*="/templates/from-card/"]');if(saveTemplate)settings.append(saveTemplate);
  const publish=dialog(templateMode?'Отправить в шаблоны':'Публикация визитки');const publishPanel=editor.querySelector('#publish-card');if(publishPanel)publish.append(publishPanel);
  const danger=editor.querySelector('.danger-zone');if(danger)settings.append(danger);
  const featureFields=sourceBox.querySelector('[data-card-feature-fields]'),features=dialog('График работы',form),featureSettings=dialog('Главная кнопка и анимация',form);
  if(featureFields){
    for(const name of ['action_kind','action_label','action_target','motion']){const input=field(name);if(input)featureSettings.append(input.closest('div'));}
    featureFields.querySelectorAll('h3').forEach(heading=>{if(!heading.textContent.startsWith('График'))heading.remove();});
    featureSettings.append(button('Оформить главную кнопку',()=>window.CardActionButtons.open('primary'),'button secondary'));featureSettings.append(button('Готово',()=>{const invalid=featureSettings.querySelector(':invalid');if(invalid)invalid.reportValidity();else featureSettings.close();},'button'));
    featureFields.open=true;features.append(featureFields,button('Готово',()=>{if(features.querySelector(':invalid'))features.querySelector(':invalid').reportValidity();else features.close();},'button'));
  }
  const actionKind=field('action_kind'),actionTarget=field('action_target');
  const actionHint=()=>{const phone=actionKind.value==='phone';actionTarget.type=phone?'tel':'text';actionTarget.inputMode=phone?'tel':'url';actionTarget.placeholder=phone?'+7 (928) 909-18-17':'t.me/username или example.com/booking';};
  actionKind?.addEventListener('change',actionHint);if(actionKind&&actionTarget)actionHint();
  const sources=new Map();
  for(const key of ['video','map','document']){
    const fields=sourceBox.querySelector(`fieldset:has([name="${({video:'video_url',map:'map_address',document:'pdf_label'})[key]}"])`);
    if(fields){const d=dialog(({video:'Видео и видеокарусель',map:'Адрес на карте',document:'Название файла'})[key],form);d.append(fields,button('Готово',()=>d.close(),'button'));if(key==='map'){
      const label=node('label',{},'Высота карты, px'),size=node('input',{type:'range',min:80,max:720,step:1,value:window.CardLayout.get(editor.querySelector('.contact-card')).blocks?.map?.height||320}),out=node('output',{},size.value);
      label.append(size,out);d.append(label);size.addEventListener('input',()=>{out.textContent=size.value;const card=editor.querySelector('.contact-card'),layout=window.CardLayout.get(card);((layout.blocks??={}).map??={}).height=Number(size.value);window.CardLayout.set(card,layout);field('layout_data').value=JSON.stringify(layout);field('layout_data').dispatchEvent(new Event('input',{bubbles:true}));});
      form.addEventListener('input',event=>{if(event.target.name==='layout_data'){size.value=window.CardLayout.get(editor.querySelector('.contact-card')).blocks?.map?.height||320;out.textContent=size.value;}});
    }sources.set(key,d);}
  }
  const media=new Map();
  editor.querySelectorAll('[data-builder-media]').forEach(section=>{const key=section.dataset.builderMedia,d=dialog(key==='carousel'?'Карусель фотографий':'Загрузить PDF');d.append(section);media.set(key,d);});
  const openMedia=key=>{const d=media.get(key)||sources.get(key);if(d)d.showModal();};
  // Place each real upload form in the visual hero, retaining CSRF and version fields.
  for(const slot of ['logo','header','avatar']){
    const panel=styling?.querySelector(`.image-panel[data-image-slot="${slot}"]`),upload=panel?.querySelector('form[enctype]');if(!upload)continue;
    const input=upload.querySelector('input[type=file]'),picture=panel.querySelector('.styling-thumbnail');
    upload.className='builder-image-upload builder-image-'+slot;upload.setAttribute('aria-label',({logo:'Логотип',header:'Обложка',avatar:'Фото профиля'})[slot]);
    const label=node('label',{for:input.id,class:'builder-image-control'});
    if(picture){const img=picture.cloneNode();img.removeAttribute('class');label.append(img);if(slot==='header')cover.style.backgroundImage=`url("${picture.src}")`;}
    else if(slot==='avatar')label.append(node('img',{class:'builder-avatar-symbol',src:iconBase+'avatar.svg',alt:''}));
    label.append(node('span',{class:'builder-image-label'},slot==='avatar'?'+':slot==='logo'?'+ Лого':'+ Обложка'));
    const hidden=node('div',{class:'builder-upload-fields'});while(upload.firstChild)hidden.append(upload.firstChild);upload.append(hidden,label);cover.append(upload);
    input.addEventListener('change',()=>{if(input.files.length)upload.requestSubmit();});
  }
  const chooser=dialog('Добавить блок'),search=node('input',{type:'search',placeholder:'Поиск блоков','aria-label':'Поиск блоков',class:'builder-search'}),choices=node('div');chooser.append(search,choices);
  const edit=dialog('Настройка кнопки',form),caption=node('textarea',{rows:2,maxlength:80,id:'builder-button-caption'}),target=node('input',{type:'text',maxlength:2048,id:'builder-button-target'}),targetLabel=node('label',{for:target.id},'URL'),error=node('p',{class:'builder-error',role:'alert'});
  edit.classList.add('builder-button-dialog');
  const editHead=edit.querySelector('.builder-dialog-head'),editClose=editHead.querySelector('.builder-close');
  editHead.querySelector('h2').hidden=true;editClose.textContent='×';editClose.classList.add('builder-button-close');editClose.setAttribute('aria-label','Закрыть настройки кнопки');
  const editSave=button('Сохранить',()=>{if(commit())edit.close();},'button builder-button-save');editSave.hidden=true;editHead.prepend(editSave);
  let editBaseline=null;
  const prefix=node('span',{class:'builder-target-prefix'}),targetRow=node('div',{class:'builder-target-row'}),targetHint=node('p',{class:'builder-target-hint'}),extension=node('input',{type:'text',inputmode:'numeric',maxlength:8,pattern:'[0-9]{0,8}',placeholder:'Добавочный номер',id:'builder-button-extension'}),extensionBox=node('div');
  targetRow.append(prefix,target);extensionBox.append(node('label',{for:extension.id},'Добавочный номер'),extension);
  edit.append(node('label',{for:caption.id},'Название кнопки'),caption,targetLabel,targetRow,targetHint,extensionBox,error);
  caption.insertAdjacentElement('afterend',node('p',{class:'helptext'},'Перенос строки — Shift+Enter. Пустое название оставляет только значок.'));
  const sizePanel=node('fieldset',{class:'builder-button-sizing'}),compact=node('input',{type:'checkbox',id:'builder-button-compact'}),iconSize=node('input',{type:'range',min:16,max:64,step:1,value:28,id:'builder-button-icon-size'}),sizeValue=node('output',{for:iconSize.id},'28 px'),compactLabel=node('label',{for:compact.id});
  compactLabel.append(compact,node('span',{},'Кнопка размером со значок'));
  sizePanel.append(node('legend',{},'Размер кнопки и значка'),compactLabel,node('label',{for:iconSize.id},'Размер значка'),iconSize,sizeValue,node('p',{class:'helptext'},'В компактном виде остаётся только значок. Название сохраняется и вернётся при увеличении кнопки.'));
  edit.append(sizePanel);
  iconSize.addEventListener('input',()=>{sizeValue.textContent=iconSize.value+' px';});
  const appearance=node('select',{id:'builder-button-appearance'});
  appearance.append(node('option',{value:'framed'},'Обычное оформление'),node('option',{value:'plain'},'Только логотип — без фона'));
  sizePanel.before(node('label',{for:appearance.id},'Оформление кнопки'),appearance,node('p',{class:'helptext'},'Без обрамления: только логотип, без фона, рамки и подписи. Название сохраняется.'));
  let editing=-1,kind='link',pendingPresentation=null;const lastStyled={button:null,daisy:null};
  let draftIcon=null,iconTimer,iconSerial=0;
  const iconRow=node('div',{class:'icon-settings-row'}),iconOpen=button('Изменить иконку',()=>openIconSettings(),'button secondary');iconRow.append(iconOpen);
  function iconItem(){return {kind,label:caption.value.trim(),value:kind==='email'?target.value.trim():window.CardButtons.normalize(kind,target.value)||target.value.trim(),...(draftIcon?{icon:draftIcon}:{})};}
  function previewIcon(){
    previewStyle();
  }
  async function prepareAutoIcon(){
    previewIcon();if(!draftIcon||draftIcon.source!=='auto')return;
    const serial=++iconSerial,name=window.ButtonIcon.detect(iconItem())[0];try{await window.ButtonIcon.resolve(name);if(serial===iconSerial&&edit.open)previewIcon();}catch{}
  }
  function saveIconSelection(config){
    draftIcon=config?structuredClone(config):null;iconSize.min=config?12:16;iconSize.max=config?48:64;if(config)iconSize.value=config.size;sizeValue.textContent=iconSize.value+' px';previewIcon();
  }
  async function openIconSettings(){
    iconOpen.disabled=true;
    try{const selection=await window.IconSettings.open({item:iconItem(),icon:draftIcon,fallback:iconBase+(types.get(kind)?.icon||'link')+'.svg',uploadUrl:editor.dataset.cardId?`/app/cards/${editor.dataset.cardId}/icons/upload`:null,csrf:field('csrfmiddlewaretoken').value,
      onChange:saveIconSelection});saveIconSelection(selection);}
    catch{error.textContent='Не удалось открыть настройки иконки. Обновите страницу и повторите.';}finally{iconOpen.disabled=false;}
  }
  target.addEventListener('input',()=>{clearTimeout(iconTimer);iconTimer=setTimeout(prepareAutoIcon,300);});
  iconSize.addEventListener('input',()=>{if(draftIcon){draftIcon.size=Number(iconSize.value);previewIcon();}});
  edit.addEventListener('close',()=>{clearTimeout(iconTimer);iconSerial++;source.dispatchEvent(new Event('input',{bubbles:true}));});
  const stylePreview=node('div',{class:'builder-button-preview',role:'img','aria-label':'Предпросмотр кнопки в реальном размере'}),previewRoot=stylePreview.attachShadow({mode:'open'});
  // Isolate the real card styles and markup from editor selectors and form handling.
  for(const sheet of document.querySelectorAll('link[rel="stylesheet"],style'))previewRoot.append(sheet.cloneNode(true));
  const previewRules=node('style',{},':host{display:block;overflow:auto;padding:16px 0;box-sizing:border-box}.preview-stage{display:flex;justify-content:center;align-items:center;width:max-content;min-width:100%;padding:0 4px;box-sizing:border-box}.preview-stage>.contact-card{margin:0!important;padding:0!important;border:0!important;border-radius:0!important;background:transparent!important;box-shadow:none!important;transform:none!important;overflow:visible!important}.preview-stage .builder-contact-buttons{display:block!important;width:100%!important;margin:0!important;padding:0!important}.preview-stage .builder-contact-button{pointer-events:none}');
  const previewStage=node('div',{class:'preview-stage',inert:''});previewRoot.append(previewRules,previewStage);editHead.after(stylePreview,iconRow);
  function editSignature(){return JSON.stringify([caption.value,target.value,extension.value,appearance.value,compact.checked,iconSize.value,draftIcon,visualStyle.get()]);}
  function refreshEditState(){editSave.hidden=editBaseline===null||editing>=0&&editSignature()===editBaseline;}
  function previewStyle(){
    const card=editor.querySelector('.contact-card'),actual=editing>=0?card?.querySelector(editingDaisy?`[data-daisy-index="${editing}"]`:`[data-layout-button="${editing}"]`):null,geometry=pendingPresentation?.geometry||{};
    const grid=actual?.parentElement||card?.querySelector('.builder-contact-buttons'),cell=window.CardResponsive?.gridMetrics(grid?.clientWidth||card?.clientWidth||320).cell||64;
    const wasCompact=geometry.shape==='icon',width=compact.checked?Number(iconSize.value):!wasCompact&&actual?.offsetWidth||geometry.widthMode==='fixed'&&geometry.widthPx||cell,height=compact.checked?Number(iconSize.value):!wasCompact&&actual?.offsetHeight||geometry.height||width;
    const previewCard=card.cloneNode(false);previewCard.removeAttribute('id');previewCard.removeAttribute('hidden');previewCard.dataset.buttonLayout='tiles';previewCard.style.setProperty('width',width+'px','important');previewCard.style.setProperty('max-width','none','important');
    const buttons=node('div',{class:'contact-actions builder-contact-buttons'}),sample=actual?.cloneNode(false)||node('a',{class:'builder-contact-button','data-layout-button':'0'});
    sample.classList.add('builder-contact-button');sample.removeAttribute('href');sample.removeAttribute('id');sample.dataset.layoutButton=String(Math.max(0,editing));sample.dataset.sizeShape=compact.checked?'icon':wasCompact?'square':geometry.shape||sample.dataset.sizeShape||'auto';sample.dataset.buttonAppearance=appearance.value;
    for(const [key,value]of Object.entries({width:width+'px',height:height+'px','max-width':'none','min-height':'0px',translate:'none'}))sample.style.setProperty(key,value,'important');
    sample.style.setProperty('--button-icon-size',iconSize.value+'px');
    const label=actual?.querySelector(':scope>span:not(.size-handle):not(.block-move-grip)')?.cloneNode(false)||node('span');label.hidden=!caption.value.trim();label.append(node('span',{class:'typography-text-content'},caption.value));sample.append(image(kind),label);
    if(draftIcon)window.ButtonIcon.apply(sample,iconItem(),iconBase+(types.get(kind)?.icon||'link')+'.svg');else{sample.classList.remove('has-button-icon');delete sample.dataset.iconPosition;}
    window.ButtonAppearance.apply(sample,visualStyle.get());buttons.append(sample);previewCard.append(buttons);previewStage.replaceChildren(previewCard);window.CardResponsive?.paintButtonContent(sample);refreshEditState();
  }
  const visualStyle=window.ButtonAppearance.controls(previewStyle);edit.insertBefore(visualStyle.element,sizePanel);caption.addEventListener('input',previewStyle);
  for(const type of ['input','change'])edit.addEventListener(type,previewStyle);
  const isPhone=()=>['phone','other_phone','whatsapp'].includes(kind);
  function formatPhone(raw){if(raw.startsWith('+')&&!raw.startsWith('+7'))return raw;let digits=raw.replace(/\D/g,'');if(raw.startsWith('+7')||digits.length>10&&/^[78]/.test(digits))digits=digits.slice(1);digits=digits.slice(0,10);if(!digits)return '';return '+7 ('+digits.slice(0,3)+(digits.length>=3?') ':'')+digits.slice(3,6)+(digits.length>6?'-':'')+digits.slice(6,8)+(digits.length>8?'-':'')+digits.slice(8,10);}
  function inputHint(){const rules=window.CardButtons.inputs[kind],full=/^(?:https?:\/\/|www\.)/i.test(target.value)||rules?.hosts.some(host=>target.value.toLowerCase().startsWith(host+'/'));prefix.textContent=rules?.prefix&&!full?rules.prefix:'';prefix.hidden=!prefix.textContent;
    const normalized=kind==='email'?'':window.CardButtons.normalize(kind,target.value);targetHint.textContent=kind==='whatsapp'&&normalized?'Ссылка: '+normalized:rules?.prefix&&normalized?'Ссылка: '+normalized:rules?'Укажите имя пользователя или вставьте ссылку на профиль этой соцсети.':'';
  }
  target.addEventListener('input',()=>{if(isPhone()){target.value=formatPhone(target.value);}else if(window.CardButtons.inputs[kind]?.prefix){target.value=target.value.replace(/\s/g,'').replace(/^@/,'');}error.textContent='';inputHint();});
  target.addEventListener('beforeinput',event=>{const cursor=target.selectionStart;if(!isPhone()||event.inputType!=='deleteContentBackward'||cursor!==target.selectionEnd||!cursor||/[0-9]/.test(target.value[cursor-1]))return;const digits=target.value.replace(/\D/g,''),index=target.value.slice(0,cursor).replace(/\D/g,'').length-1;event.preventDefault();target.value=index<1?'':formatPhone('+'+digits.slice(0,index)+digits.slice(index+1));target.dispatchEvent(new Event('input',{bubbles:true}));});
  target.addEventListener('paste',event=>{if(!isPhone())return;const pasted=event.clipboardData?.getData('text');if(!pasted)return;event.preventDefault();let raw=pasted.trim();if(kind==='whatsapp'){const url=window.CardButtons.normalize(kind,raw);if(url)raw='+'+new URL(url).pathname.slice(1);}target.value=formatPhone(raw);inputHint();});
  extension.addEventListener('input',()=>extension.value=extension.value.replace(/[^0-9]/g,''));
  const persist=()=>{source.value=JSON.stringify(items);if(daisySource){daisySource.value=JSON.stringify(daisy.items.length?daisy:{});daisySource.dispatchEvent(new Event('input',{bubbles:true}));}source.dispatchEvent(new Event('input',{bubbles:true}));draw();};
  function commit(){
    let value=target.value.trim(),label=caption.value.trim();
    if(!caption.reportValidity())return false;
    if(kind!=='email'&&(kind!=='file'||value))value=window.CardButtons.normalize(kind,value);
    if(kind==='file'&&target.value.trim()&&!value){error.textContent='Укажите корректный URL файла или загрузите PDF с устройства.';target.focus();return false;}
    const item={kind,label,value};const style=visualStyle.get();if(Object.keys(style).length)item.style=style;if(!extension.disabled&&extension.value)item.extension=extension.value;
    if(draftIcon)item.icon={...draftIcon,size:Number(iconSize.value)};
    if(appearance.value==='plain')item.appearance='plain';
    const href=window.CardButtons.href(item);
    if((kind!=='file'||value)&&!(templateMode&&!target.value.trim())){
      if(!href){error.textContent=isPhone()?'Укажите полный номер: +7 (___) ___-__-__.':kind==='email'?'Укажите адрес электронной почты.':window.CardButtons.inputs[kind]?'Проверьте имя пользователя или ссылку на выбранную соцсеть.':'Укажите ссылку, например google.com.';target.focus();return false;}
      if(href.startsWith('tel:'))value=item.value;
      else if(href.startsWith('mailto:'))value=href.slice(7);
      else{const host=new URL(href).hostname;if(!host.includes('.')&&host!=='localhost'&&!host.includes(':')){error.textContent='Укажите полный адрес сайта, например google.com.';return false;}value=href;}
    }
    item.value=value;
    const list=activeItems(),limit=editingDaisy?8:30,isNew=editing<0;
    if(editing<0){if(list.length>=limit){error.textContent='Можно добавить до '+limit+' кнопок.';return false;}list.push(item);editing=list.length-1;}
    else list[editing]=item;
    if(!editingDaisy){
      const preview=editor.querySelector('.contact-card'),layout=window.CardLayout.get(preview),config={...(isNew?pendingPresentation?.geometry:{}),...layout.buttons?.[editing],iconSize:Number(iconSize.value)};
      if(compact.checked){config.shape='icon';config.height=config.iconSize;delete config.width;}
      else if(config.shape==='icon'){config.shape='square';config.height=0;config.width=25;}
      (layout.buttons??={})[editing]=config;
      if(isNew&&(compact.checked||preview.dataset?.buttonLayout==='tiles')){const grid=preview.querySelector('.contact-actions.builder-contact-buttons');if(grid)window.CardResponsive?.enableCells(grid,layout);config.cells={width:1,height:1};((layout.containers??={}).contacts??={}).mode='cells';}
      if(layout.containers?.contacts?.mode==='cells')config.cells??={width:1,height:1};
      field('layout_data').value=JSON.stringify(layout);window.CardLayout.set(preview,layout);
    }
    if(isNew&&pendingPresentation&&Object.keys(pendingPresentation.typography).length){const input=field('typography_data');if(input){let data;try{data=JSON.parse(input.value||'{}');}catch{data={};}(data.fields??={})[(editingDaisy?'daisy.':'button.')+editing]=structuredClone(pendingPresentation.typography);input.value=JSON.stringify(data);input.dispatchEvent(new Event('input',{bubbles:true}));}}
    lastStyled[editingDaisy?'daisy':'button']=editing;
    persist();return true;
  }
  const fileUpload=button('Загрузить PDF с устройства',()=>{if(commit()){edit.close();openMedia('document');}},'builder-file-upload');edit.append(fileUpload);
  edit.addEventListener('keydown',event=>{if(event.key==='Enter'&&event.target.tagName==='INPUT'){event.preventDefault();if(commit())edit.close();}});
  const remove=button('Удалить блок',()=>{if(editingDaisy)window.CardTypography?.removeButton(form,editing,'daisy');if(!editingDaisy)window.CardLayout?.removeButton(form,editing);activeItems().splice(editing,1);lastStyled[editingDaisy?'daisy':'button']=null;persist();edit.close();},'builder-remove');edit.append(remove);
  const detachFile=button('Перенести элемент в отдельный блок',()=>{if(!commit())return;const id=detachFileButton(editing,{openEditor:false});if(id){edit.close();window.CardElements.open(id);}else error.textContent='Не удалось перенести элемент. В визитке доступно до 20 блоков.';},'button secondary');detachFile.hidden=true;edit.append(detachFile);
  function editButton(index,newKind){
    detachFile.hidden=editingDaisy;
    editing=index;kind=newKind||activeItems()[index]?.kind;const item=activeItems()[index],sameKind=item?.kind===kind;
    const list=activeItems(),preferred=index>=0?index:lastStyled[editingDaisy?'daisy':'button']??list.length-1,sourceIndex=list[preferred]?preferred:list.length-1;
    const previous=list[sourceIndex],sizes=window.CardLayout.get(editor.querySelector('.contact-card')).buttons||{};
    let typography;try{typography=JSON.parse(field('typography_data')?.value||'{}');}catch{typography={};}
    pendingPresentation=window.CardButtons.presentation(previous||{},editingDaisy?{}:sizes[sourceIndex]||{},typography.fields?.[(editingDaisy?'daisy.':'button.')+sourceIndex]||{},index>=0&&sameKind);
    caption.value=sameKind?item.label:types.get(kind).label;target.value=sameKind?item.value:'';error.textContent='';remove.hidden=index<0;
    appearance.value=pendingPresentation.item.appearance||'framed';visualStyle.set(pendingPresentation.item.style||{});
    sizePanel.hidden=editingDaisy;
    const currentSize=pendingPresentation.geometry;
    draftIcon=pendingPresentation.item.icon?structuredClone(pendingPresentation.item.icon):index<0?{...window.ButtonIcon.defaults}:null;
    if(draftIcon&&currentSize.iconSize)draftIcon.size=Math.max(12,Math.min(48,currentSize.iconSize));
    compact.checked=currentSize.shape==='icon';iconSize.min=draftIcon?12:16;iconSize.max=draftIcon?48:64;iconSize.value=draftIcon?.size||currentSize.iconSize||28;sizeValue.textContent=iconSize.value+' px';
    targetLabel.textContent=isPhone()?'Номер телефона':kind==='email'?'Электронная почта':window.CardButtons.inputs[kind]?.prefix?'Имя пользователя':kind==='file'?'URL файла (или загрузите PDF ниже)':'URL';
    target.type=isPhone()?'tel':'text';target.inputMode=isPhone()?'numeric':kind==='email'?'email':window.CardButtons.inputs[kind]?.prefix?'text':'url';target.autocapitalize='none';target.spellcheck=false;
    target.placeholder=isPhone()?'+7 (___) ___-__-__':kind==='email'?'mail@example.ru':window.CardButtons.inputs[kind]?.prefix?'username':'URL';
    extensionBox.hidden=!['phone','other_phone'].includes(kind);extension.disabled=extensionBox.hidden;extension.value=sameKind?item.extension||'':'';
    const rules=window.CardButtons.inputs[kind];if(sameKind&&isPhone()){const number=kind==='whatsapp'?window.CardButtons.normalize(kind,item.value):item.value;if(number){const raw=kind==='whatsapp'?'+'+new URL(number).pathname.slice(1):number;target.value=raw.startsWith('+7')?formatPhone(raw):raw;}}
    else if(sameKind&&rules?.prefix&&target.value.startsWith(rules.prefix)){const tail=target.value.slice(rules.prefix.length).replace(/\/$/,'');if(rules.pattern.test(tail))target.value=tail;}
    inputHint();
    fileUpload.hidden=kind!=='file'||!media.has('document');editBaseline=null;edit.showModal();prepareAutoIcon();editBaseline=editSignature();refreshEditState();
  }
  let choiceGroup='all',choiceIndex=-1;
  function choose(group='all',index=-1,inDaisy=false){editingDaisy=inDaisy;if(index>=0){editButton(index);return;}if(!inDaisy)form.dispatchEvent(new Event('card:begin-insert'));choiceGroup=group;choiceIndex=index;search.value='';filter();chooser.showModal();search.focus();}
  function filter(){
    const text=search.value.toLowerCase().trim();choices.replaceChildren();
    for(const group of ['Реквизиты','Дополнительный контент','Соцсети и мессенджеры']){
      if(choiceGroup==='social'&&group!=='Соцсети и мессенджеры')continue;
      if(choiceGroup==='primary'&&group==='Соцсети и мессенджеры')continue;
      const found=options.filter(item=>item.group===group&&(`${item.label} ${item.kind}`).toLowerCase().includes(text));if(!found.length)continue;
      const grid=node('div',{class:group==='Соцсети и мессенджеры'?'builder-choice-socials':'builder-choice-list'});choices.append(node('h3',{},group),grid);
      for(const item of found){const b=button('',()=>{chooser.close();editButton(choiceIndex,item.kind);},'builder-choice');b.append(image(item.kind),node('span',{},item.label));grid.append(b);}
    }
    if(!editingDaisy&&choiceGroup!=='social'&&choiceIndex<0&&window.CardTextBlocks&&'текстовый блок'.includes(text))choices.append(button('Текстовый блок',()=>{chooser.close();window.CardTextBlocks.add();},'builder-choice'));
    if(!editingDaisy&&choiceGroup!=='social'&&choiceIndex<0&&window.CardTextBlocks&&'раскрывающийся список'.includes(text))choices.append(button('Раскрывающийся список',()=>{chooser.close();window.CardTextBlocks.add('disclosure');},'builder-choice'));
    if(!editingDaisy&&choiceGroup!=='social'&&choiceIndex<0&&'блок документы pdf фото элементы'.includes(text))choices.append(button('Блок с элементами — PDF, фото и ссылки',()=>{chooser.close();window.CardTextBlocks.add('elements');},'builder-choice'));
    if(!editingDaisy&&choiceGroup!=='social'&&choiceIndex<0&&'кнопка из фото изображение бренд'.includes(text))choices.append(button('Кнопка из фото',()=>{chooser.close();window.CardElements?.addImageButton();},'builder-choice'));
    const extras=[['document','Документ PDF'],['carousel','Карусель фотографий'],['video','Видео и видеокарусель'],['map','Адрес на карте'],['business','График работы']].filter(([key,label])=>(media.has(key)||sources.has(key)||key==='business'&&featureFields)&&label.toLowerCase().includes(text));
    if(!editingDaisy&&choiceGroup!=='social'&&choiceIndex<0){choices.append(node('h3',{},'Другие блоки'));for(const [key,label]of [...extras,['booking','Запись — свободная дата и время'],['daisy','Ромашка — контакты по кругу']]){const choice=button('',()=>{chooser.close();form.dispatchEvent(new CustomEvent('card:insert-block',{detail:{key}}));if(key==='booking'){field('booking_enabled').value='True';field('booking_enabled').dispatchEvent(new Event('input',{bubbles:true}));window.CardBlockTitles?.enhance(booking);booking.showModal();}else if(key==='daisy')daisySettings.showModal();else if(key==='business')features.showModal();else openMedia(key);},'builder-choice builder-example-choice');choice.append(node('strong',{},label));const example=window.CardBlockExamples?.create(key);if(example)choice.append(example);choices.append(choice);}choices.append(button('Кнопка сохранения контакта',()=>{chooser.close();form.dispatchEvent(new CustomEvent('card:insert-block',{detail:{key:'save'}}));window.CardActionButtons.open('save');},'builder-choice'));choices.append(button('Оформление и настройки',()=>{chooser.close();settings.showModal();},'builder-choice'));}
    if(!editingDaisy&&choiceGroup!=='social'&&choiceIndex<0&&featureFields)choices.append(button('Главная кнопка и анимация',()=>{chooser.close();featureSettings.showModal();},'builder-choice'));
    if(!editingDaisy&&choiceGroup!=='social'&&choiceIndex<0){
      if(background&&'фон визитки изображение'.includes(text))choices.append(button('Фон визитки',()=>{chooser.close();background.showModal();},'builder-choice'));
      for(const [slot,label]of [['avatar','Фото профиля'],['header','Обложка'],['logo','Логотип']]){
        const input=cover.querySelector('.builder-image-'+slot+' input[type=file]');
        if(input&&label.toLowerCase().includes(text))choices.append(button(label,()=>{chooser.close();if(slot!=='logo')form.dispatchEvent(new CustomEvent('card:insert-block',{detail:{key:slot==='header'?'cover':slot}}));input.click();},'builder-choice'));
      }
    }
    if(!choices.childElementCount)choices.append(node('p',{},'Ничего не найдено. Попробуйте другое название.'));
  }
  search.addEventListener('input',filter);
  const daisySettings=dialog('Ромашка — контакты по кругу',form),daisyLabel=node('input',{type:'text',maxlength:40,id:'builder-daisy-label',value:daisy.label}),daisyGrid=node('div',{class:'builder-choice-socials'});
  daisySettings.append(node('label',{for:daisyLabel.id},'Надпись в центре'),daisyLabel,node('p',{},'До 8 кнопок вокруг центра. Каждую можно настроить отдельно: телефон, почта, ссылка или соцсеть.'),daisyGrid,button('Добавить кнопку вокруг центра',()=>{daisySettings.close();choose('all',-1,true);},'builder-file-upload'),button('Готово',()=>daisySettings.close(),'button'));
  daisyLabel.addEventListener('input',()=>{daisy.label=daisyLabel.value.trim();persist();});
  const daisySection=node('section',{class:'builder-palette'});daisySection.append(node('h2',{},'Ромашка'),button('Настроить контакты по кругу',()=>daisySettings.showModal(),'builder-content-row'));form.append(daisySection);
  function drawDaisy(){daisyGrid.replaceChildren();daisy.items.forEach((item,index)=>{const b=button('',()=>{daisySettings.close();choose('all',index,true);},'builder-choice');b.append(image(item.kind),node('span',{},item.label));daisyGrid.append(b);});}
  const palette=node('section',{class:'builder-palette','aria-label':'Цветовая гамма'}),accent=field('accent');
  palette.append(node('h2',{},'Цветовая гамма'));
  const swatches=node('div',{class:'builder-swatches'});
  const colors=[['#315948','Лесной'],['#2457db','Синий'],['#683db0','Фиолетовый'],['#a02c49','Ягодный'],['#985222','Терракотовый'],['#263342','Графитовый']];
  const paint=()=>{built.style.setProperty('--builder-accent',accent.value);swatches.querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',String(b.classList.contains('builder-swatch-custom')?!colors.some(([color])=>color===accent.value.toLowerCase()):b.dataset.color===accent.value.toLowerCase())));};
  for(const [color,name]of colors){const b=button('',()=>{accent.value=color;accent.dispatchEvent(new Event('input',{bubbles:true}));},'builder-swatch');b.dataset.color=color;b.style.background=color;b.setAttribute('aria-label',name);swatches.append(b);}
  palette.append(swatches);if(accent){
    const wrapper=accent.closest('div');wrapper.hidden=true;palette.append(wrapper);
    const custom=button('',null,'builder-swatch builder-swatch-custom');custom.setAttribute('aria-label','Свой цвет');custom.setAttribute('aria-haspopup','dialog');swatches.append(custom);
    const picker=window.CardColorPicker?.create(custom,accent,editor);custom.addEventListener('click',()=>{if(picker)picker.open();else accent.click();});
    accent.addEventListener('input',paint);paint();
  }
  window.CardTypography?.mount(editor,form,palette);
  const address=field('card_address'),addressSection=node('section',{class:'builder-address'}),availability=node('p',{'aria-live':'polite',class:'builder-address-status'});
  let addressDialog,linkInput;
  const openAddress=()=>{if(addressDialog){linkInput.value=document.getElementById('public-url').value;addressDialog.showModal();}};
  let checkTimer,checkSerial=0;
  addressSection.append(node('h2',{},'Назначить ссылку'));
  addressSection.hidden=templateMode;
  if(address&&!templateMode){const prefix=new URL(document.getElementById('public-url').value);prefix.pathname=prefix.pathname.slice(0,prefix.pathname.lastIndexOf('/')+1);
    addressDialog=dialog('Ссылка визитки',form);addressDialog.classList.add('builder-link-dialog');
    linkInput=node('input',{id:'card-link-url',readonly:'','aria-label':'Ссылка этой визитки',value:document.getElementById('public-url').value});
    const copyLink=button('Копировать ссылку',async()=>{try{await navigator.clipboard.writeText(linkInput.value);availability.textContent='Ссылка скопирована.';}catch{linkInput.focus();linkInput.select();availability.textContent='Скопируйте выделенную ссылку.';}},'button secondary');
    addressDialog.append(node('p',{},'У каждой визитки своя индивидуальная ссылка. Вы можете оставить этот адрес или выбрать свой.'),node('label',{for:linkInput.id},'Текущая ссылка'),linkInput,copyLink);
    address.placeholder='ivan-petrov';
    addressSection.append(node('label',{for:address.id},'Адрес визитки'),node('p',{class:'builder-address-prefix'},prefix.href),address,node('p',{},'Для нового адреса: 3–40 латинских букв, цифр или дефисов. Например, ivan-petrov.'),availability,
      node('p',{class:'builder-address-warning'},'Ссылка постоянная: изменение контактов не меняет её и QR-код. При смене адреса QR-код изменится, старая ссылка перестанет работать. Сменить адрес опубликованной визитки можно только с подтверждением.'));
    addressDialog.append(addressSection,button('Сохранить ссылку',async()=>{if(await form.saveForPublication?.())addressDialog.close();else if(!form.saveForPublication)form.requestSubmit();},'button'));
    form.addEventListener('card:saved',event=>{linkInput.value=event.detail.public_url;});
    address.addEventListener('input',()=>{field('address_confirmed').value='';delete form.dataset.approvedAddress;clearTimeout(checkTimer);const serial=++checkSerial;availability.textContent='Проверяем адрес…';
      checkTimer=setTimeout(async()=>{try{const url=new URL(editor.dataset.addressCheck,location.origin);url.searchParams.set('address',address.value.trim());const response=await fetch(url,{headers:{Accept:'application/json'}});if(!response.ok)throw Error();const result=await response.json();if(serial!==checkSerial)return;availability.textContent=result.message;availability.dataset.available=String(result.available);}catch{if(serial===checkSerial)availability.textContent='Проверим адрес при сохранении.';}},350);
    });
    form.confirmAddress=()=>{const value=address.value.trim(),current=editor.dataset.currentAddress;if(!value||value===current||form.dataset.approvedAddress===value)return true;
      if(!window.confirm('Сохранить постоянную ссылку '+prefix.href+value+'?\n\nПри смене адреса QR-код изменится. Старая ссылка и QR-код с ней перестанут открывать визитку. Скачайте новый QR-код и обновите прямые ссылки в NFC-метках. Изменения адреса вступят в силу сразу после сохранения.'))return false;
      field('address_confirmed').value='true';form.dataset.approvedAddress=value;return true;
    };
    form.addEventListener('card:saved',event=>{editor.dataset.currentAddress=event.detail.address;address.value=event.detail.address;field('address_confirmed').value='';delete form.dataset.approvedAddress;const publicInput=document.getElementById('public-url');publicInput.value=event.detail.public_url;editor.querySelectorAll('img[data-avatar-qr],.share-row img').forEach(img=>{if(img.hasAttribute('src'))img.src=img.src.split('?')[0]+'?v='+event.detail.version;});});
  }
  const themeSettings=dialog('Цвета и текст',form);themeSettings.append(palette,daisySection);
  settings.append(button('Цвета и текст',()=>{settings.close();themeSettings.showModal();},'builder-content-row'));
  if(templateMode)themeSettings.append(addressSection);
  function draw(){
    drawDaisy();
    identity.replaceChildren();
    for(const [key,label]of [['name','Имя'],['title','Должность'],['company','Компания'],['bio','О себе']]){
      const value=field(key)?.value.trim();identity.append(node('span',{class:'builder-identity-'+key},value&&value!=='Новая визитка'?value:label));
    }
    tiles.replaceChildren();rows.replaceChildren();socialGrid.replaceChildren();
    const primary=items.map((item,index)=>({item,index})).filter(({item})=>types.get(item.kind)?.group!=='Соцсети и мессенджеры');
    for(let i=0;i<primary.length;i++){
      const entry=primary[i],item=entry?.item,b=button('',()=>choose('all',entry?.index??-1),item?'builder-filled-button':'builder-add-button');
      b.setAttribute('aria-label',item?'Изменить: '+(item.label||types.get(item.kind).label):'Добавить контакт или ссылку');
      if(item)b.append(image(item.kind),node('span',{},item.label));else b.append(node('span',{'aria-hidden':'true'},'+'));
      (i<2?tiles:rows).append(b);
    }
    items.forEach((item,index)=>{if(types.get(item.kind)?.group!=='Соцсети и мессенджеры')return;
      const tile=button('',()=>choose('all',index),'builder-social-tile'),face=node('span',{class:'builder-social-face'});
      tile.setAttribute('aria-label','Изменить: '+(item.label||types.get(item.kind).label));face.append(image(item.kind));
      tile.append(face,node('span',{class:'builder-social-name'},item.label),node('span',{class:'builder-social-value'},item.value.replace(/^https?:\/\//,'')));socialGrid.append(tile);
    });
    socials.hidden=!socialGrid.childElementCount;
    daisySection.hidden=!daisy.items.length;
    for(const [key,label]of [['carousel','Карусель фотографий'],['video','Видео'],['map','Карта']]){
      const filled=key==='carousel'?Boolean(media.get(key)?.querySelector('figure')):Boolean(field(key==='video'?'video_url':'map_address')?.value.trim());
      if(filled)rows.append(button(label,()=>openMedia(key),'builder-content-row'));
    }
  }
  form.addEventListener('input',draw);
  form.addEventListener('submit',event=>{if(!form.checkValidity()){event.preventDefault();const invalid=form.querySelector(':invalid');const d=invalid?.closest('dialog');if(d&&!d.open)d.showModal();invalid?.reportValidity();}else if(form.confirmAddress&&!form.confirmAddress())event.preventDefault();});
  const saveChoices=dialog('Сохранить визитку');saveChoices.classList.add('builder-save-choices');
  const saveDraft=node('button',{type:'submit',form:form.id,name:'save_and_close',value:'yes',class:'button'},'Сохранить как черновик');
  saveChoices.append(node('p',{},templateMode?'Черновик скрыт от пользователей. Отправьте готовую визитку в каталог шаблонов.':'Черновик виден только вам. Публикация обновит визитку для посетителей, включая удаление фотографий.'),saveDraft,button(templateMode?'Отправить в шаблоны':'Опубликовать',()=>{saveChoices.close();publish.showModal();},'button'));
  saveDraft.addEventListener('click',()=>saveChoices.close());
  settings.append(button('Сохранение и публикация',()=>{settings.close();saveChoices.showModal();},'builder-content-row'));
  const topbar=node('nav',{class:'builder-topbar','aria-label':'Редактирование визитки'}),back=node('a',{href:templateMode?'/control/templates':'/app/cards','aria-label':'Назад'},'← Назад');
  back.addEventListener('click',event=>{if(event.button||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;if(form.hasUnsavedChanges?.()??form.dataset.pendingBuilder==='true'){event.preventDefault();saveChoices.showModal();}});
  topbar.append(back);editor.prepend(topbar);
  const saveTools=node('div',{class:'editor-save-tools'});
  saveTools.append(node('button',{type:'button','data-editor-undo':'',disabled:'','aria-label':'Отменить последнее действие',title:'Отменить (Ctrl+Z)'},'↶'),node('button',{type:'button','data-editor-redo':'',disabled:'','aria-label':'Повторить действие',title:'Повторить (Ctrl+Shift+Z)'},'↷'),node('span',{'data-save-status':'',role:'status','aria-live':'polite'},'Черновик сохранён'),node('button',{type:'button','data-save-draft':''},'Сохранить'));
  settings.append(saveTools);
  if(addressDialog){const linkButton=button('Ссылка',openAddress);linkButton.setAttribute('aria-label','Ссылка визитки');linkButton.title='Ссылка визитки';saveTools.append(linkButton);}
  const toolbar=node('div',{class:'builder-toolbar'}),addField=button('+ Добавить блок',()=>choose(),'builder-add-row'),preview=button('Предпросмотр',()=>setView(editor.dataset.view==='preview'?'edit':'preview'));
  toolbar.append(preview);editor.append(toolbar);form.append(addField);
  function setView(view){editor.dataset.view=view;preview.textContent=view==='preview'?'Редактировать':'Предпросмотр';form.dispatchEvent(new CustomEvent('card:editor-view',{detail:{view}}));}
  const returnToEdit=button('Вернуться к редактированию',()=>setView('edit'),'builder-preview-back');editor.querySelector('.preview-column')?.prepend(returnToEdit);
  for(const child of [...editor.children])if(![topbar,built,toolbar].includes(child)&&child.tagName!=='DIALOG'&&!child.classList.contains('editor-grid'))child.hidden=true;
  const oldColumn=editor.querySelector('.editor-form-column');if(oldColumn)oldColumn.hidden=true;
  editor.classList.add('card-builder-active');
  if(errors.length)built.prepend(node('p',{class:'builder-error',role:'alert'},errors.join(' ')));
  setView(editor.dataset.view||'edit');persist();
  function removeBlock(key,index){
    if(key==='booking'){field('booking_enabled').value='';booking.close();}
    if(key?.startsWith('text-')){window.CardTextBlocks?.remove(key);return;}
    if(['cover','avatar','logo'].includes(key)){
      styling?.querySelector(`[data-image-slot="${key==='cover'?'header':key}"] .avatar-remove`)?.requestSubmit();return;
    }
    if(index!==undefined){
      const i=Number(index);if(!Number.isInteger(i)||i<0||i>=items.length)return;
      window.CardLayout?.removeButton(form,i);items.splice(i,1);lastStyled.button=null;
    }else if(key==='daisy'){daisy.items=[];lastStyled.daisy=null;daisySettings.close();}
    else if(key==='carousel'||key==='document'){
      removed.add(key);if(removedSource)removedSource.value=JSON.stringify([...removed]);
      // Keep media nodes until the draft is saved so removal can be undone.

    }else{
      const names=key==='video'?['video_url','video_title','video_player']:key==='map'?['map_title','map_address','map_latitude','map_longitude','map_point_address']:key==='bio'?['bio']:key==='primaryAction'?['action_kind','action_label','action_target']:key==='business'?['work_status',...Array.from({length:7},(_,day)=>[`work_${day}_open`,`work_${day}_close`]).flat()]:[];
      for(const name of names){const input=field(name);if(input)input.value='';}
      if(key==='video'){if(field('video_items'))field('video_items').value='[]';window.CardVideos?.clear();}
    }
    const card=editor.querySelector('.contact-card'),layout=window.CardLayout?.get(card);
    if(layout&&index===undefined){if(layout.order)layout.order=layout.order.filter(item=>item!==key);if(layout.blocks)delete layout.blocks[key];if(key==='carousel')delete layout.carousel;field('layout_data').value=JSON.stringify(layout);window.CardLayout.set(card,layout);}
    for(const d of [sources.get(key),media.get(key),key==='business'?features:null,key==='primaryAction'?featureSettings:null])d?.close();
    persist();form.dispatchEvent(new Event('input',{bubbles:true}));
  }
  for(const [key,d]of [...sources,...media,['business',features],['daisy',daisySettings]])d.append(button('Удалить блок',()=>removeBlock(key),'builder-remove'));
  for(const [key,d]of [...sources,...media,['business',features],['daisy',daisySettings],['identity bio',profile],['primaryAction',featureSettings]])d.dataset.blockTitleEditor=key;
  const booking=dialog('Запись',form);booking.dataset.blockTitleEditor='booking';
  booking.append(node('p',{},'Клиент выбирает свободную дату и время прямо на визитке. Откройте расписание, добавьте окошки и включите онлайн-запись. Расписание общее для всех визиток аккаунта.'),node('a',{href:'/app/bookings',target:'_blank',rel:'noopener',class:'button secondary'},'Открыть расписание мастера'),button('Готово',()=>booking.close(),'button'),button('Удалить блок',()=>removeBlock('booking'),'builder-remove'));
  const blockEditors=new Map([['primaryAction',featureSettings],['booking',booking]]);
  for(const [key,label]of [['cover','Обложка'],['avatar','Фото профиля'],['logo','Логотип']]){
    const upload=cover.querySelector(`.builder-image-${key==='cover'?'header':key} input[type=file]`);if(!upload)continue;
    const d=dialog(label,form);d.dataset.blockTitleEditor=key;d.append(button('Изменить изображение',()=>upload.click(),'button secondary'),button('Готово',()=>d.close(),'button'));blockEditors.set(key,d);
    if(key==='cover')d.append(button('Расположить фото в рамке',()=>window.CardCoverPosition?.open(),'button secondary'));
    if(key==='avatar')d.append(button('Изменить ракурс фото',()=>window.CardAvatarCrop?.open(),'button secondary'));
    if(key==='avatar'){
      const inputs=new Map(),card=editor.querySelector('.contact-card');
      const sync=()=>{const layout=window.CardLayout.get(card),photo=card.querySelector('.contact-avatar:not(.avatar-photo)');for(const [name,input]of inputs)input.value=name==='width'?layout.avatarWidth||photo?.offsetWidth||96:name==='height'?layout.blocks?.avatar?.height||photo?.offsetHeight||96:layout.blocks?.avatar?.radius??Math.round(parseFloat(getComputedStyle(photo).borderTopLeftRadius)||0);};
      for(const [name,title,min,max]of [['width','Ширина блока фото, px',44,720],['height','Высота блока фото, px',44,720],['radius','Скругление блока фото, px',0,180]]){
        const label=node('label',{},title),input=node('input',{type:'number',min,max,step:1,'aria-label':title});inputs.set(name,input);label.append(input);d.append(label);
        input.oninput=()=>{if(!input.value||!input.checkValidity())return;const layout=window.CardLayout.get(card);window.CardLayout.preserveAvatarSize(card,layout);if(name==='width')layout.avatarWidth=Number(input.value);else{const config=(layout.blocks??={}).avatar??={};config[name]=Number(input.value);if(name==='radius')delete config.shape;}window.CardLayout.set(card,layout);field('layout_data').value=JSON.stringify(layout);field('layout_data').dispatchEvent(new Event('input',{bubbles:true}));};
      }
      d.append(node('p',{class:'helptext'},'Задайте размер блока, затем нажмите «Изменить ракурс фото», чтобы двигать и масштабировать фотографию внутри рамки.'));
      d.addEventListener('toggle',()=>{if(d.open)sync();});
    }
    if(key==='avatar'){const align=node('select',{'aria-label':'Расположение фото профиля'});for(const [value,title]of [['left','Слева'],['center','По центру'],['right','Справа']])align.append(node('option',{value},title));const label=node('label',{},'Расположение фото вне шапки');label.append(align);d.append(label);align.onchange=()=>{const card=editor.querySelector('.contact-card'),layout=window.CardLayout.get(card);layout.avatarAlign=align.value;window.CardLayout.set(card,layout);field('layout_data').value=JSON.stringify(layout);field('layout_data').dispatchEvent(new Event('input',{bubbles:true}));};d.addEventListener('toggle',()=>{if(d.open)align.value=window.CardLayout.get(editor.querySelector('.contact-card')).avatarAlign||'left';});}
  }
  for(const [key,label]of [['contacts','Контакты'],['socials','Соцсети']]){
    const d=dialog(label,form);d.dataset.blockTitleEditor=key;d.append(button('Добавить контакт или ссылку',()=>{d.close();choose(key==='socials'?'social':'all');},'button secondary'),button('Готово',()=>d.close(),'button'));blockEditors.set(key,d);
  }
  featureSettings.append(button('Удалить главную кнопку',()=>removeBlock('primaryAction'),'builder-remove'));
  form.addEventListener('card:restore',()=>{
    items=JSON.parse(source.value||'[]');const data=JSON.parse(daisySource?.value||'{}');daisy={label:data.label??'Контакты',items:data.items||[]};
    removed=new Set(JSON.parse(removedSource?.value||'[]'));lastStyled.button=null;lastStyled.daisy=null;editing=-1;draw();
  });
  form.addEventListener('card:saved',()=>{
    if(removed.has('carousel')){editor.querySelectorAll('.carousel-slide').forEach(el=>el.remove());media.get('carousel')?.querySelectorAll('figure').forEach(el=>el.remove());}
    if(removed.has('document')&&![...items,...daisy.items].some(item=>item.kind==='file'&&!item.value))editor.querySelector('[data-document-link]')?.removeAttribute('href');
    removed.clear();if(removedSource)removedSource.value='[]';
  });
  function detachFileButton(index,options={}){
    if(!items[index])return null;
    return window.CardElements?.fromButton(structuredClone(items[index]),{...options,index});
  }
  window.CardBuilder={settingsPanel:settings,openAddress,duplicateButtons(indices){if(items.length+indices.length>30||indices.some(index=>!items[index]))return null;const result=indices.map(index=>{const next=items.length;items.push(structuredClone(items[index]));return next;});persist();return result;},openSettings:()=>settings.showModal(),openActionSettings:()=>featureSettings.showModal(),openBackground:()=>background?.showModal(),detachFileButton,addAt(){choose();},getButton:index=>structuredClone(items[index]),updateButton(index,patch){if(!items[index])return;items[index]={...items[index],...patch};lastStyled.button=index;persist();},choose,openMedia,editBlock:key=>{const d=blockEditors.get(key);if(d){window.CardBlockTitles?.enhance(d);d.showModal();}},setView,removeBlock,isRemoved:key=>removed.has(key),profile:()=>profile.showModal(),daisy:()=>daisySettings.showModal(),features:()=>features.showModal()};
  if(!templateMode&&new URLSearchParams(location.search).get('link')==='1')requestAnimationFrame(openAddress);
})();
