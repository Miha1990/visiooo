/* Availability is fetched on every opening. Names and phones are never public. */
(() => {
  const node=(tag,attrs={},text)=>{const el=document.createElement(tag);for(const [k,v]of Object.entries(attrs))el.setAttribute(k,v);if(text!==undefined)el.textContent=text;return el;};
  const formatDay=day=>new Intl.DateTimeFormat('ru-RU',{weekday:'short',day:'numeric',month:'long'}).format(new Date(day+'T12:00:00'));
  async function mount(host,url,draft={}){
    host.replaceChildren(node('p',{role:'status'},'Загружаем свободное время…'));
    const csrf=()=>document.cookie.split('; ').find(s=>s.startsWith('csrftoken='))?.split('=').slice(1).join('=')||document.querySelector('[name=csrfmiddlewaretoken]')?.value||'';
    let data;
    try {const response=await fetch(url+'?format=json',{credentials:'same-origin',cache:'no-store'});if(!response.ok)throw Error('Запись недоступна.');data=await response.json();}
    catch(error){host.replaceChildren(node('p',{role:'status'},error.message),retry(()=>mount(host,url)));return;}
    if(!data.enabled){host.replaceChildren(node('p',{},'Мастер временно закрыл онлайн-запись.'),retry(()=>mount(host,url)));return;}
    let selected=null,requestId=crypto.randomUUID();
    const form=node('form'),calendar=node('fieldset',{class:'booking-calendar'}),times=node('div',{class:'booking-times',role:'group','aria-label':'Свободное время'}),summary=node('p',{'aria-live':'polite'}),contactFields=node('div'),timeTitle=node('h3',{},'2. Выберите время');
    const freeDays=new Set(data.slots.map(slot=>slot.date)),busyDays=new Set(data.busyDates||[]),today=data.today,lastDate=data.lastDate;
    let chosenDay='',month=today.slice(0,7),saving=false;
    const monthHead=node('div',{class:'booking-month'}),previous=node('button',{type:'button','aria-label':'Предыдущий месяц'},'‹'),monthLabel=node('strong',{'aria-live':'polite'}),next=node('button',{type:'button','aria-label':'Следующий месяц'},'›'),grid=node('div',{class:'booking-calendar-grid'}),legend=node('p',{class:'booking-calendar-legend'});
    monthHead.append(previous,monthLabel,next);legend.append(node('span',{class:'booking-legend-free'},'Свободно'),node('span',{class:'booking-legend-busy'},'Занято'),node('span',{},'Нет приёма'));
    calendar.append(node('legend',{},'1. Выберите дату'),monthHead,grid,legend);
    function renderCalendar(){
      const [year,m]=month.split('-').map(Number),date=new Date(year,m-1,1,12),count=new Date(year,m,0).getDate();
      monthLabel.textContent=new Intl.DateTimeFormat('ru-RU',{month:'long',year:'numeric'}).format(date);
      previous.disabled=month<=today.slice(0,7);next.disabled=month>=lastDate.slice(0,7);grid.replaceChildren();
      for(const day of ['Пн','Вт','Ср','Чт','Пт','Сб','Вс'])grid.append(node('span',{class:'booking-weekday'},day));
      for(let i=0;i<(date.getDay()+6)%7;i++)grid.append(node('span',{'aria-hidden':'true'}));
      for(let d=1;d<=count;d++){
        const key=month+'-'+String(d).padStart(2,'0'),available=key>=today&&key<=lastDate&&freeDays.has(key),busy=key>=today&&key<=lastDate&&busyDays.has(key),state=available?'free':busy?'busy':'unavailable';
        const button=node('button',{type:'button',class:'booking-calendar-day booking-day-'+state,'data-booking-date':key,'aria-label':formatDay(key)+': '+(available?'есть свободное время':busy?'занято':'нет приёма'),'aria-pressed':String(key===chosenDay)},String(d));
        if(key===today)button.setAttribute('aria-current','date');button.disabled=!available;
        button.onclick=()=>{if(saving)return;chosenDay=key;chooseDate();renderCalendar();};grid.append(button);
      }
    }
    function moveMonth(delta){if(saving)return;const [y,m]=month.split('-').map(Number),date=new Date(y,m-1+delta,1,12);month=date.getFullYear()+'-'+String(date.getMonth()+1).padStart(2,'0');renderCalendar();}
    previous.onclick=()=>moveMonth(-1);next.onclick=()=>moveMonth(1);
    form.append(node('h2',{},'Запись к мастеру'),node('p',{},'Время мастера: '+(data.timezoneLabel||data.timezone)),calendar,timeTitle,times,summary);
    if(data.location)form.append(node('p',{},data.location));
    function chooseDate(){selected=null;times.replaceChildren();summary.textContent='';submit.disabled=true;timeTitle.textContent=chosenDay?'2. Свободное время — '+formatDay(chosenDay):'2. Выберите время';
      if(!chosenDay)times.append(node('p',{},data.slots.length?'Нажмите на зелёную дату, чтобы увидеть свободное время.':'Пока нет свободных окошек. Свяжитесь с мастером или проверьте позже.'));
      for(const slot of data.slots.filter(s=>s.date===chosenDay)){
      const button=node('button',{type:'button','aria-pressed':'false','data-booking-slot':slot.id},slot.start+'–'+slot.end+(slot.label==='Приём'?'':' · '+slot.label));
      button.onclick=()=>{selected=slot;requestId=crypto.randomUUID();times.querySelectorAll('button').forEach(el=>el.setAttribute('aria-pressed',String(el===button)));summary.textContent=formatDay(slot.date)+', '+slot.start+'–'+slot.end+' · '+slot.label;submit.disabled=!!data.preview;};times.append(button);
    }}
    function field(tag,name,label,attrs={}){const wrap=node('label',{},label),input=node(tag,{name,...attrs});wrap.append(input);contactFields.append(wrap);return input;}
    contactFields.append(node('h3',{},'3. Как с вами связаться'));
    const name=field('input','name','Ваше имя',{required:'',maxlength:100,autocomplete:'name'}),phone=field('input','phone','Телефон',{type:'tel',required:'',maxlength:30,autocomplete:'tel',placeholder:'+7 (___) ___-__-__'}),comment=field('textarea','comment','Комментарий, необязательно',{maxlength:500,rows:2});
    name.value=draft.name||'';phone.value=draft.phone||'';comment.value=draft.comment||'';
    const consentLabel=node('label',{class:'booking-consent'}),consent=node('input',{type:'checkbox',required:''}),consentText=node('span',{},'Прошу передать мои имя, телефон и комментарий мастеру для организации записи. '),privacy=node('a',{href:data.privacyUrl||'/legal/privacy',target:'_blank',rel:'noopener noreferrer'},'Обработка данных');
    consentText.append(privacy);consentLabel.append(consent,consentText);contactFields.append(consentLabel);
    consent.checked=!!draft.consent;
    const submit=node('button',{type:'submit',class:'button',disabled:''},'Подтвердить запись'),status=node('p',{class:'booking-status',role:'status','aria-live':'polite'});
    if(data.preview)status.textContent='Предпросмотр. Клиенты смогут подтвердить запись после публикации визитки.';
    form.append(contactFields,submit,status);chooseDate();renderCalendar();host.replaceChildren(form);
    form.onsubmit=async event=>{
      event.preventDefault();if(data.preview||!selected||saving||!form.reportValidity())return;
      saving=true;submit.disabled=true;calendar.disabled=true;times.querySelectorAll('button').forEach(el=>el.disabled=true);status.textContent='Подтверждаем запись…';
      try {
        const response=await fetch(url,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-CSRFToken':decodeURIComponent(csrf())},body:JSON.stringify({slot:selected.id,name:name.value,phone:phone.value,comment:comment.value,consent:consent.checked,requestId})});
        let result;try{result=await response.json();}catch{throw Error('Не удалось подтвердить запись. Обновите страницу и повторите.');}
        if(!response.ok){if(response.status===409){selected=null;status.replaceChildren(node('span',{},result.error+' '),retry(()=>mount(host,url,{name:name.value,phone:phone.value,comment:comment.value,consent:consent.checked})));}throw Error(result.error||'Не удалось сохранить запись.');}
        const manage=new URL(result.manageUrl,location.origin);if(manage.origin!==location.origin)throw Error('Проверьте подтверждение записи.');
        const done=node('div',{class:'booking-result'});done.append(node('h2',{},'Вы записаны'),node('p',{},formatDay(selected.date)+', '+selected.start+'–'+selected.end+' · '+(data.timezoneLabel||data.timezone)),node('p',{},selected.label),node('p',{},'Сохраните ссылку подтверждения: по ней можно добавить запись в календарь или отменить её.'),node('a',{href:manage.href,class:'button','data-booking-confirmation':''},'Подтверждение и календарь'));
        host.replaceChildren(done);
      }catch(error){if(selected)status.textContent=error.message;}finally{saving=false;submit.disabled=!selected;calendar.disabled=false;times.querySelectorAll('button').forEach(el=>el.disabled=false);}
    };
  }
  function retry(action){const button=node('button',{type:'button',class:'button secondary'},'Обновить свободное время');button.onclick=action;return button;}
  document.querySelectorAll('[data-booking-app]').forEach(host=>mount(host,host.dataset.url));
  document.addEventListener('click',event=>{
    const link=event.target.closest('[data-booking-open]');if(!link)return;
    const editor=link.closest('.editor');if(editor&&editor.dataset.view!=='preview')return;
    event.preventDefault();const url=link.getAttribute('href');if(!url||url==='#')return;
    const dialog=node('dialog',{class:'booking-modal','aria-label':'Запись к мастеру'}),close=node('button',{type:'button',class:'booking-close','aria-label':'Закрыть'},'×'),host=node('div',{'data-booking-app':''});
    close.onclick=()=>dialog.close();dialog.append(close,host);document.body.append(dialog);dialog.addEventListener('close',()=>{dialog.remove();link.focus();},{once:true});dialog.showModal();mount(host,url);
  });
})();
