/* Public viewing only: a launch parameter selects a card and never authorises edits. */
((root,factory)=>{const api=factory();if(typeof module==='object')module.exports=api;else{root.VisioooMax=api;api.init(root,document);}})(typeof window==='object'?window:globalThis,()=>{
 function cardId(value){const match=/^(?:card|share)_([a-f0-9]{32})$/i.exec(value||'');if(!match)return '';return match[1].toLowerCase().replace(/^(.{8})(.{4})(.{4})(.{4})(.{12})$/,'$1-$2-$3-$4-$5');}
 function launchParam(app){return typeof app?.initDataUnsafe?.start_param==='string'?app.initDataUnsafe.start_param:'';}
 function init(win,doc){
  const entry=doc.querySelector('[data-max-entry]'),app=win.WebApp;
  if(entry){const id=cardId(launchParam(app)),status=entry.querySelector('[data-max-entry-status]');
   if(id){const base=new URL(entry.dataset.maxCardBase,win.location.href);base.pathname=base.pathname.replace(/\/app\/?$/,'/cards/'+id);base.search=launchParam(app).startsWith('share_')?'?share=1':'';base.hash=win.location.hash;status.textContent='Открываем визитку…';win.location.replace(base.href);}
   else if(launchParam(app))status.textContent='Ссылка на визитку некорректна. Попросите владельца отправить её ещё раз.';
  }
  if(!app?.initData)return;
  if(new URL(win.location.href).searchParams.get('share')==='1')doc.querySelector('[data-max-rich-share]')?.scrollIntoView({block:'center'});
  doc.querySelectorAll('[data-max-share]').forEach(link=>{
   let prepared=null,busy=false;
   link.addEventListener('click',async event=>{
    const rich=!!link.dataset.maxPrepare;
    if(typeof app.shareMaxContent!=='function'&&!rich)return;
    event.preventDefault();if(busy)return;
    const status=doc.querySelector('[data-max-share-status]'),fallback=doc.querySelector('[data-max-share-fallback]'),start=doc.querySelector('[data-max-start-bot]');
    if(status)status.hidden=true;if(fallback)fallback.hidden=true;if(start)start.hidden=true;
    const notify=message=>{if(status){status.textContent=message;status.hidden=false;}};
    if(typeof app.shareMaxContent!=='function'){notify('Эта версия MAX не поддерживает отправку картинки. Обновите MAX или отправьте ссылкой.');if(fallback)fallback.hidden=false;return;}
    busy=true;link.setAttribute?.('aria-disabled','true');
    try{
     if(rich&&!prepared){
      link.textContent='Готовим карточку…';
      const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),20000);
      try{
       const response=await win.fetch(link.dataset.maxPrepare,{method:'POST',credentials:'omit',mode:'same-origin',redirect:'error',headers:{'Content-Type':'application/json'},body:JSON.stringify({initData:app.initData}),signal:controller.signal});
       let result;try{result=await response.json();}catch{throw Error('Не удалось подготовить карточку. Повторите попытку.');}
       if(!response.ok){if(start&&result.code==='start_bot')start.hidden=false;throw Error(result.error||'Не удалось подготовить карточку.');}
       if(typeof result.mid!=='string'||!result.mid||result.chatType!=='DIALOG')throw Error('Не удалось подготовить карточку.');
       prepared={mid:result.mid,chatType:'DIALOG'};
      }finally{clearTimeout(timer);}
      link.textContent='Выбрать получателя';notify('Карточка готова. Нажмите «Выбрать получателя», чтобы отправить картинку с кнопкой.');
      // MAX requires a user gesture: forwarding happens on the next click,
      // rather than after an asynchronous server request.
      return;
     }
     await app.shareMaxContent(prepared||{text:link.dataset.maxTitle,link:link.dataset.maxLink});
    }catch(error){
     if(rich&&!prepared)link.textContent='Подготовить карточку';
     notify(rich?(error.name==='AbortError'?'Подготовка заняла слишком много времени. Повторите попытку.':error.message):'Не удалось открыть отправку. Попробуйте отправить ссылкой.');
     if(fallback)fallback.hidden=false;
    }finally{busy=false;link.removeAttribute?.('aria-disabled');}
   });
  });
  doc.querySelectorAll('[data-max-start-bot]').forEach(link=>link.addEventListener('click',event=>{if(typeof app.openMaxLink==='function'){event.preventDefault();app.openMaxLink(link.href);}}));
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
