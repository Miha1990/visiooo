/* Native color controls keep their existing handlers and gain a pasteable HEX field. */
((root,factory)=>{const api=factory();if(typeof module==='object')module.exports=api;else{root.ColorHex=api;api.mount(document);}})(typeof window==='object'?window:globalThis,()=>{
 function normalize(value){const match=String(value).trim().match(/^#?([0-9a-f]{6})$/i);return match?'#'+match[1].toLowerCase():null;}
 function bind(color,doc){
  const wrap=doc.createElement('span'),label=doc.createElement('span'),hex=doc.createElement('input');wrap.className='color-hex-control';label.textContent='HEX';
  hex.type='text';hex.maxLength=32;hex.pattern='#?[0-9a-fA-F]{6}';hex.required=true;hex.placeholder='#2457DB';hex.autocomplete='off';hex.spellcheck=false;hex.setAttribute('autocapitalize','characters');hex.setAttribute('aria-label',(color.getAttribute('aria-label')||'Цвет')+' HEX');
  wrap.append(label,hex);color.after(wrap);
  function sync(force=false){if(hex.disabled!==color.disabled)hex.disabled=color.disabled;if(force||doc.activeElement!==hex){hex.value=color.value.toUpperCase();hex.setCustomValidity('');hex.removeAttribute('aria-invalid');}}
  for(const type of ['input','change'])color.addEventListener(type,()=>sync(true));
  hex.addEventListener('input',()=>{
   const value=normalize(hex.value);hex.setCustomValidity(value?'':'Введите HEX из шести символов, например #2457DB.');hex.setAttribute('aria-invalid',String(!value));
   if(value){color.value=value;color.dispatchEvent(new Event('input',{bubbles:true}));color.dispatchEvent(new Event('change',{bubbles:true}));}
  });
  hex.addEventListener('blur',()=>{if(normalize(hex.value))sync(true);});
  hex.addEventListener('keydown',event=>{if(event.key==='Enter'){event.preventDefault();hex.reportValidity();}});
  sync();return {sync,hex};
 }
 function mount(doc){
  const controls=new WeakMap();
  function scan(){for(const color of doc.querySelectorAll('input[type="color"]')){
   if(!controls.has(color)&&!color.closest('[hidden]'))controls.set(color,bind(color,doc));
   controls.get(color)?.sync();
  }}
  scan();new MutationObserver(scan).observe(doc.body,{childList:true,subtree:true,attributes:true,attributeFilter:['open','hidden']});
  doc.addEventListener('input',()=>queueMicrotask(scan));
 }
 return {normalize,bind,mount};
});
