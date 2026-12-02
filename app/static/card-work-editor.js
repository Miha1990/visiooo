/* Copy the nearest complete earlier day; empty days remain days off. */
(() => {
 const form=document.getElementById('editor-form');if(!form)return;
 const rows=[...form.querySelectorAll('[data-work-day]')];
 const fields=day=>['open','close'].map(part=>form.elements.namedItem(`work_${day}_${part}`));
 const colorMode=form.elements.namedItem('work_color_mode'),background=form.elements.namedItem('work_background');
 function colorVisibility(){if(background&&colorMode)background.parentElement.hidden=colorMode.value!=='custom';}
 colorMode?.addEventListener('change',colorVisibility);colorVisibility();
 function previous(day){for(let index=day-1;index>=0;index--){const [open,close]=fields(index);if(open?.value&&close?.value&&open.value!==close.value)return {index,open:open.value,close:close.value};}return null;}
 function refresh(){for(const row of rows){const button=row.querySelector('[data-work-repeat]'),source=previous(Number(row.dataset.workDay));if(!button)continue;button.disabled=!source;button.title=source?`Повторить время: ${source.open}–${source.close}`:'Сначала заполните время в одном из предыдущих дней';}}
 for(const row of rows){row.querySelector('[data-work-repeat]')?.addEventListener('click',()=>{const source=previous(Number(row.dataset.workDay));if(!source)return;const [open,close]=fields(row.dataset.workDay);open.value=source.open;close.value=source.close;for(const field of [open,close]){field.dispatchEvent(new Event('input',{bubbles:true}));field.dispatchEvent(new Event('change',{bubbles:true}));}});}
 for(const type of ['input','change'])form.addEventListener(type,event=>{if(/^work_[0-6]_(open|close)$/.test(event.target.name))refresh();});
 refresh();
})();
