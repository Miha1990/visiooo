(() => {
  'use strict';
  const prefix = '<!--spch-rich-v1-->';
  function node(tag, className, text) {
    const el = document.createElement(tag);
    if (className) el.className = className;
    if (text !== undefined) el.textContent = text;
    return el;
  }
  async function request(url, body, options = {}) {
    const csrf = document.cookie.split('; ').find(s => s.startsWith('csrftoken='))?.split('=')[1] || '';
    const response = await fetch(url, {credentials: 'same-origin', cache: 'no-store', ...options,
      ...(body === undefined ? {} : {method: 'POST', headers: {...options.headers, 'Content-Type': 'application/json', 'X-CSRFToken': decodeURIComponent(csrf)}, body: JSON.stringify(body)})});
    let data;
    try { data = await response.json(); } catch { data = {}; }
    if (!response.ok) {
      const fallback = response.status === 403
        ? 'Не удалось подтвердить сеанс чата (HTTP 403). Закройте визитку и откройте её заново.'
        : response.status === 404 ? 'Чат сейчас недоступен.'
        : `Не удалось выполнить запрос (HTTP ${response.status}). Повторите попытку.`;
      const error = new Error(data.error || fallback);
      error.status = response.status;
      throw error;
    }
    return data;
  }
  function pollUrl(url,state) {
    if (!state?.pollToken) return url;
    return url + (url.includes('?') ? '&' : '?') + 'pollToken=' + encodeURIComponent(state.pollToken);
  }
  function safeUrl(value) {
    try { const u = new URL(value); return ['http:', 'https:'].includes(u.protocol) && !/[\s\\]/.test(value); } catch { return false; }
  }
  function plain(target, text) {
    const links = /\[([^\]\r\n]+)\]\((https?:\/\/[^\s<>"'`]+)|(https?:\/\/[^\s<>"'`]+)/g;
    let cursor = 0, match;
    while ((match = links.exec(text))) {
      target.append(document.createTextNode(text.slice(cursor, match.index)));
      let url = match[2] || match[3], label, end = links.lastIndex;
      if (match[2]) {
        // Find the Markdown delimiter while preserving balanced URL parentheses.
        let depth = 0, closing = -1;
        for (let i = 0; i < url.length; i++) {
          if (url[i] === '(') depth++;
          else if (url[i] === ')') {
            if (!depth) { closing = i; break; }
            depth--;
          }
        }
        if (closing >= 0) {
          end = match.index + match[0].length - url.length + closing + 1;
          url = url.slice(0, closing); label = match[1];
        } else target.append(document.createTextNode(`[${match[1]}](`));
      }
      if (label === undefined) {
        // Sentence punctuation and unmatched wrappers are not part of a bare URL.
        // Never trim token characters such as underscores, hyphens or internal dots.
        const pairs = {')': '(', ']': '[', '}': '{'};
        while (url) {
          const last = url.at(-1), opening = pairs[last];
          const unbalanced = opening && url.split(last).length > url.split(opening).length;
          if (!/[.,!?;:…»”’]/.test(last) && !unbalanced) break;
          url = url.slice(0, -1); end--;
        }
      }
      if (safeUrl(url)) {
        const a = node('a', '', label === undefined ? url : label);
        a.href = url; a.target = '_blank'; a.rel = 'noopener noreferrer'; target.append(a);
      } else target.append(document.createTextNode(label === undefined ? url : text.slice(match.index, end)));
      cursor = end; links.lastIndex = end;
    }
    target.append(document.createTextNode(text.slice(cursor)));
  }
  function rich(target, value) {
    target.replaceChildren();
    if (!value.startsWith(prefix)) { plain(target, value); return; }
    // Defense in depth: only recreate the small vocabulary of article answers.
    const parsed = new DOMParser().parseFromString(value.slice(prefix.length), 'text/html');
    const tags = new Set(['P','DIV','BR','SPAN','STRONG','B','EM','I','U','S','STRIKE','UL','OL','LI','BLOCKQUOTE','H2','H3','A','IMG']);
    const styles = {'text-align': ['left','right','center','justify'], 'font-weight': ['bold','700','400','normal'], 'font-style': ['normal','italic'], 'text-decoration': ['underline','line-through']};
    function copy(source, parent) {
      if (source.nodeType === 3) { parent.append(document.createTextNode(source.textContent)); return; }
      if (source.nodeType !== 1 || ['SCRIPT','STYLE','SVG','MATH','IFRAME','OBJECT','TEMPLATE'].includes(source.tagName)) return;
      if (!tags.has(source.tagName)) { source.childNodes.forEach(child => copy(child, parent)); return; }
      const el = document.createElement(source.tagName.toLowerCase());
      if (source.tagName === 'A' && safeUrl(source.getAttribute('href') || '')) {
        el.href = source.getAttribute('href'); el.target = '_blank'; el.rel = 'noopener noreferrer';
        if (source.dataset.chatButton === 'true') el.dataset.chatButton = 'true';
      }
      if (source.tagName === 'IMG') {
        const src = source.getAttribute('src') || '';
        if (!/^\/chat-images\/[a-f0-9-]{36}\.webp$/.test(src)) return;
        el.src = src; el.alt = (source.getAttribute('alt') || '').slice(0,240); el.loading = 'lazy';
      }
      for (const [key, values] of Object.entries(styles)) if (values.includes(source.style.getPropertyValue(key))) el.style.setProperty(key, source.style.getPropertyValue(key));
      source.childNodes.forEach(child => copy(child, el)); parent.append(el);
    }
    parsed.body.childNodes.forEach(child => copy(child, target));
  }
  const statusLabels = {BOT: 'Отвечает помощник', WAITING: 'Ждёт ответа владельца', ACTIVE: 'Личная переписка', CLOSED: 'Диалог завершён'};
  function dayKey(date) {
    return [date.getFullYear(),String(date.getMonth()+1).padStart(2,'0'),String(date.getDate()).padStart(2,'0')].join('-');
  }
  function dayLabel(date, now = new Date()) {
    if (dayKey(date) === dayKey(now)) return 'Сегодня';
    const yesterday = new Date(now.getFullYear(),now.getMonth(),now.getDate()-1);
    if (dayKey(date) === dayKey(yesterday)) return 'Вчера';
    return date.toLocaleDateString('ru-RU',{day:'numeric',month:'long',...(date.getFullYear()!==now.getFullYear()?{year:'numeric'}:{})});
  }
  function refreshDates(target) {
    const now = new Date();
    target.querySelectorAll('[data-chat-date]').forEach(label => {
      label.textContent = dayLabel(new Date(label.dataset.chatDate+'T12:00:00'),now);
    });
  }
  function receipt(message,data,mine){return message.role===mine?(message.seq<=data.readThrough?'read':'sent'):null;}
  function sendStatus(form){
    const status=node('p','vchat-send-status');status.hidden=true;status.setAttribute('role','status');status.setAttribute('aria-live','polite');form.insertAdjacentElement('afterend',status);
    return state=>{status.dataset.state=state;status.textContent=({sending:'Отправляем…',sent:'Отправлено',pending:'Отправка не подтверждена. Повторите — сообщение не продублируется.'})[state]||'';status.hidden=!status.textContent;};
  }
  function messages(target, data, {mine = 'VISITOR', welcome = '', welcomePending = false, onOlder} = {}) {
    const atBottom = target.scrollHeight - target.scrollTop - target.clientHeight < 60;
    const oldHeight = target.scrollHeight, oldTop = target.scrollTop;
    const fragment = document.createDocumentFragment();
    if (data.hasOlder && onOlder) {
      const more = node('button', 'vchat-older', 'Предыдущие сообщения'); more.type = 'button'; more.addEventListener('click', onOlder); fragment.append(more);
    }
    let group, currentDay = '';
    const groupFor = date => {
      const key = dayKey(date);
      if (key !== currentDay) {
        currentDay = key; group = node('div','vchat-day-group'); group.dataset.chatDay = key;
        const label = node('div','vchat-date',dayLabel(date)); label.dataset.chatDate = key;
        group.append(label); fragment.append(group);
      }
      return group;
    };
    // The synthetic welcome belongs to the beginning of the history, not every page.
    if ((welcome || welcomePending) && !data.hasOlder) {
      const greeting = node('div', 'vchat-bubble');
      greeting.append(node('div', welcomePending ? 'vchat-typing' : 'vchat-rich', welcomePending ? '• • •' : welcome));
      groupFor(data.messages.length ? new Date(data.messages[0].at) : new Date()).append(greeting);
    }
    for (const message of data.messages) {
      const bubble = node('div', `vchat-bubble${message.role === mine ? ' is-mine' : ''}`);
      bubble.dataset.seq = message.seq;
      const text = node('div', 'vchat-rich');
      if (message.role === 'BOT') rich(text, message.text); else plain(text, message.text);
      const date = new Date(message.at), label = date.toLocaleTimeString('ru-RU', {hour:'2-digit',minute:'2-digit'});
      const time = node('time','vchat-time',label); time.dateTime = message.at;
      time.title = date.toLocaleString('ru-RU') + (message.role === mine ? (message.seq <= data.readThrough ? ' · Прочитано' : ' · Отправлено') : '');
      const delivery=receipt(message,data,mine);
      if(delivery){const mark=node('span','vchat-receipt',delivery==='read'?'✓✓':'✓');mark.dataset.state=delivery;mark.setAttribute('aria-label',delivery==='read'?'Прочитано':'Отправлено');mark.title=delivery==='read'?'Прочитано':'Отправлено';time.append(mark);}
      bubble.append(text,time); groupFor(date).append(bubble);
    }
    target.replaceChildren(fragment);
    if (atBottom) target.scrollTop = target.scrollHeight;
    else target.scrollTop = oldTop + (data.prepending ? target.scrollHeight - oldHeight : 0);
  }
  function error(target, value) { target.textContent = value || ''; target.hidden = !value; }
  function uuid() {
    if (crypto.randomUUID) return crypto.randomUUID();
    const b = crypto.getRandomValues(new Uint8Array(16)); b[6] = b[6] & 15 | 64; b[8] = b[8] & 63 | 128;
    return [...b].map((v,i) => ([4,6,8,10].includes(i) ? '-' : '') + v.toString(16).padStart(2,'0')).join('');
  }
  window.VisioooChat = {prefix, node, request, pollUrl, safeUrl, rich, messages, error, uuid, statusLabels, dayKey, dayLabel, refreshDates,receipt,sendStatus};
})();
