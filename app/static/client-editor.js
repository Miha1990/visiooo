/* Save text before a separate upload/reorder operation, retaining server versions. */
(() => {
  const form=document.getElementById('editor-form');if(!form)return;
  const fingerprint=()=>JSON.stringify([...new FormData(form)].filter(([key])=>!['draft_version','csrfmiddlewaretoken'].includes(key)));
  let saved=fingerprint(),busy=false,leaving=false;
  const approved=new WeakSet();
  const reveal=input=>{let parent=input?.parentElement;while(parent){if(parent.tagName==='DETAILS')parent.open=true;if(parent.tagName==='DIALOG'&&!parent.open)parent.showModal();parent=parent.parentElement;}input?.focus();};
  const showError=(text,input)=>{
    let notice=form.querySelector('[data-save-error]');if(!notice){notice=document.createElement('p');notice.dataset.saveError='';notice.className='editor-form-error';notice.setAttribute('role','alert');form.prepend(notice);}
    notice.textContent=text;reveal(input);notice.scrollIntoView({block:'center',behavior:'smooth'});
  };
  // Later handlers can cancel submission (for example an address confirmation).
  // Only release the unsaved-changes guard after the whole event is dispatched.
  form.addEventListener('submit',event=>{queueMicrotask(()=>{leaving=!event.defaultPrevented;});});
  form.addEventListener('input',event=>{leaving=false;event.target.setCustomValidity?.('');});
  const editor=form.closest('.editor');
  async function saveDraft(force=false){
    if(busy)return false;
    if(!force&&fingerprint()===saved)return true;
    if(!form.checkValidity()){reveal(form.querySelector(':invalid'));form.reportValidity();return false;}
    if(form.confirmAddress&&!form.confirmAddress())return false;
    busy=true;form.inert=true;
    try{
      const response=await fetch(form.action||location.href,{method:'POST',body:new FormData(form),headers:{Accept:'application/json'}}),result=await response.json();
      if(!response.ok||!result.version){
        const errors=result.errors||{};let first=null;
        for(const [name,items]of Object.entries(errors)){const input=form.elements.namedItem(name);if(input&&input.type!=='hidden'){input.setCustomValidity(items.map(item=>item.message).join(' '));first??=input;}}
        form.inert=false;showError(Object.values(errors).flat().map(item=>item.message).join(' ')||result.error||'Не удалось сохранить правки.',first);return false;
      }
      if(result.address)form.dispatchEvent(new CustomEvent('card:saved',{detail:result}));
      saved=fingerprint();if(form.dataset)delete form.dataset.pendingBuilder;editor.querySelectorAll('input[name="draft_version"]').forEach(input=>input.value=result.version);
      return true;
    }catch{form.inert=false;showError('Не удалось сохранить данные. Проверьте соединение и повторите. Введённые данные остались в форме.');return false;}
    finally{busy=false;form.inert=false;}
  }
  form.saveForPublication=()=>saveDraft(form.dataset?.pendingBuilder==='true');
  editor.querySelectorAll('form[enctype="multipart/form-data"],form[action*="/content-media"],form[action$="/avatar/remove"],form[action$="/publish"]').forEach(target=>{
    target.addEventListener('submit',async event=>{
      if(window.InlinePublication&&target.hasAttribute('data-inline-publication'))return;
      if(approved.has(target)){approved.delete(target);leaving=!target.hasAttribute('data-ajax-media');return;}
      if(fingerprint()===saved&&!(form.dataset?.pendingBuilder==='true'&&target.action?.endsWith('/publish'))){leaving=!target.hasAttribute('data-ajax-media');return;}
      event.preventDefault();if(busy)return;
      const submitter=event.submitter;target.inert=true;if(submitter)submitter.disabled=true;
      try{
        if(!await saveDraft(form.dataset?.pendingBuilder==='true'&&target.action?.endsWith('/publish'))){target.dispatchEvent(new Event('card:submit-failed'));return;}
        target.inert=false;if(submitter)submitter.disabled=false;
        approved.add(target);target.requestSubmit(submitter||undefined);
      }finally{target.inert=false;if(submitter)submitter.disabled=false;}
    });
  });
  window.addEventListener('beforeunload',event=>{if(!leaving&&fingerprint()!==saved){event.preventDefault();event.returnValue='';}});
})();
