(() => {
  const initialized = new WeakMap();
  const reduced = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
  function canvas(card) {
    const update = () => {
      card.style.setProperty('--canvas-scale',String(Math.max(.1,card.clientWidth/360)));
      card.style.setProperty('--canvas-height',card.dataset.canvasHeight || '1000');
    };
    update();
    if(!initialized.has(card)){
      const observer=typeof ResizeObserver==='function'?new ResizeObserver(update):null;
      observer?.observe(card);initialized.set(card,observer);
    }
  }
  function carousel(el) {
    const previous=initialized.get(el);previous?.destroy();
    const track=el.querySelector('.carousel-track'),status=el.querySelector('[data-carousel-status]');
    const prev=el.querySelector('[data-carousel-prev]'),next=el.querySelector('[data-carousel-next]'),pause=el.querySelector('[data-carousel-pause]');
    let timer=null,paused=false,hover=false;
    const visible=()=>el.dataset.customSize==='true'?Math.max(1,Math.min(4,Number(el.dataset.visible)||1)):el.dataset.peek==='true'?2.5:Math.min(Math.max(1,Number(el.dataset.visible)||1),el.clientWidth?Math.max(1,Math.floor(el.clientWidth/170)):10);
    const slides=()=>[...track.querySelectorAll('.carousel-slide')].filter(slide=>!slide.hidden);
    const step=()=>slides()[0]?.getBoundingClientRect().width+10 || 1;
    const index=()=>{const end=track.scrollWidth-track.clientWidth;return end>0&&track.scrollLeft>=end-1?maximum():Math.round(track.scrollLeft/step());};
    const maximum=()=>Math.max(0,Math.ceil(slides().length-visible()));
    const move=delta=>{
      let target=index()+delta;if(target>maximum())target=0;if(target<0)target=maximum();
      track.scrollTo({left:target*step(),behavior:reduced()?'auto':'smooth'});
    };
    const update=()=>{if(status)status.textContent=`${Math.min(index()+1,slides().length)} / ${slides().length}`;};
    const schedule=()=>{
      clearInterval(timer);timer=null;
      if(el.dataset.autoplay==='true' && slides().length>visible() && !paused && !hover && !document.hidden && !reduced()) timer=setInterval(()=>move(1),Math.max(2,Math.min(120,Number(el.dataset.interval)||3))*1000);
    };
    if(prev)prev.onclick=()=>move(-1);if(next)next.onclick=()=>move(1);
    pause.hidden=el.dataset.autoplay!=='true';
    pause.onclick=()=>{paused=!paused;pause.textContent=paused?'Продолжить':'Пауза';schedule();};
    const enter=()=>{hover=true;schedule();},leave=()=>{hover=false;schedule();};
    const focusout=event=>{if(!el.contains(event.relatedTarget))leave();};
    track.addEventListener('scroll',update);el.addEventListener('mouseenter',enter);el.addEventListener('mouseleave',leave);
    el.addEventListener('focusin',enter);el.addEventListener('focusout',focusout);document.addEventListener('visibilitychange',schedule);
    const resize=()=>{el.style.setProperty('--slides-visible',String(visible()));update();schedule();};
    const observer=typeof ResizeObserver==='function'?new ResizeObserver(resize):null;observer?.observe(el);
    el.querySelector('.carousel-empty').hidden=slides().length>0;el.querySelector('.carousel-controls').hidden=!slides().length||el.dataset.autoplay!=='true';
    update();schedule();
    resize();
    initialized.set(el,{destroy(){observer?.disconnect();clearInterval(timer);track.removeEventListener('scroll',update);el.removeEventListener('mouseenter',enter);el.removeEventListener('mouseleave',leave);el.removeEventListener('focusin',enter);el.removeEventListener('focusout',focusout);document.removeEventListener('visibilitychange',schedule);}});
  }
  function sun(el, enabled) {
    const previous=initialized.get(el);previous?.destroy();
    const toggle=el.querySelector('[data-sun-toggle]'),links=[...el.querySelectorAll('.social-link')];
    const wasOpen=el.dataset.expanded==='true';
    el.classList.toggle('is-radial',enabled);toggle.hidden=!enabled;toggle.setAttribute('aria-expanded','false');
    if(!enabled){links.forEach(link=>link.removeAttribute('tabindex'));initialized.delete(el);return;}
    const position=()=>{
      const radius=Math.max(35,Math.min(el.clientWidth/2-28,105));
      links.forEach((link,i)=>{
        const angle=-Math.PI/2+i*2*Math.PI/Math.max(1,links.length);
        link.style.setProperty('--sun-x',`${Math.cos(angle)*radius}px`);link.style.setProperty('--sun-y',`${Math.sin(angle)*radius}px`);link.style.setProperty('--sun-index',String(i));
      });
    };
    const set=open=>{el.dataset.expanded=String(open);toggle.setAttribute('aria-expanded',String(open));links.forEach(link=>link.tabIndex=open?0:-1);};
    set(wasOpen);position();
    toggle.onclick=()=>set(el.dataset.expanded!=='true');
    const key=event=>{if(event.key==='Escape'){set(false);toggle.focus();}};
    const outside=event=>{if(!el.contains(event.target))set(false);};
    el.addEventListener('keydown',key);document.addEventListener('click',outside);
    const observer=typeof ResizeObserver==='function'?new ResizeObserver(position):null;observer?.observe(el);
    initialized.set(el,{destroy(){observer?.disconnect();el.removeEventListener('keydown',key);document.removeEventListener('click',outside);}});
  }
  function videoCarousel(el){
    initialized.get(el)?.destroy();
    const track=el.querySelector('[data-video-track]'),slides=[...track.querySelectorAll('.video-slide')];
    let step=slides.length>1?Math.max(1,slides[1].offsetLeft-slides[0].offsetLeft):Math.max(1,track.clientWidth),timer=null,hover=false,paused=el.dataset.videoPaused==='true';
    let pause=el.querySelector('[data-video-pause]');if(!pause){pause=document.createElement('button');pause.type='button';pause.dataset.videoPause='';el.append(pause);}
    const schedule=()=>{clearInterval(timer);timer=null;pause.hidden=el.dataset.autoplay!=='true';pause.textContent=paused?'Продолжить':'Пауза';if(!pause.hidden&&slides.length>1&&!paused&&!hover&&!document.hidden&&!reduced())timer=setInterval(()=>{track.scrollTo({left:track.scrollLeft>=maximum()-1?0:Math.min(maximum(),track.scrollLeft+step),behavior:'smooth'});},Math.max(2,Math.min(120,Number(el.dataset.interval)||3))*1000);};
    const enter=()=>{hover=true;schedule();},leave=()=>{hover=false;schedule();},interact=()=>{paused=true;el.dataset.videoPaused='true';schedule();},focusout=e=>{if(!el.contains(e.relatedTarget))leave();};pause.onclick=()=>{paused=!paused;el.dataset.videoPaused=String(paused);schedule();};
    const update=()=>{const first=slides[0]?.offsetLeft||0,left=track.scrollLeft,right=left+track.clientWidth;
      slides.forEach(slide=>{const start=slide.offsetLeft-first,end=start+slide.getBoundingClientRect().width,visible=track.clientWidth>0&&end>left+1&&start<right-1;
        slide.dataset.videoActive=String(visible);slide.querySelectorAll('[data-external-embed]').forEach(renderEmbed);
      });
    };
    const maximum=()=>Math.max(0,track.scrollWidth-track.clientWidth);
    const resize=()=>{const index=Math.round(track.scrollLeft/step),width=track.clientWidth,visible=Math.min(slides.length||1,width>=600?3.5:width>=260?2.5:1.5),gaps=Math.ceil(visible)-1;
      track.dataset.videoMultiple=String(slides.length>1);track.style.setProperty('--video-visible',String(visible));track.style.setProperty('--video-gap-count',String(gaps));
      step=slides.length>1?slides[1].offsetLeft-slides[0].offsetLeft:width;step=Math.max(1,step);
      track.scrollLeft=Math.min(maximum(),index*step);update();
    };
    const key=event=>{if(event.target!==track||!['ArrowLeft','ArrowRight'].includes(event.key))return;event.preventDefault();track.scrollTo({left:Math.max(0,Math.min(maximum(),track.scrollLeft+(event.key==='ArrowLeft'?-step:step))),behavior:reduced()?'auto':'smooth'});};
    track.addEventListener('scroll',update);track.addEventListener('keydown',key);track.addEventListener('pointerdown',interact);el.addEventListener('mouseenter',enter);el.addEventListener('mouseleave',leave);el.addEventListener('focusin',enter);el.addEventListener('focusout',focusout);document.addEventListener('visibilitychange',schedule);
    const observer=typeof ResizeObserver==='function'?new ResizeObserver(resize):null;observer?.observe(track);
    resize();schedule();initialized.set(el,{destroy(){observer?.disconnect();clearInterval(timer);track.removeEventListener('scroll',update);track.removeEventListener('keydown',key);track.removeEventListener('pointerdown',interact);el.removeEventListener('mouseenter',enter);el.removeEventListener('mouseleave',leave);el.removeEventListener('focusin',enter);el.removeEventListener('focusout',focusout);document.removeEventListener('visibilitychange',schedule);}});
  }
  function renderEmbed(box){
      const url=box.dataset.embedUrl,previous=box.querySelector('iframe');
      const allowed=/^https:\/\/(www\.youtube-nocookie\.com\/embed\/|rutube\.ru\/play\/embed\/|vk\.(?:com|ru)\/video_ext\.php\?|player\.vimeo\.com\/video\/|ok\.ru\/videoembed\/|www\.tiktok\.com\/player\/v1\/|geo\.dailymotion\.com\/player\/|yandex\.ru\/map-widget\/v1\/)/.test(url);
      if(!allowed||box.closest('[hidden], [data-video-active="false"]')){previous?.remove();return;}
      if(previous?.getAttribute('src')===url)return;
      previous?.remove();
      const iframe=document.createElement('iframe');iframe.src=url;iframe.title=box.dataset.embedTitle||'Встроенный сервис';
      iframe.allow='fullscreen; picture-in-picture; encrypted-media';iframe.allowFullscreen=true;iframe.loading='lazy';iframe.referrerPolicy='strict-origin-when-cross-origin';
      const empty=box.querySelector('[data-embed-empty]');if(empty)empty.hidden=true;box.append(iframe);
  }
  function refresh(root=document) {
    window.PhotoViewer?.refresh(root);
    const cards=root.matches?.('.contact-card')?[root]:[...root.querySelectorAll('.contact-card')];
    cards.forEach(card=>{card.querySelectorAll('[data-external-embed]').forEach(renderEmbed);card.querySelectorAll('[data-video-block]').forEach(videoCarousel);canvas(card);card.querySelectorAll('[data-card-carousel]').forEach(carousel);card.querySelectorAll('[data-contact-sun]').forEach(el=>sun(el,card.dataset.socialMode==='radial'));});
  }
  window.CardWidgets={refresh};refresh();
})();
