(() => {
  'use strict';
  const root = document.querySelector('[data-public-chat]'), C = window.VisioooChat;
  if (!root || !C) return;
  const find = s => root.querySelector(s), endpoint = root.dataset.publicChat;
  const identity = C.visitorIdentity ? C.visitorIdentity(root.dataset.chatAccount || endpoint) : {headers: () => ({}), remember() {}};
  async function request(url, body) {
    const result = await C.request(url, body, {headers: identity.headers()});
    const {visitorRecoveryToken, ...data} = result;
    identity.remember(visitorRecoveryToken);
    return data;
  }
  const chatWindow = find('.vchat-window'), launcher = find('[data-chat-launcher]'), heading = find('.vchat-heading'), log = find('[data-chat-messages]');
  const form = find('[data-chat-compose]'), text = form.querySelector('textarea'), send = form.querySelector('button');
  const error = find('[data-chat-error]'), name = find('[data-chat-name]'), notice = find('[data-chat-notice]');
  const sendStatus=C.sendStatus(form);
  let state = null, expanded = false, busy = false, polling = false, olderLoading = false, pending = null, readSeq = 0, greeting = false, digest = '', lastPoll = 0;
  function render(prepending = false) {
    if (!state) return;
    find('[data-chat-title]').textContent = state.bot.title;
    find('[data-chat-name-label]').hidden = !!state.id;
    const unread = find('[data-chat-unread]'); unread.textContent = state.unreadCount > 99 ? '99+' : state.unreadCount; unread.hidden = expanded || !state.unreadCount;
    launcher.setAttribute('aria-label','Открыть чат: '+state.bot.title+(state.unreadCount ? '. Непрочитанных сообщений: '+state.unreadCount : ''));
    launcher.classList.toggle('has-unread',!expanded && !!state.unreadCount);
    const notices = {CLOSED:'Диалог завершён. Если появится вопрос, напишите снова.'};
    notice.textContent = state.aiPending ? 'Помощник готовит ответ…' : notices[state.status] || ''; notice.hidden = !notice.textContent;
    find('[data-chat-subtitle]').textContent = state.needsReply?'Ожидаем ответ владельца':C.statusLabels[state.status];
    C.messages(log, {...state, prepending}, {welcome: greeting ? state.bot.welcome : '', welcomePending: !greeting, onOlder: older});
    markRead();
  }
  function accept(data, prepending = false) {
    if (state && state.id === data.id && data.lastSeq < state.lastSeq) return;
    if (state && state.id !== data.id) readSeq = 0;
    if (state && state.id === data.id) {
      const first = data.messages[0]?.seq || Infinity;
      const previous = state.messages.filter(m => m.seq < first);
      if (previous.length) { data.messages = [...previous, ...data.messages]; data.hasOlder = state.hasOlder; }
    }
    const next = JSON.stringify(data);
    state = data;
    if (next !== digest) { digest = next; render(prepending); }
  }
  async function markRead() {
    if (!state?.id || root.hidden || !expanded || document.hidden || !log.getClientRects().length || log.scrollHeight-log.scrollTop-log.clientHeight > 60 || state.lastSeq <= readSeq) return;
    const seq = state.lastSeq, previous = readSeq; readSeq = seq;
    try {
      await request(endpoint + '/read', {seq});
      if (state?.lastSeq === seq && state.unreadCount) { state.unreadCount = 0; render(); }
    } catch { readSeq = previous; }
  }
  async function load() {
    if (polling || busy || document.hidden || (!expanded && Date.now()-lastPoll < 8000)) return;
    polling = true; lastPoll = Date.now();
    try {
      const data = await request(C.pollUrl(endpoint,state));
      if (!busy) { root.hidden = false; if (!data.unchanged) accept(data); C.refreshDates(log);markRead(); scheduleViewport(); if (!pending) C.error(error, ''); }
    } catch (e) {
      if (e.status === 404) root.hidden = true;
      else if (!root.hidden) C.error(error, e.message);
    } finally { polling = false; }
  }
  async function older() {
    if (!state?.messages.length || busy || olderLoading) return;
    olderLoading = true;
    try {
      const data = await request(endpoint + '?before=' + state.messages[0].seq);
      const seqs = new Set(state.messages.map(m => m.seq));
      state = {...state, messages:[...data.messages.filter(m => !seqs.has(m.seq)),...state.messages],hasOlder:data.hasOlder}; render(true);
    } catch (e) { C.error(error,e.message); }
    finally { olderLoading = false; }
  }
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (busy || !state || (!pending && !text.value.trim())) return;
    pending ||= {message:text.value.trim(), name:name.value.trim(), requestId:C.uuid()};
    busy = true; text.readOnly = true; name.disabled = true; send.disabled = true; C.error(error,'');
    sendStatus('sending');send.setAttribute('aria-label','Отправляем сообщение');
    try { accept(await request(endpoint,pending)); text.value = ''; pending = null; log.scrollTop = log.scrollHeight;sendStatus('sent'); markRead(); }
    catch (e) {
      if (e.status && e.status < 500 && e.status !== 429) pending = null;
      sendStatus(pending?'pending':'');C.error(error,e.message);
    } finally { busy = false; text.readOnly = !!pending; name.disabled = !!pending; send.disabled = false; send.setAttribute('aria-label',pending ? 'Повторить отправку' : 'Отправить сообщение'); }
  });
  text.addEventListener('input',()=>{if(!pending)sendStatus('');});
  window.addEventListener('beforeunload',event=>{if(pending||text.value.trim()){event.preventDefault();event.returnValue='';}});
  text.addEventListener('keydown', event => { if (event.key === 'Enter' && !event.shiftKey && !event.isComposing && matchMedia('(pointer:fine)').matches) { event.preventDefault(); form.requestSubmit(); } });
  function setExpanded(value) {
    expanded = value; chatWindow.hidden = !expanded; launcher.hidden = expanded; root.classList.toggle('is-collapsed',!expanded);
    launcher.setAttribute('aria-expanded',String(expanded));
    if (expanded) {
      render(); load(); viewport();
      log.scrollTop = log.scrollHeight; markRead();
      // On phones, only an explicit tap in the composer opens the keyboard.
      if (matchMedia('(pointer:fine)').matches) text.focus({preventScroll:true});
      else heading.focus({preventScroll:true});
    } else {
      if (root.contains(document.activeElement)) document.activeElement.blur();
      launcher.focus({preventScroll:true}); render(); viewport();
    }
  }
  launcher.addEventListener('click',()=>setExpanded(true));
  heading.addEventListener('click',()=>setExpanded(false));
  root.addEventListener('keydown', event => { if (event.key === 'Escape' && expanded) { event.preventDefault(); setExpanded(false); } });
  log.addEventListener('scroll',markRead, {passive:true});
  setTimeout(() => { greeting = true; render(); },1200);
  setInterval(load,3000); document.addEventListener('visibilitychange',load); window.addEventListener('online',load);
  function viewport() {
    const v = window.visualViewport;
    const keyboard = Math.max(0,window.innerHeight-(v ? v.height+v.offsetTop : window.innerHeight));
    root.style.setProperty('--chat-keyboard', keyboard+'px');
    root.style.setProperty('--chat-viewport', (v?.height || window.innerHeight)+'px');
    root.classList.toggle('is-compact',keyboard>100 || (v?.height || window.innerHeight)<440);
    // Keep the circle above any fixed card actions that occupy the same corner.
    let lift=0;
    if (!expanded && !root.hidden) {
      root.style.setProperty('--chat-launcher-lift','0px');
      const rect=launcher.getBoundingClientRect();
      const obstacles=[];
      for (const element of document.querySelectorAll('.create-fixed,.card-primary-action,.install-banner,.cookie-notice')) {
        if (element.hidden || !element.getClientRects().length || getComputedStyle(element).position!=='fixed') continue;
        obstacles.push(element.getBoundingClientRect());
      }
      for (const other of obstacles.sort((a,b)=>b.top-a.top))
        if (rect.right>other.left && rect.left<other.right && other.bottom>rect.top-lift && other.top<rect.bottom-lift) lift=Math.max(lift,rect.bottom-other.top+12);
      lift = Math.min(lift,Math.max(0,rect.top-(v?.offsetTop||0)-12));
    }
    root.style.setProperty('--chat-launcher-lift',Math.max(0,lift)+'px');
  }
  let viewportFrame=0;
  function scheduleViewport(){if(!viewportFrame)viewportFrame=requestAnimationFrame(()=>{viewportFrame=0;viewport();});}
  window.visualViewport?.addEventListener('resize',scheduleViewport); window.visualViewport?.addEventListener('scroll',scheduleViewport); viewport();
  document.addEventListener('cookie-notice:change',scheduleViewport);
  window.addEventListener('resize',scheduleViewport);window.addEventListener('scroll',scheduleViewport,{passive:true});
  const observer=typeof ResizeObserver==='function'?new ResizeObserver(scheduleViewport):null;
  document.querySelectorAll('.create-fixed,.card-primary-action,.install-banner,.cookie-notice').forEach(element=>observer?.observe(element));
  load();
})();
