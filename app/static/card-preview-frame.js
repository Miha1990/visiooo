(() => {
  for(const frame of document.querySelectorAll('[data-card-preview-frame]')){
    const preview=frame.querySelector(':scope>iframe');if(!preview)continue;
    const width=Number(frame.dataset.previewWidth)||390;
    const height=Number(frame.dataset.previewHeight)||844;
    let queued=false,contentObserver;
    function resize(){
      queued=false;
      const available=frame.clientWidth;if(!available)return;
      const scale=Math.min(1,available/width);
      preview.style.width=width+'px';
      preview.style.left=(available-width*scale)/2+'px';
      preview.style.transform=`scale(${scale})`;
      preview.style.height=height+'px';
      if(frame.hasAttribute('data-preview-autoheight')){
        // Measure the card itself, not the page's viewport-dependent minimum height.
        let visible=height;
        try{visible=Math.min(height,Math.ceil(preview.contentDocument?.querySelector('main')?.getBoundingClientRect().bottom||height));}catch{}
        frame.style.height=Math.ceil(visible*scale)+'px';
      }
    }
    function schedule(){if(!queued){queued=true;requestAnimationFrame(resize);}}
    if(typeof ResizeObserver==='function')new ResizeObserver(schedule).observe(frame);
    else window.addEventListener('resize',schedule,{passive:true});
    function loaded(){
      contentObserver?.disconnect();
      if(frame.hasAttribute('data-preview-autoheight')){
        try{const main=preview.contentDocument?.querySelector('main');if(main&&typeof ResizeObserver==='function'){contentObserver=new ResizeObserver(schedule);contentObserver.observe(main);}}catch{}
      }
      schedule();
    }
    preview.addEventListener('load',loaded);
    try{if(preview.contentDocument?.readyState==='complete')loaded();}catch{}
    schedule();
  }
})();
