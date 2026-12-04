(() => {
  const form=document.querySelector('.booking-day-filter');if(!form)return;
  const date=form.querySelector('input[type=date]');
  form.classList.add('booking-date-auto');
  date.addEventListener('change',()=>{if(date.value&&date.checkValidity())form.requestSubmit();});
})();
