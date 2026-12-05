(() => {
  const form=document.querySelector('.booking-day-filter');if(!form)return;
  const date=form.querySelector('input[type=date]');
  form.classList.add('booking-date-auto');
  date.addEventListener('change',()=>{if(date.value&&date.checkValidity())form.requestSubmit();});
  const transfer=document.querySelector('[data-reschedule-form]');
  if(transfer){
    const appointments=transfer.elements.namedItem('appointment'),slots=transfer.elements.namedItem('slot'),days=[...new Set([...slots.options].map(option=>option.dataset.date).filter(Boolean))];
    if(days.length){
      const label=document.createElement('label'),select=document.createElement('select');label.textContent='Дата переноса';select.setAttribute('aria-label','Дата переноса');
      for(const day of days){const option=document.createElement('option');option.value=day;const [year,month,date]=day.split('-');option.textContent=`${date}.${month}.${year}`;select.append(option);}
      label.append(select);slots.closest('label').before(label);
      const filter=()=>{for(const option of slots.options){option.hidden=Boolean(option.value&&option.dataset.date!==select.value);option.disabled=option.hidden;}if(slots.selectedOptions[0]?.disabled)slots.value='';};
      select.addEventListener('change',filter);filter();
    }
    document.querySelectorAll('[data-reschedule-id]').forEach(link=>link.addEventListener('click',()=>{document.getElementById('booking-transfer').open=true;appointments.value=link.dataset.rescheduleId;appointments.focus({preventScroll:true});}));
    transfer.addEventListener('submit',()=>{const submit=transfer.querySelector('button[type=submit],button:not([type])');if(submit)submit.disabled=true;});
  }
})();
