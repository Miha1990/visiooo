/* Photo buttons keep native links and share disclosure state with block headers. */
(() => {
 function refresh(card){
  for(const button of card.querySelectorAll('[data-image-block-target]')){
   const key=button.dataset.imageBlockTarget;if(!/^(?:[a-zA-Z]+|text-[a-f0-9]{8})$/.test(key))continue;
   const target=card.querySelector(`[data-layout-block="${key}"]`);
   const editor=button.closest('.editor');button.disabled=(!editor||editor.dataset.view==='preview')&&(!target||target.hidden);
   if(target){target.id||='image-button-target-'+key;button.setAttribute('aria-controls',target.id);button.setAttribute('aria-expanded',String(!target.classList.contains('block-collapsed')));}
  }
 }
 document.addEventListener('click',event=>{
  const button=event.target.closest('[data-image-block-target]');if(!button)return;
  const editor=button.closest('.editor');if(editor&&editor.dataset.view!=='preview')return;
  event.preventDefault();event.stopPropagation();
  const card=button.closest('.contact-card');window.CardBlockSettings?.toggle(card,button.dataset.imageBlockTarget);refresh(card);
 });
 for(const card of document.querySelectorAll('.contact-card')){
  for(const name of ['card:block-toggled','card:layout-applied'])card.addEventListener(name,()=>refresh(card));
  refresh(card);
 }
 window.CardImageActions={refresh};
})();
