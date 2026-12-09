/* Public viewing only: a launch parameter selects a card and never authorises edits. */
((root,factory)=>{const api=factory();if(typeof module==='object')module.exports=api;else{root.VisioooMax=api;api.init(root,document);}})(typeof window==='object'?window:globalThis,()=>{
 function cardId(value){const match=/^card_([a-f0-9]{32})$/i.exec(value||'');if(!match)return '';return match[1].toLowerCase().replace(/^(.{8})(.{4})(.{4})(.{4})(.{12})$/,'$1-$2-$3-$4-$5');}
 function launchParam(app){return typeof app?.initDataUnsafe?.start_param==='string'?app.initDataUnsafe.start_param:'';}
 function init(win,doc){
  const entry=doc.querySelector('[data-max-entry]'),app=win.WebApp;
  if(entry){const id=cardId(launchParam(app)),status=entry.querySelector('[data-max-entry-status]');
   if(id){const base=new URL(entry.dataset.maxCardBase,win.location.href);base.pathname=base.pathname.replace(/\/app\/?$/,'/cards/'+id);base.search='';base.hash=win.location.hash;status.textContent='Открываем визитку…';win.location.replace(base.href);}
   else if(launchParam(app))status.textContent='Ссылка на визитку некорректна. Попросите владельца отправить её ещё раз.';
  }
  if(!app?.initData)return;
  doc.querySelectorAll('[data-max-share]').forEach(link=>link.addEventListener('click',async event=>{
   if(typeof app.shareMaxContent!=='function')return;
   event.preventDefault();const status=doc.querySelector('[data-max-share-status]'),fallback=doc.querySelector('[data-max-share-fallback]');
   if(status)status.hidden=true;if(fallback)fallback.hidden=true;
   try{await app.shareMaxContent({text:link.dataset.maxTitle,link:link.dataset.maxLink});}
   catch{if(status){status.textContent='Не удалось открыть отправку. Попробуйте отправить ссылкой.';status.hidden=false;}if(fallback)fallback.hidden=false;}
  }));
  doc.querySelectorAll('[data-max-browser]').forEach(link=>link.addEventListener('click',event=>{if(typeof app.openLink==='function'){event.preventDefault();app.openLink(link.href);}}));
  doc.querySelectorAll('a[data-save-contact],a[download]').forEach(link=>link.addEventListener('click',async event=>{
   if(typeof app.downloadFile!=='function')return;
   const url=new URL(link.href,win.location.href);if(url.protocol!=='https:')return;
   event.preventDefault();const file=link.hasAttribute('data-save-contact')?'contact.vcf':link.getAttribute('download')||url.pathname.split('/').pop()||'file';
   try{await app.downloadFile(url.href,file);}catch{win.location.href=url.href;}
  }));
 }
 return {cardId,launchParam,init};
});
