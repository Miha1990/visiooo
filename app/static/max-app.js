/* Public viewing only: a launch parameter selects a card and never authorises edits. */
((root,factory)=>{const api=factory();if(typeof module==='object')module.exports=api;else{root.VisioooMax=api;api.init(root,document);}})(typeof window==='object'?window:globalThis,()=>{
 function cardId(value){const match=/^(?:card|share)_([a-f0-9]{32})$/i.exec(value||'');if(!match)return '';return match[1].toLowerCase().replace(/^(.{8})(.{4})(.{4})(.{4})(.{12})$/,'$1-$2-$3-$4-$5');}
 function launchParam(app){return typeof app?.initDataUnsafe?.start_param==='string'?app.initDataUnsafe.start_param:'';}
 const pendingKey='visiooo:max:pending-share';
 function pendingShare(win,app){
  try{
   const saved=JSON.parse(win.localStorage?.getItem(pendingKey)||'null'),remaining=saved?.expires-Date.now();
   if(saved?.user===String(app?.initDataUnsafe?.user?.id||'')&&remaining>0&&remaining<=900000&&cardId('share_'+saved.card))return 'share_'+saved.card;
  }catch{/* Storage is optional in embedded browsers. */}
  return '';
 }
 function rememberShare(win,app,link,clear=false){
  try{
   const path=new URL(link.dataset.maxPrepare,win.location.href).pathname,match=/^\/max\/cards\/([a-f0-9-]{36})\/share$/i.exec(path);
   const id=match?.[1].replace(/-/g,'');if(!id||!cardId('share_'+id))return;
   if(clear){const saved=JSON.parse(win.localStorage?.getItem(pendingKey)||'null');if(saved?.card===id)win.localStorage?.removeItem(pendingKey);}
   else win.localStorage?.setItem(pendingKey,JSON.stringify({card:id,user:String(app?.initDataUnsafe?.user?.id||''),expires:Date.now()+900000}));
  }catch{/* The direct card link remains usable when storage is disabled. */}
 }
 function init(win,doc){
  const entry=doc.querySelector('[data-max-entry]'),app=win.WebApp;
  if(entry){const param=launchParam(app)||(app?.initData?pendingShare(win,app):''),id=cardId(param),status=entry.querySelector('[data-max-entry-status]');
   if(id){const base=new URL(entry.dataset.maxCardBase,win.location.href);base.pathname=base.pathname.replace(/\/app\/?$/,'/cards/'+id);base.search=param.startsWith('share_')?'?share=1':'';base.hash=win.location.hash;status.textContent='Открываем визитку…';win.location.replace(base.href);}
   else if(launchParam(app))status.textContent='Ссылка на визитку некорректна. Попросите владельца отправить её ещё раз.';
  }
  if(!app?.initData)return;
  if(new URL(win.location.href).searchParams.get('share')==='1')doc.querySelector('[data-max-share]')?.scrollIntoView({block:'center'});
  doc.querySelectorAll('[data-max-share]').forEach(link=>{
   let prepared=null,busy=false,openedBot=false;
   link.addEventListener('click',async event=>{
    if(!link.dataset.maxPrepare)return;
    event.preventDefault();if(busy)return;
    const status=doc.querySelector('[data-max-share-status]'),start=doc.querySelector('[data-max-start-bot]');
    if(status)status.hidden=true;if(start)start.hidden=true;
    const notify=message=>{if(status){status.textContent=message;status.hidden=false;}};
    if(typeof app.shareMaxContent!=='function'){notify('Эта версия MAX не поддерживает отправку карточки. Обновите MAX и повторите попытку.');return;}
    busy=true;link.setAttribute?.('aria-disabled','true');
    try{
     if(!prepared){
      link.textContent='Готовим карточку…';
      const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),20000);
      try{
       const response=await win.fetch(link.dataset.maxPrepare,{method:'POST',credentials:'omit',mode:'same-origin',redirect:'error',headers:{'Content-Type':'application/json'},body:JSON.stringify({initData:app.initData}),signal:controller.signal});
       let result;try{result=await response.json();}catch{throw Error('Не удалось подготовить карточку. Повторите попытку.');}
       if(!response.ok){
        if(start&&result.code==='start_bot'){
         start.hidden=false;link.textContent='Продолжить отправку';
         notify('В чате с ботом нажмите «Начать». Затем вернитесь сюда и нажмите «Продолжить отправку».');
         if(!openedBot){
          openedBot=true;
          rememberShare(win,app,link);
          try{if(typeof app.openMaxLink==='function')app.openMaxLink(start.href);else win.location.href=start.href;}catch{/* The visible bot link remains usable. */}
         }
         return;
        }
        throw Error(result.error||'Не удалось подготовить карточку.');
       }
       if(typeof result.mid!=='string'||!result.mid||result.chatType!=='DIALOG')throw Error('Не удалось подготовить карточку.');
       prepared={mid:result.mid,chatType:'DIALOG'};
       rememberShare(win,app,link,true);
      }finally{clearTimeout(timer);}
      link.textContent='Отправить карточку';notify('Карточка готова. Нажмите «Отправить карточку» — MAX откроет выбор получателя.');
      link.scrollIntoView?.({block:'center',behavior:'smooth'});
      link.focus?.({preventScroll:true});
      // MAX requires a user gesture: forwarding happens on the next click,
      // rather than after an asynchronous server request.
      return;
     }
     // Invoke the Bridge directly in this click, before any asynchronous work.
     const sharing=app.shareMaxContent(prepared);
     link.textContent='Выберите получателя в MAX';
     let timer;
     try{
      const result=await Promise.race([sharing,new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error('MAX не подтвердил отправку. Если окно выбора не открылось, нажмите «Отправить карточку» ещё раз.')),60000);})]);
      if(result?.status==='shared')notify('Карточка отправлена.');
      else if(result?.status==='cancelled')notify('Отправка отменена. Можно выбрать получателя ещё раз.');
      else notify('Выберите получателя в открывшемся окне MAX.');
     }finally{clearTimeout(timer);link.textContent='Отправить карточку';}
    }catch(error){
     if(!prepared)link.textContent='Подготовить карточку';
     notify(error?.name==='AbortError'?'Подготовка заняла слишком много времени. Повторите попытку.':error?.message||'MAX не смог открыть отправку. Нажмите «Отправить карточку» ещё раз.');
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
