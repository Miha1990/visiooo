/* Match the pinned backdrop to the phone's scrollport, without scroll handlers. */
(() => {
 const stages=[...document.querySelectorAll('.card-background-stage')];if(!stages.length)return;
 function update(stage){
  if(stage.closest('.public-page')){const rect=stage.getBoundingClientRect();stage.style.setProperty('--card-background-left',rect.left+'px');stage.style.setProperty('--card-background-width',rect.width+'px');}
  const preview=stage.closest('.phone-preview'),bounded=preview&&/^(auto|scroll|hidden)$/.test(getComputedStyle(preview).overflowY);
  const height=bounded&&preview.clientHeight?preview.clientHeight+'px':'';
  if(stage.style.getPropertyValue('--card-background-height')!==height){if(height)stage.style.setProperty('--card-background-height',height);else stage.style.removeProperty('--card-background-height');}
 }
 let queued=false;const refresh=()=>{if(queued)return;queued=true;requestAnimationFrame(()=>{queued=false;stages.filter(stage=>stage.isConnected).forEach(update);});};
 const observer=typeof ResizeObserver==='function'?new ResizeObserver(refresh):null;
 for(const stage of stages){const preview=stage.closest('.phone-preview');if(preview)observer?.observe(preview);else if(stage.closest('.public-page'))observer?.observe(stage.parentElement);update(stage);}
 window.addEventListener('resize',refresh);
 for(const name of ['card:preview-resize','card:editor-view'])document.addEventListener(name,refresh,true);
})();
