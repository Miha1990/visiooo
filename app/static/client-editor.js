/* Save text before a separate upload/reorder operation, retaining server versions. */
(() => {
  const form=document.getElementById('editor-form');if(!form)return;
  const fingerprint=()=>JSON.stringify([...new FormData(form)].filter(([key])=>!['draft_version','csrfmiddlewaretoken'].includes(key)));
  let saved=fingerprint(),busy=false,leaving=false;
  const editor=form.closest('.editor'),status=editor.querySelector('[data-save-status]'),saveButton=editor.querySelector('[data-save-draft]');
  let failed=false;
  const dirty=()=>fingerprint()!==saved||form.dataset?.pendingBuilder==='true';
  form.hasUnsavedChanges=dirty;
  const paintStatus=()=>{const unsaved=dirty();if(status){status.textContent=busy?'Сохраняем…':failed?'Не сохранено':unsaved?'Есть изменения':'Черновик сохранён';status.dataset.state=busy?'saving':failed?'error':unsaved?'dirty':'saved';}if(saveButton)saveButton.disabled=busy||!unsaved;};
  let statusQueued=false;
  const changed=()=>{leaving=false;failed=false;if(statusQueued)return;statusQueued=true;queueMicrotask(()=>{statusQueued=false;paintStatus();});};
  const approved=new WeakSet();
  const reveal=input=>{let parent=input?.parentElement;while(parent){if(parent.tagName==='DETAILS')parent.open=true;if(parent.tagName==='DIALOG'&&!parent.open)parent.showModal();parent=parent.parentElement;}input?.focus();};
  const showError=(text,input)=>{
    let notice=form.querySelector('[data-save-error]');if(!notice){notice=document.createElement('p');notice.dataset.saveError='';notice.className='editor-form-error';notice.setAttribute('role','alert');form.prepend(notice);}
    notice.textContent=text;reveal(input);notice.scrollIntoView({block:'center',behavior:'smooth'});
    failed=true;paintStatus();
  };
  // Later handlers can cancel submission (for example an address confirmation).
  // Only release the unsaved-changes guard after the whole event is dispatched.
  form.addEventListener('submit',event=>{queueMicrotask(()=>{leaving=!event.defaultPrevented;});});
  form.addEventListener('input',event=>{leaving=false;event.target.setCustomValidity?.('');});
  form.addEventListener('input',changed);form.addEventListener('change',changed);
  async function saveDraft(force=false){
    if(busy)return false;
    if(!force&&fingerprint()===saved)return true;
    if(!form.checkValidity()){reveal(form.querySelector(':invalid'));form.reportValidity();return false;}
    if(form.confirmAddress&&!form.confirmAddress())return false;
    busy=true;failed=false;form.inert=true;paintStatus();
    try{
      const response=await fetch(form.action||location.href,{method:'POST',body:new FormData(form),headers:{Accept:'application/json'}}),result=await response.json();
      if(!response.ok||!result.version){
        const errors=result.errors||{};let first=null;
        for(const [name,items]of Object.entries(errors)){const input=form.elements.namedItem(name);if(input&&input.type!=='hidden'){input.setCustomValidity(items.map(item=>item.message).join(' '));first??=input;}}
        form.inert=false;showError(Object.values(errors).flat().map(item=>item.message).join(' ')||result.error||'Не удалось сохранить правки.',first);return false;
      }
      form.dispatchEvent(new CustomEvent('card:saved',{detail:result}));
      saved=fingerprint();if(form.dataset)delete form.dataset.pendingBuilder;editor.querySelectorAll('input[name="draft_version"]').forEach(input=>input.value=result.version);
      const notice=form.querySelector('[data-save-error]');if(notice)notice.remove();
      return true;
    }catch{form.inert=false;showError('Не удалось сохранить данные. Проверьте соединение и повторите. Введённые данные остались в форме.');return false;}
    finally{busy=false;form.inert=false;paintStatus();}
  }
  form.saveForPublication=()=>saveDraft(form.dataset?.pendingBuilder==='true');
  saveButton?.addEventListener('click',()=>form.saveForPublication());
  form.addEventListener('card:media-saved',()=>{if(!dirty())paintStatus();});
  paintStatus();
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
  window.addEventListener('beforeunload',event=>{if(!leaving&&dirty()){event.preventDefault();event.returnValue='';}});
})();
