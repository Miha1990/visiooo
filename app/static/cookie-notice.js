(() => {
  const notice=document.querySelector('[data-cookie-notice]');if(!notice)return;
  const key='visiooo-cookie-notice-v1',lifetime=180*86400000;
  function acknowledged(){
    for(const storage of ['localStorage','sessionStorage'])try{
      const stamp=Number(window[storage].getItem(key));
      if(stamp>0 && stamp<=Date.now() && Date.now()-stamp<lifetime)return true;
    }catch{}
    return false;
  }
  if(acknowledged())return;
  let frame=0;
  function position(){
    frame=0;if(notice.hidden)return;
    notice.style.setProperty('--cookie-lift','0px');
    const rect=notice.getBoundingClientRect(),obstacles=[];
    for(const element of document.querySelectorAll('.create-fixed,.card-primary-action,.client-bottom-nav,.install-banner')){
      if(element.hidden || !element.getClientRects().length || getComputedStyle(element).position!=='fixed')continue;
      obstacles.push(element.getBoundingClientRect());
    }
    let lift=0;
    for(const other of obstacles.sort((a,b)=>b.top-a.top))
      if(rect.right>other.left && rect.left<other.right && other.bottom>rect.top-lift && other.top<rect.bottom-lift)lift=Math.max(lift,rect.bottom-other.top+12);
    notice.style.setProperty('--cookie-lift',lift+'px');
    document.dispatchEvent(new Event('cookie-notice:change'));
  }
  const schedule=()=>{if(!frame)frame=requestAnimationFrame(position);};
  const observer=typeof ResizeObserver==='function'?new ResizeObserver(schedule):null;
  function hide(){
    notice.hidden=true;observer?.disconnect();cancelAnimationFrame(frame);
    window.removeEventListener('resize',schedule);window.removeEventListener('scroll',schedule);
    window.removeEventListener('storage',sync);document.dispatchEvent(new Event('cookie-notice:change'));
  }
  function sync(){if(acknowledged())hide();}
  notice.querySelector('[data-cookie-dismiss]').addEventListener('click',()=>{
    for(const storage of ['localStorage','sessionStorage'])try{window[storage].setItem(key,String(Date.now()));}catch{}
    hide();
  });
  notice.hidden=false;
  observer?.observe(notice);
  document.querySelectorAll('.create-fixed,.card-primary-action,.client-bottom-nav,.install-banner').forEach(element=>observer?.observe(element));
  window.addEventListener('resize',schedule);window.addEventListener('scroll',schedule,{passive:true});window.addEventListener('storage',sync);
  position();
})();
