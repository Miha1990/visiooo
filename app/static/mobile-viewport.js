/* Keep mobile dialogs inside the visible viewport when the keyboard opens. */
(() => {
  const root=document.documentElement,viewport=window.visualViewport;
  let frame=0;
  function update(){
    frame=0;
    if(window.innerWidth>780){root.style.removeProperty('--mobile-viewport-height');root.style.removeProperty('--mobile-viewport-top');root.classList.remove('keyboard-open');return;}
    const height=viewport?.height||window.innerHeight,top=viewport?.offsetTop||0;
    root.style.setProperty('--mobile-viewport-height',height+'px');root.style.setProperty('--mobile-viewport-top',top+'px');
    const input=document.activeElement,typing=input?.matches('textarea, [contenteditable="true"], input:not([type=checkbox]):not([type=radio]):not([type=button]):not([type=submit]):not([type=file]):not([type=color]):not([type=range])');
    root.classList.toggle('keyboard-open',Boolean(typing&&viewport&&viewport.scale===1&&window.innerHeight-height>140));
    // Keep focus below a sticky dialog header and above its footer after the
    // keyboard resizes/pans the visual viewport. Scroll the dialog, not the card.
    const dialog=typing&&viewport?.scale===1?input.closest?.('dialog[open]'):null;
    if(dialog){
      const bounds=dialog.getBoundingClientRect(),field=input.getBoundingClientRect(),header=dialog.querySelector('.builder-dialog-head,.icon-picker-header'),footer=dialog.querySelector('.icon-picker-footer');
      const visibleTop=Math.max(top,bounds.top,header?.getBoundingClientRect().bottom||0)+12;
      const visibleBottom=Math.min(top+height,bounds.bottom,footer?.getBoundingClientRect().top??Infinity)-12;
      if(visibleBottom>visibleTop){const delta=field.height>visibleBottom-visibleTop?field.top-visibleTop:field.bottom>visibleBottom?field.bottom-visibleBottom:field.top<visibleTop?field.top-visibleTop:0;if(Math.abs(delta)>1)dialog.scrollTop+=delta;}
    }
  }
  function schedule(){if(!frame)frame=requestAnimationFrame(update);}
  window.addEventListener('resize',schedule,{passive:true});window.addEventListener('pageshow',schedule);
  viewport?.addEventListener('resize',schedule,{passive:true});viewport?.addEventListener('scroll',schedule,{passive:true});
  document.addEventListener('focusin',schedule);document.addEventListener('focusout',schedule);update();
})();
