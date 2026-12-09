/* Administrator workspace: preview scale and docked editing, without changing form ownership. */
(() => {
 const editor=document.querySelector('.editor[data-admin-editor="true"]'),form=document.getElementById('editor-form'),panel=editor?.querySelector('.admin-card-inspector'),host=editor?.querySelector('.inline-card-host'),frame=host?.querySelector('.device-preview-frame');
 if(!editor||!form||!panel||!host||!frame)return;
 const node=(tag,attrs={},text)=>{const el=document.createElement(tag);for(const [key,value]of Object.entries(attrs))el.setAttribute(key,value);if(text!==undefined)el.textContent=text;return el;};
 const action=(parent,text,fn)=>{const button=node('button',{type:'button',class:'button secondary'},text);button.addEventListener('click',fn);parent.append(button);return button;};
 const desktop=matchMedia('(min-width:901px) and (hover:hover) and (pointer:fine)'),stage=editor.querySelector('.builder-editor'),phone=frame.querySelector('.phone-preview');
 editor.classList.add('admin-workspace');
 const tools=node('section',{class:'admin-preview-tools','aria-label':'Настройки просмотра визитки'}),scroll=node('div',{class:'admin-preview-scroll'});
 stage.prepend(tools);frame.before(scroll);scroll.append(frame);
 const deviceControls=editor.querySelector('.device-preview-controls'),viewport=editor.querySelector('.inspector-viewport');
 if(deviceControls)tools.append(deviceControls);if(viewport)tools.append(viewport);
 const zoomLabel=node('label',{class:'admin-preview-zoom'},'Масштаб'),zoom=node('input',{type:'range',min:25,max:150,step:1,value:100,'aria-label':'Масштаб просмотра визитки'}),output=node('output',{'aria-live':'polite'},'100%');zoomLabel.append(zoom,output);tools.append(zoomLabel);
 let fitting=true,queued=false,stack=[];
 const notify=()=>form.dispatchEvent(new Event('card:preview-resize'));
 function applyZoom(value){const amount=Math.max(25,Math.min(150,Math.round(value)));zoom.value=amount;output.textContent=amount+'%';editor.style.setProperty('--admin-preview-zoom',amount/100);notify();}
 zoom.addEventListener('input',()=>{fitting=false;applyZoom(Number(zoom.value));});
 action(tools,'100%',()=>{fitting=false;applyZoom(100);});action(tools,'Вместить',()=>{fitting=true;update();});
 tools.append(node('p',{class:'admin-preview-help'},'Прокручивайте визитку внутри экрана. Масштаб меняет только просмотр.'));
 const menu=node('section',{class:'admin-card-menu','aria-label':'Настройки визитки'});menu.append(node('h2',{},'Визитка'));
 for(const [text,fn]of [['Добавить блок / элемент',()=>window.CardBuilder.choose()],['Имя и описание',()=>window.CardBuilder.profile()],['Фон визитки',()=>window.CardBuilder.openBackground()],['Оформление и настройки',()=>window.CardBuilder.openSettings()],['График работы',()=>window.CardBuilder.features()],['Главная кнопка и анимация',()=>window.CardBuilder.openActionSettings()]])action(menu,text,fn);
 if(editor.dataset.templateMode!=='true')action(menu,'Ссылка визитки',()=>window.CardBuilder.openAddress());
 action(menu,'Предпросмотр визитки',()=>window.CardBuilder.setView('preview'));
 panel.prepend(menu);
 function syncDock(){
  stack=stack.filter(dialog=>dialog.open);const top=stack.at(-1);
  for(const dialog of stack)dialog.dataset.dockCovered=String(dialog!==top);
  panel.classList.toggle('admin-menu-covered',Boolean(top));panel.inert=Boolean(top);
 }
 const modal=HTMLDialogElement.prototype.showModal;
 // Scope the shared entry point to this administrator editor, including dialogs
 // created and opened synchronously by the text and image editors.
 HTMLDialogElement.prototype.showModal=function(){
  if(desktop.matches&&this.matches('dialog.icon-picker'))editor.append(this);
  if(!desktop.matches||!editor.contains(this)||!this.matches('dialog.builder-dialog,dialog.avatar-crop-dialog,dialog.icon-picker'))return modal.call(this);
  const dialog=this;if(dialog.open)return;
  if(!dialog.dataset.workspaceBound){dialog.dataset.workspaceBound='true';dialog.addEventListener('close',()=>{dialog.classList.remove('admin-docked-dialog');delete dialog.dataset.dockCovered;syncDock();});}
  dialog.classList.add('admin-docked-dialog');dialog.dataset.dockCovered='false';
  // Keep inputs in their original forms: only the dialog's display mode changes.
  dialog.show();stack.push(dialog);syncDock();positionDock();
 };
 function positionDock(){
  if(!desktop.matches)return;const rect=panel.getBoundingClientRect();
  for(const [key,value]of Object.entries({left:rect.left,top:rect.top,width:rect.width,height:rect.height}))editor.style.setProperty('--admin-dock-'+key,value+'px');
 }
 function update(){
  queued=false;if(!desktop.matches)return;
  const bar=editor.querySelector('.builder-topbar'),top=Math.ceil(bar?.getBoundingClientRect().bottom||112)+12;
  editor.style.setProperty('--admin-workspace-top',top+'px');
  const active=editor.dataset.devicePreview==='true',width=active?parseFloat(frame.style.getPropertyValue('--device-width')):parseFloat(editor.style.getPropertyValue('--inspector-preview-width'))||390,height=active?parseFloat(frame.style.getPropertyValue('--device-height')):844;
  if(fitting)applyZoom(Math.min(100,(scroll.clientWidth-40)/(width+12)*100,(scroll.clientHeight-32)/(height+12)*100));
  editor.style.setProperty('--admin-unframed-height',Math.max(240,(scroll.clientHeight-32)/(Number(zoom.value)/100))+'px');positionDock();
 }
 const schedule=()=>{if(queued)return;queued=true;requestAnimationFrame(update);};
 editor.addEventListener('change',event=>{if(event.target.closest('.admin-preview-tools'))schedule();});
 document.addEventListener('keydown',event=>{if(event.key!=='Escape'||!stack.length||document.querySelector('dialog:modal'))return;event.preventDefault();const dialog=stack.at(-1);if(dialog.dispatchEvent(new Event('cancel',{cancelable:true})))dialog.close();});
 if(typeof ResizeObserver==='function'){const observer=new ResizeObserver(schedule);observer.observe(scroll);observer.observe(panel);const bar=editor.querySelector('.builder-topbar');if(bar)observer.observe(bar);}
 desktop.addEventListener('change',schedule);window.addEventListener('resize',schedule);form.addEventListener('card:editor-view',schedule);schedule();
})();
