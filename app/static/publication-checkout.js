/* Save, pay and publish inside the existing publication dialog. */
(() => {
 const form=document.querySelector('[data-inline-publication]'),editorForm=document.getElementById('editor-form');
 if(!form||!editorForm?.saveForPublication)return;
 window.InlinePublication=true;
 const submit=form.querySelector('[data-publication-submit]'),check=form.querySelector('[data-payment-check]'),message=form.querySelector('[data-publication-message]'),container=form.querySelector('[data-publication-widget]'),plans=form.querySelector('[data-publication-plans]');
 const csrf=()=>form.elements.namedItem('csrfmiddlewaretoken').value;
 let working=false,awaiting=false,checkUrl='',retryToken='',chosen=null,widget=null,timer=null,attempts=0,sdk;
 const notice=text=>{message.textContent=text;};
 const lock=()=>{submit.disabled=working||awaiting;check.disabled=working;if(plans)plans.disabled=awaiting||form.dataset.paymentRequired==='false';};
 async function request(url,body){
  const response=await fetch(url,{method:'POST',body,headers:{Accept:'application/json','X-CSRFToken':csrf()}}),text=await response.text();
  let data;try{data=JSON.parse(text);}catch{data={error:text};}
  if(!response.ok)throw Error(data.error||'Не удалось выполнить запрос. Повторите попытку.');
  return data;
 }
 function loadWidget(){
  if(window.YooMoneyCheckoutWidget)return Promise.resolve(window.YooMoneyCheckoutWidget);
  if(!sdk)sdk=new Promise((resolve,reject)=>{const script=document.createElement('script');script.src='https://yookassa.ru/checkout-widget/v1/checkout-widget.js';script.onload=()=>window.YooMoneyCheckoutWidget?resolve(window.YooMoneyCheckoutWidget):reject(Error('Не удалось загрузить форму оплаты.'));script.onerror=()=>{script.remove();sdk=null;reject(Error('Не удалось загрузить форму оплаты. Проверьте соединение и повторите.'));};document.head.append(script);});
  return sdk;
 }
 function destroy(){if(widget){widget.destroy();widget=null;}container.hidden=true;}
 async function publish(){
  if(!form.checkValidity()){form.reportValidity();notice('Оплата подтверждена. Проверьте согласие на публикацию.');return;}
  if(!await editorForm.saveForPublication()){notice('Исправьте поля визитки и повторите публикацию.');return;}
  const result=await request(form.action,new FormData(form));
  if(!result.published)throw Error('Не удалось подтвердить публикацию.');
  notice('Визитка опубликована. Ссылка и QR-код остались прежними.');
  const status=document.querySelector('.editor .status');if(status)status.textContent='Опубликовано';
  submit.textContent='Опубликовать изменения';
 }
 function schedule(){clearTimeout(timer);if(awaiting&&attempts<40)timer=setTimeout(()=>verify(),3000);}
 async function paid(){
  awaiting=false;clearTimeout(timer);destroy();form.dataset.paymentRequired='false';
  if(plans){plans.hidden=true;plans.disabled=true;}check.hidden=true;submit.textContent='Опубликовать визитку';
  notice('Оплата подтверждена. Публикуем визитку…');
  await publish();
 }
 async function verify(){
  if(working||!checkUrl)return;
  const dialog=form.closest('dialog');if(dialog&&!dialog.open)return;
  working=true;lock();attempts++;
  try{
   const result=await request(checkUrl,new FormData());
   if(result.status==='succeeded')await paid();
   else if(result.status==='canceled'){
    awaiting=false;clearTimeout(timer);destroy();if(chosen&&retryToken)chosen.value=retryToken;check.hidden=true;
    notice('Платёж отменён. Вы можете выбрать срок и повторить оплату.');
   }else{notice('Ожидаем подтверждение оплаты. Не оплачивайте повторно.');schedule();}
  }catch(error){notice(error.message);schedule();}
  finally{working=false;lock();}
 }
 check.addEventListener('click',()=>{attempts=0;return verify();});
 form.closest('dialog')?.addEventListener('close',()=>clearTimeout(timer));
 form.addEventListener('submit',async event=>{
  event.preventDefault();if(working||awaiting)return;
  if(!form.checkValidity()){form.reportValidity();return;}
  working=true;lock();
  try{
   if(form.dataset.paymentRequired==='false'){await publish();return;}
   notice('Сохраняем визитку…');
   if(!await editorForm.saveForPublication()){notice('Исправьте поля визитки перед оплатой.');return;}
   const Widget=await loadWidget();chosen=form.querySelector('input[name="token"]:checked');
   const result=await request(form.dataset.checkoutUrl,new FormData(form));
   checkUrl=result.check_url;retryToken=result.retry_token;attempts=0;
   if(result.status==='succeeded'){await paid();return;}
   if(result.status==='canceled'){if(chosen)chosen.value=retryToken;notice('Платёж отменён. Повторите оплату.');return;}
   if(!result.confirmation_token)throw Error('Не получен токен формы оплаты. Повторите попытку.');
   awaiting=true;check.hidden=false;container.hidden=false;
   widget=new Widget({confirmation_token:result.confirmation_token,error_callback:()=>{notice('Форма оплаты недоступна. Нажмите «Проверить оплату», прежде чем повторять платёж.');}});
   widget.on('success',()=>verify());widget.on('fail',()=>verify());
   await widget.render(container.id);notice('Завершите оплату в форме ниже.');schedule();
  }catch(error){notice(error.message);}
  finally{working=false;lock();}
 });
})();
