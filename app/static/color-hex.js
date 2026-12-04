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
  function scan(scope=doc){const colors=[...(scope.matches?.('input[type="color"]')?[scope]:[]),...scope.querySelectorAll('input[type="color"]')];for(const color of colors){
   if(!controls.has(color)&&!color.closest('[hidden]'))controls.set(color,bind(color,doc));
   controls.get(color)?.sync();
  }}
  const pending=new Set();let scheduled=false;
  function schedule(scope){if(!scope?.querySelectorAll)return;pending.add(scope);if(scheduled)return;scheduled=true;queueMicrotask(()=>{
   scheduled=false;const scopes=[...pending];pending.clear();
   for(const node of scopes)if(node.isConnected!==false&&!scopes.some(parent=>parent!==node&&parent.contains?.(node)))scan(node);
  });}
  scan();new MutationObserver(records=>{for(const record of records){
   if(record.type==='attributes')schedule(record.target);
   else for(const node of record.addedNodes)schedule(node);
  }}).observe(doc.body,{childList:true,subtree:true,attributes:true,attributeFilter:['open','hidden']});
  // Color events already synchronize their paired HEX input. Other controls can
  // change several colors programmatically; sync only their local form/panel.
  doc.addEventListener('input',event=>{if(event.target.matches?.('input[type="color"],.color-hex-control input'))return;schedule(event.target.closest?.('form,dialog,section'));});
 }
 return {normalize,bind,mount};
});
