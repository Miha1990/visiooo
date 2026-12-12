(() => {
  'use strict';
  const root = document.querySelector('[data-chat-inbox]'), C = window.VisioooChat;
  if (!root || !C) return;
  const find = s => root.querySelector(s), form = find('[data-owner-compose]'), text = form.querySelector('textarea');
  const log = find('[data-owner-messages]'), error = find('[data-reply-error]'), list = find('[data-chat-threads]');
  const active = find('[data-active-thread]'), filter = find('[data-chat-filter]');
  const drafts = new Map(), pending = new Map();
  const sendStatus=C.sendStatus(form);
  let listSignature='',listRefreshPending=false;
  let selected = '', state = null, page = 1, pages = 1, loadingList = false, loadingThread = false, olderLoading = false, busy = false, generation = 0, readSeq = 0, signature = '';
  const threadUrl = id => root.dataset.threadBase + encodeURIComponent(id);
  function lock(value,sending=false) { busy = value; text.readOnly = value || pending.has(selected); form.querySelector('button').disabled = value;form.querySelector('button').textContent=value&&sending?'Отправляем…':pending.has(selected)?'Повторить':'Отправить'; find('[data-chat-close]').disabled = value || pending.has(selected); }
  async function loadList() {
    if (document.hidden) return;
    if (loadingList) { listRefreshPending=true; return; }
    loadingList = true;
    const requestedPage = page, requestedFilter = filter.value;
    try {
      const data = await C.request(`${root.dataset.chatInbox}?page=${page}&status=${encodeURIComponent(filter.value)}`);
      if (requestedPage !== page || requestedFilter !== filter.value) return;
      C.error(find('[data-inbox-error]'),''); pages = data.pages; page = data.page;
      find('[data-waiting-count]').textContent = `Непрочитанных сообщений: ${data.unreadCount} · Нужен ответ: ${data.unansweredCount||0}`;
      find('[data-page-label]').textContent = `${page} / ${pages}`;
      find('[data-page-prev]').disabled = page <= 1; find('[data-page-next]').disabled = page >= pages;
      const nextSignature=JSON.stringify([requestedFilter,data]);
      if(nextSignature===listSignature)return;
      listSignature=nextSignature;
      list.replaceChildren();
      if (!data.threads.length) list.append(C.node('p','vchat-notice',requestedFilter==='UNREAD'?'Все сообщения прочитаны. Остальные диалоги доступны в фильтре «Все диалоги».':'В этой категории пока нет диалогов.'));
      for (const thread of data.threads) {
        const button = C.node('button','vchat-thread-item'); button.type = 'button'; button.dataset.threadId = thread.id;
        button.setAttribute('aria-pressed',String(thread.id === selected));
        button.append(C.node('b','',thread.name),C.node('small','',C.statusLabels[thread.status]));
        const badges=C.node('div','vchat-thread-badges');
        if(thread.unreadCount)badges.append(C.node('span','vchat-thread-unread',`Непрочитано: ${thread.unreadCount}`));
        if(thread.needsReply)badges.append(C.node('span','vchat-thread-pending','Нужен ответ'));
        if(badges.children.length)button.append(badges);
        const preview = C.node('span');
        if (thread.preview.startsWith(C.prefix)) preview.textContent = 'Ответ помощника'; else preview.textContent = thread.preview;
        button.append(preview); button.addEventListener('click',() => choose(thread.id)); list.append(button);
      }
    } catch (e) { C.error(find('[data-inbox-error]'),e.message); }
    finally { loadingList = false; if(listRefreshPending){listRefreshPending=false;loadList();} }
  }
  function render(prepending = false) {
    if (!state) return;
    active.hidden = false; find('[data-inbox-placeholder]').hidden = true;
    find('[data-thread-name]').textContent = state.name;
    find('[data-thread-status]').textContent = state.status==='CLOSED'?C.statusLabels.CLOSED:state.needsReply?'Нужен ваш ответ':C.statusLabels[state.status];
    C.messages(log,{...state,prepending},{mine:'OWNER',onOlder:older}); markRead();
    const suggestion = find('[data-ai-suggestion-panel]');
    if (suggestion) {
      suggestion.hidden = !state.aiSuggestion && !state.aiPending;
      find('[data-ai-suggestion-text]').textContent = state.aiSuggestion || 'ИИ готовит подсказку…';
      find('[data-ai-use-suggestion]').hidden = !state.aiSuggestion;
    }
  }
  function accept(data) {
    if (state && data.lastSeq < state.lastSeq) return;
    if (state?.id === data.id) {
      const first = data.messages[0]?.seq || Infinity, previous = state.messages.filter(m=>m.seq<first);
      if (previous.length) { data.messages = [...previous,...data.messages]; data.hasOlder = state.hasOlder; }
    }
    const next = JSON.stringify(data); state = data;
    if (next !== signature) { signature = next; render(); }
  }
  async function loadThread() {
    if (!selected || loadingThread || busy || document.hidden) return;
    loadingThread = true; const id = selected, epoch = generation;
    try { const data = await C.request(C.pollUrl(threadUrl(id),state)); if (selected === id && generation === epoch && !busy) { if (!data.unchanged) accept(data); C.refreshDates(log);markRead();if(!pending.has(id))C.error(error,''); } }
    catch (e) { if (selected === id) C.error(error,e.message); }
    finally { loadingThread = false; }
  }
  function choose(id) {
    if (busy) return;
    if (selected) drafts.set(selected,text.value);
    selected = id; state = null; readSeq = 0; signature = ''; generation++;
    text.value = drafts.get(id) || ''; C.error(error,''); lock(false);
    sendStatus(pending.has(id)?'pending':'');
    active.hidden = true; find('[data-inbox-placeholder]').hidden = false; find('[data-inbox-placeholder]').textContent = 'Загружаем переписку…';
    log.replaceChildren(); root.classList.add('is-thread-open');
    list.querySelectorAll('button').forEach(button => button.setAttribute('aria-pressed',String(button.dataset.threadId === id)));
    // Let the previous load complete, then load the current selection.
    loadThread().finally(() => { if (!state && selected === id) setTimeout(loadThread,100); });
  }
  async function markRead() {
    if (!state || document.hidden || !log.getClientRects().length || !root.classList.contains('is-thread-open') || log.scrollHeight-log.scrollTop-log.clientHeight > 60 || state.lastSeq <= readSeq) return;
    const id = selected, seq = state.lastSeq, previous = readSeq; readSeq = seq;
    try { const data=await C.request(threadUrl(id),{operation:'read',seq});if(selected===id&&state?.lastSeq===seq){state.unreadCount=data.unreadCount;}loadList(); }
    catch { if (selected === id) readSeq = previous; }
  }
  async function older() {
    if (!state?.messages.length || busy || olderLoading) return;
    olderLoading = true;
    const id = selected;
    try {
      const data = await C.request(threadUrl(id)+'?before='+state.messages[0].seq);
      if (selected === id && state) { const seqs = new Set(state.messages.map(m=>m.seq)); state.messages = [...data.messages.filter(m=>!seqs.has(m.seq)),...state.messages]; state.hasOlder = data.hasOlder; render(true); }
    } catch (e) { C.error(error,e.message); }
    finally { olderLoading = false; }
  }
  form.addEventListener('submit',async event => {
    event.preventDefault(); if (!state || busy || (!pending.has(selected) && !text.value.trim())) return;
    const id = selected;
    if (!pending.has(id)) pending.set(id,{operation:'reply',message:text.value.trim(),requestId:C.uuid()});
    generation++; lock(true,true); C.error(error,'');
    sendStatus('sending');
    try { const data = await C.request(threadUrl(id),pending.get(id)); pending.delete(id); drafts.delete(id); text.value = ''; accept(data); log.scrollTop = log.scrollHeight;sendStatus('sent'); loadList(); }
    catch (e) { if (e.status && e.status < 500 && e.status !== 429) pending.delete(id);sendStatus(pending.has(id)?'pending':''); C.error(error,e.message); }
    finally { lock(false); form.querySelector('button').textContent = pending.has(id) ? 'Повторить' : 'Отправить'; }
  });
  text.addEventListener('input',() => { if (selected) drafts.set(selected,text.value);if(!pending.has(selected))sendStatus(''); });
  find('[data-ai-use-suggestion]')?.addEventListener('click',() => {
    if (busy || pending.has(selected) || !state?.aiSuggestion) return;
    if (text.value.trim() && !window.confirm('Заменить ваш черновик подсказкой ИИ?')) return;
    text.value = state.aiSuggestion; drafts.set(selected,text.value); text.focus();
  });
  find('[data-chat-close]').addEventListener('click',async () => {
    if (!state || busy) return;
    const id = selected; generation++; lock(true);
    try { accept(await C.request(threadUrl(id),{operation:'close',expectedLastSeq:state.lastSeq})); C.error(error,''); loadList(); }
    catch (e) { C.error(error,e.message); }
    finally { lock(false); loadThread(); }
  });
  find('[data-chat-back]').addEventListener('click',() => { if (!busy) { root.classList.remove('is-thread-open'); loadList(); } });
  filter.addEventListener('change',() => { page = 1; loadList().finally(loadList); });
  find('[data-page-prev]').addEventListener('click',() => { if (page>1) { page--; loadList(); } });
  find('[data-page-next]').addEventListener('click',() => { if (page<pages) { page++; loadList(); } });
  log.addEventListener('scroll',markRead,{passive:true});
  setInterval(loadList,8000); setInterval(loadThread,3000);
  document.addEventListener('visibilitychange',() => { loadList(); loadThread(); });
  window.addEventListener('online',() => { loadList(); loadThread(); });
  window.addEventListener('beforeunload',event => { if ([...drafts.values()].some(s=>s.trim()) || pending.size) { event.preventDefault(); event.returnValue = ''; } });
  const requestedStatus=new URLSearchParams(location.search).get('status');
  if(['UNREAD','UNANSWERED','WAITING','ACTIVE','CLOSED'].includes(requestedStatus))filter.value=requestedStatus;
  loadList();
  const requestedThread = new URLSearchParams(location.search).get('thread');
  if (/^[a-f0-9-]{36}$/.test(requestedThread || '')) choose(requestedThread);
})();
