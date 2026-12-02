(() => {
  'use strict';
  const root = document.querySelector('[data-public-chat]'), C = window.VisioooChat;
  if (!root || !C) return;
  const find = s => root.querySelector(s), endpoint = root.dataset.publicChat;
  const panel = find('.vchat-panel'), heading = find('.vchat-heading'), log = find('[data-chat-messages]');
  const form = find('[data-chat-compose]'), text = form.querySelector('textarea'), send = form.querySelector('button');
  const error = find('[data-chat-error]'), name = find('[data-chat-name]'), notice = find('[data-chat-notice]');
  let state = null, expanded = true, busy = false, polling = false, olderLoading = false, pending = null, readSeq = 0, greeting = false, digest = '', lastPoll = 0;
  function render(prepending = false) {
    if (!state) return;
    find('[data-chat-title]').textContent = state.bot.title;
    find('[data-chat-name-label]').hidden = !!state.id;
    const unread = find('[data-chat-unread]'); unread.textContent = state.unreadCount; unread.hidden = expanded || !state.unreadCount;
    const notices = {WAITING: 'Вопрос передан владельцу. Если ошиблись в кодовом слове, попробуйте ещё раз — помощник продолжает отвечать до личного ответа.', ACTIVE:'Владелец ответил. Вы можете продолжить переписку.', CLOSED:'Диалог завершён. Если появится вопрос, напишите снова.'};
    notice.textContent = notices[state.status] || ''; notice.hidden = !notice.textContent;
    find('[data-chat-subtitle]').textContent = C.statusLabels[state.status];
    C.messages(log, {...state, prepending}, {welcome: greeting ? state.bot.welcome : '', welcomePending: !greeting, onOlder: older});
    markRead();
  }
  function accept(data, prepending = false) {
    if (state && data.lastSeq < state.lastSeq) return;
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
    try { await C.request(endpoint + '/read', {seq}); } catch { readSeq = previous; }
  }
  async function load() {
    if (polling || busy || document.hidden || (!expanded && Date.now()-lastPoll < 8000)) return;
    polling = true; lastPoll = Date.now();
    try {
      const data = await C.request(endpoint);
      if (!busy) { root.hidden = false; accept(data); if (!pending) C.error(error, ''); }
    } catch (e) {
      if (e.status === 404) root.hidden = true;
      else if (!root.hidden) C.error(error, e.message);
    } finally { polling = false; }
  }
  async function older() {
    if (!state?.messages.length || busy || olderLoading) return;
    olderLoading = true;
    try {
      const data = await C.request(endpoint + '?before=' + state.messages[0].seq);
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
    try { accept(await C.request(endpoint,pending)); text.value = ''; pending = null; log.scrollTop = log.scrollHeight; markRead(); }
    catch (e) {
      if (e.status && e.status < 500 && e.status !== 429) pending = null;
      C.error(error,e.message + (pending ? ' Нажмите отправить, чтобы повторить.' : ''));
    } finally { busy = false; text.readOnly = !!pending; name.disabled = !!pending; send.disabled = false; send.setAttribute('aria-label',pending ? 'Повторить отправку' : 'Отправить сообщение'); }
  });
  text.addEventListener('keydown', event => { if (event.key === 'Enter' && !event.shiftKey && !event.isComposing && matchMedia('(pointer:fine)').matches) { event.preventDefault(); form.requestSubmit(); } });
  heading.addEventListener('click', () => {
    expanded = !expanded; panel.hidden = !expanded; root.classList.toggle('is-collapsed',!expanded);
    heading.setAttribute('aria-expanded',String(expanded)); find('[data-chat-toggle]').textContent = expanded ? '−' : '+';
    if (expanded) { render(); load(); }
  });
  root.addEventListener('keydown', event => { if (event.key === 'Escape' && expanded) { heading.click(); heading.focus(); } });
  log.addEventListener('scroll',markRead, {passive:true});
  setTimeout(() => { greeting = true; render(); },1200);
  setInterval(load,3000); document.addEventListener('visibilitychange',load); window.addEventListener('online',load);
  function viewport() {
    const v = window.visualViewport;
    root.style.setProperty('--chat-keyboard', Math.max(0,window.innerHeight-(v ? v.height+v.offsetTop : window.innerHeight))+'px');
    root.style.setProperty('--chat-viewport', (v?.height || window.innerHeight)+'px');
  }
  window.visualViewport?.addEventListener('resize',viewport); window.visualViewport?.addEventListener('scroll',viewport); viewport();
  load();
})();
