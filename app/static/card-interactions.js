document.querySelectorAll('[data-avatar-toggle]').forEach(button => {
  const photo = button.querySelector('.avatar-photo-face');
  const qr = button.querySelector('.avatar-qr-face');
  const image = button.querySelector('[data-avatar-qr]');
  const show = visible => {
    photo.hidden = visible;
    qr.hidden = !visible;
    photo.setAttribute('aria-hidden', String(visible));
    qr.setAttribute('aria-hidden', String(!visible));
    button.dataset.qrVisible = String(visible);
    button.setAttribute('aria-pressed', String(visible));
    button.setAttribute('aria-label', visible ? 'Показать фото' : 'Показать QR-код визитки');
  };
  show(false);
  image.addEventListener('error', () => {
    show(false);
    image.removeAttribute('src');
    const hint = button.nextElementSibling;
    if (hint && !('ownerPortrait' in button.dataset)) hint.textContent = 'QR недоступен. Проверьте публикацию визитки.';
  });
  button.addEventListener('click', () => {
    const visible = button.getAttribute('aria-pressed') !== 'true';
    if (visible && !image.getAttribute('src')) image.src = image.dataset.avatarQr;
    show(visible);
  });
});

/* Public-card features are progressively enhanced; native actions work without JavaScript. */
(() => {
  if(typeof window==='undefined')return;
  const days=['Понедельник','Вторник','Среда','Четверг','Пятница','Суббота','Воскресенье'];
  const minute=value=>{const [h,m]=value.split(':').map(Number);return h*60+m;};
  function workInfo(business,now=new Date()){
    const parts=new Intl.DateTimeFormat('en-GB',{timeZone:business.timezone||'Europe/Moscow',weekday:'short',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).formatToParts(now);
    const get=type=>parts.find(part=>part.type===type).value;
    const today=['Mon','Tue','Wed','Thu','Fri','Sat','Sun'].indexOf(get('weekday')),time=Number(get('hour'))*60+Number(get('minute'));
    let automatic=business.hours?.length?'Сейчас закрыто':'';
    for(const offset of [-1,0]){
      const hours=business.hours?.find(item=>item.day===(today+offset+7)%7);if(!hours)continue;
      const start=minute(hours.open)+offset*1440;let end=minute(hours.close)+offset*1440;if(end<=start)end+=1440;
      if(start<=time&&time<end){automatic='Открыто до '+hours.close;break;}
    }
    const item=business.hours?.find(item=>item.day===today);
    return {status:business.status||automatic,state:business.status?'manual':automatic.startsWith('Открыто')?'open':'closed',day:today,today:item?item.open+'–'+item.close+(item.close<item.open?' (следующий день)':''):'Выходной'};
  }
  const workStatus=(business,now)=>workInfo(business,now).status;
  function renderBusiness(card,business){
    const section=card.querySelector('[data-work-summary]');if(!section)return;
    const background=/^#[0-9a-f]{6}$/i.test(business.background||'')?business.background:'';
    if(background){
      const linear=[1,3,5].map(index=>parseInt(background.slice(index,index+2),16)/255).map(value=>value<=.04045?value/12.92:((value+.055)/1.055)**2.4);
      const luminance=linear.reduce((sum,value,index)=>sum+value*[.2126,.7152,.0722][index],0),foreground=(luminance+.05)/.05>=1.05/(luminance+.05)?'#000000':'#ffffff';
      section.style.setProperty('--work-bg',background);section.style.setProperty('--work-text',foreground);section.style.setProperty('--work-accent',foreground);
    }else for(const key of ['--work-bg','--work-text','--work-accent'])section.style.removeProperty(key);
    const status=section.querySelector('[data-work-status]'),hours=section.querySelector('[data-work-hours]');
    const info=workInfo(business),hasHours=Boolean(business.hours?.length);
    status.textContent=info.status;status.hidden=!status.textContent;
    section.hidden=!status.textContent&&!hasHours;hours.hidden=false;
    section.dataset.workState=info.state;section.dataset.workHasHours=String(hasHours);
    if(!hasHours)hours.open=false;
    const heading=hours.querySelector('summary');heading.setAttribute('aria-disabled',String(!hasHours));heading.onclick=event=>{if(!hasHours)event.preventDefault();};
    const today=section.querySelector('[data-work-today]');today.textContent='Сегодня '+info.today;today.hidden=!hasHours;
    const list=section.querySelector('[data-work-days]');list.replaceChildren();list.hidden=!hasHours;
    const zones={'Europe/Kaliningrad':'Калининград','Europe/Moscow':'Москва','Europe/Samara':'Самара','Asia/Yekaterinburg':'Екатеринбург','Asia/Omsk':'Омск','Asia/Krasnoyarsk':'Красноярск','Asia/Irkutsk':'Иркутск','Asia/Yakutsk':'Якутск','Asia/Vladivostok':'Владивосток','Asia/Magadan':'Магадан','Asia/Kamchatka':'Камчатка'};
    const zone=section.querySelector('[data-work-zone]');zone.textContent='Часовой пояс: '+(zones[business.timezone]||'Москва');zone.hidden=!hasHours;
    if(business.hours?.length)days.forEach((name,day)=>{
      const item=business.hours.find(item=>item.day===day),row=document.createElement('div'),label=document.createElement('dt'),value=document.createElement('dd');
      label.textContent=name;value.textContent=item?item.open+'–'+item.close+(item.close<item.open?' (следующий день)':''):'Выходной';row.append(label,value);list.append(row);
      if(day===info.day){row.dataset.workCurrent='true';row.setAttribute('aria-current','date');}
    });
    window.CardTypography?.refresh(card);
  }
  window.CardFeatures={workStatus,workInfo,renderBusiness};
  document.querySelectorAll('.contact-card').forEach(card=>{
    const businessNode=card.querySelector('[data-work-summary] script');
    let business={};try{business=JSON.parse(businessNode?.textContent||'{}')||{};}catch{}
    const update=()=>renderBusiness(card,business);update();
    const publicPage=Boolean(card.closest('.public-page'));
    if(publicPage&&business.hours?.length)setInterval(()=>{if(!document.hidden)update();},60000);
    card.dataset.motion=card.querySelector('[data-card-motion]')?.dataset.cardMotion||'false';
    if(!publicPage||card.dataset.motion!=='true')return;
    const preference=window.matchMedia?.('(prefers-reduced-motion: reduce)');
    if(preference?.matches||typeof IntersectionObserver==='undefined')return;
    const observer=new IntersectionObserver(entries=>{for(const entry of entries)if(entry.isIntersecting){entry.target.classList.remove('card-reveal-pending');observer.unobserve(entry.target);}},{threshold:0.05});
    card.querySelectorAll('.contact-body>*,[data-design-block]').forEach(block=>{
      if(block.hidden||block.matches('[data-design-block="cover"],[data-design-block="avatar"],[data-layout-block="cover"],[data-layout-block="avatar"],.contact-avatar,.layout-avatar-wrap'))return;
      block.classList.add('card-reveal-pending');observer.observe(block);
    });
    const reveal=()=>{observer.disconnect();card.querySelectorAll('.card-reveal-pending').forEach(block=>block.classList.remove('card-reveal-pending'));};
    preference?.addEventListener?.('change',event=>{if(event.matches)reveal();});
    card.addEventListener('focusin',reveal,{once:true});
  });
})();
