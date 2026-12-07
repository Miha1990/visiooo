/* Logical screen sizes, shared with the Playwright device registry:
 * https://github.com/microsoft/playwright/blob/main/packages/isomorphic/deviceDescriptorsSource.json
 * This changes the editor viewport, never the saved card layout. */
((root,factory)=>{
 const api=factory();if(typeof module==='object')module.exports=api;else{root.CardDevicePreview=api;api.mount(document,root);}
})(typeof window==='object'?window:globalThis,()=>{
 const devices=Object.freeze([
  {id:'galaxy-s24',name:'Samsung Galaxy S24',width:360,height:780},
  {id:'iphone-se',name:'iPhone SE (2022)',width:375,height:667},
  {id:'iphone-13',name:'iPhone 13 / 14',width:390,height:844},
  {id:'iphone-15',name:'iPhone 15 / 16',width:393,height:852},
  {id:'iphone-16-pro',name:'iPhone 16 Pro',width:402,height:874},
  {id:'pixel-7',name:'Google Pixel 7',width:412,height:915},
  {id:'iphone-15-pro-max',name:'iPhone 15 Pro Max',width:430,height:932},
  {id:'iphone-16-pro-max',name:'iPhone 16 Pro Max',width:440,height:956},
  {id:'galaxy-a55',name:'Samsung Galaxy A55',width:480,height:1040}
 ].map(Object.freeze));
 const key='visiooo.card-preview-device',fallback='iphone-13';
 const device=id=>devices.find(item=>item.id===id);
 function mount(doc,win){
  const editor=doc.querySelector('.card-builder-active'),preview=editor?.querySelector('.phone-preview'),form=doc.getElementById('editor-form');
  if(!editor||!preview||!form||editor.dataset.devicePreviewReady==='true')return null;
  editor.dataset.devicePreviewReady='true';
  const node=(tag,attrs={},text)=>{const el=doc.createElement(tag);for(const [name,value]of Object.entries(attrs))el.setAttribute(name,value);if(text!==undefined)el.textContent=text;return el;};
  const controls=node('section',{class:'device-preview-controls','aria-label':'Предпросмотр на телефоне'}),label=node('label',{},'Экран телефона'),select=node('select',{'aria-label':'Модель телефона для предпросмотра'});
  select.append(node('option',{value:'none'},'Без устройства'));
  for(const item of devices)select.append(node('option',{value:item.id},`${item.name} · ${item.width} × ${item.height}`));
  label.append(select);controls.append(label,node('p',{},'Выберите телефон и прокручивайте визитку внутри его экрана.'));editor.prepend(controls);
  const frame=node('div',{class:'device-preview-frame'});preview.before(frame);frame.append(preview);
  const oldViewport=editor.querySelector('.inspector-viewport'),oldHidden=Boolean(oldViewport?.hidden),desktop=win.matchMedia('(min-width:901px) and (hover:hover) and (pointer:fine)');
  let selected=fallback;
  try{const saved=win.localStorage.getItem(key);if(saved==='none'||device(saved))selected=saved;}catch{}
  select.value=selected;
  function apply(){
   const current=device(select.value),active=desktop.matches&&Boolean(current);
   controls.hidden=!desktop.matches;editor.dataset.devicePreview=String(active);
   if(oldViewport)oldViewport.hidden=active||oldHidden;
   if(current){frame.style.setProperty('--device-width',current.width+'px');frame.style.setProperty('--device-height',current.height+'px');frame.setAttribute('aria-label','Экран '+current.name);}
   // The existing editor owns selection, handles and widget geometry.
   form.dispatchEvent(new win.Event('card:preview-resize'));
  }
  select.addEventListener('change',()=>{if(select.value!=='none'&&!device(select.value))select.value=fallback;try{win.localStorage.setItem(key,select.value);}catch{}apply();});
  desktop.addEventListener('change',apply);apply();
  return {select,controls,frame};
 }
 return {devices,mount};
});
