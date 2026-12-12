(() => {
  'use strict';
  const root = document.querySelector('[data-chat-settings]'), C = window.VisioooChat;
  if (!root || !C) return;
  const form = root.querySelector('form'), list = root.querySelector('[data-chat-rules]');
  const initial = JSON.parse(document.getElementById('card-chat-config').textContent);
  const field = key => root.querySelector('[data-bot-' + key + ']');
  field('enabled').checked = initial.enabled;
  field('ai-enabled').checked = initial.ai?.enabled === true;
  field('ai-prompt').value = initial.ai?.prompt || '';
  for (const key of ['title','welcome','fallback']) field(key).value = initial[key];
  let version = Number(root.dataset.version), dirty = false, uploads = 0;
  const status = root.querySelector('[data-chat-settings-status]'), submit = root.querySelector('[data-chat-settings-submit]');
  function collect() {
    return {enabled:field('enabled').checked,title:field('title').value,welcome:field('welcome').value,fallback:field('fallback').value,
      ai:{enabled:field('ai-enabled').checked,prompt:field('ai-prompt').value},
      rules:[...list.children].map(section => ({id:section.dataset.id,enabled:section.querySelector('[data-rule-enabled]').checked,
        triggers:section.querySelector('[data-rule-triggers]').value.split(',').map(s=>s.trim()).filter(Boolean),
        answer:C.prefix + section.querySelector('[contenteditable]').innerHTML}))};
  }
  function updateOrder() {
    [...list.children].forEach((section,i) => { section.querySelector('[data-rule-up]').disabled = i === 0; section.querySelector('[data-rule-down]').disabled = i === list.children.length-1; });
    root.querySelector('[data-add-chat-rule]').disabled = list.children.length >= 100;
  }
  function add(rule = {id:C.uuid(),enabled:true,triggers:[],answer:''}) {
    if (list.children.length >= 100) return;
    const section = document.getElementById('chat-rule-template').content.firstElementChild.cloneNode(true);
    section.dataset.id = rule.id;
    section.querySelector('[data-rule-enabled]').checked = rule.enabled;
    section.querySelector('[data-rule-triggers]').value = rule.triggers.join(', ');
    const editor = section.querySelector('[contenteditable]'), preview = section.querySelector('[data-rule-preview]');
    const error = section.querySelector('[data-rule-error]'), file = section.querySelector('[data-rich-file]');
    if (rule.answer.startsWith(C.prefix)) C.rich(editor,rule.answer); else editor.textContent = rule.answer;
    let range = null;
    function remember() {
      const selection = getSelection();
      if (selection.rangeCount && editor.contains(selection.anchorNode)) range = selection.getRangeAt(0).cloneRange();
    }
    function restore() {
      editor.focus();
      const selection = getSelection(); selection.removeAllRanges();
      if (range && editor.contains(range.commonAncestorContainer)) selection.addRange(range);
      else { const r = document.createRange(); r.selectNodeContents(editor); r.collapse(false); selection.addRange(r); }
    }
    function refresh() { C.rich(preview,C.prefix+editor.innerHTML); dirty = true; }
    function insert(el) {
      restore(); const r = getSelection().getRangeAt(0); r.deleteContents(); r.insertNode(el); r.setStartAfter(el); r.collapse(true); getSelection().removeAllRanges(); getSelection().addRange(r); remember(); refresh();
    }
    editor.addEventListener('keyup',remember); editor.addEventListener('pointerup',remember); editor.addEventListener('blur',remember);
    editor.addEventListener('input',refresh);
    editor.addEventListener('paste',event => { event.preventDefault(); restore(); document.execCommand('insertText',false,event.clipboardData.getData('text/plain')); remember(); refresh(); });
    editor.addEventListener('drop',event => event.preventDefault());
    section.querySelector('.vchat-format').addEventListener('pointerdown',remember);
    section.querySelectorAll('[data-format],[data-block]').forEach(button => button.addEventListener('click',() => {
      restore(); document.execCommand(button.dataset.format || 'formatBlock',false,button.dataset.block || null); remember(); refresh();
    }));
    section.querySelector('[data-rich-link]').addEventListener('click',() => {
      const url = window.prompt('Адрес ссылки (https://…). Пустое поле убирает ссылку.', 'https://');
      if (url === null) return;
      if (url && !C.safeUrl(url)) { C.error(error,'Укажите адрес с http:// или https://.'); return; }
      restore();
      if (!url) document.execCommand('unlink');
      else if (getSelection().isCollapsed) { const a = C.node('a','',url); a.href = url; a.target = '_blank'; a.rel = 'noopener noreferrer'; insert(a); }
      else document.execCommand('createLink',false,url);
      remember(); refresh(); C.error(error,'');
    });
    section.querySelector('[data-rich-button]').addEventListener('click',() => {
      const label = window.prompt('Надпись на кнопке'); if (!label?.trim()) return;
      const url = window.prompt('Адрес кнопки (https://…)','https://'); if (url === null) return;
      if (!C.safeUrl(url)) { C.error(error,'Укажите адрес с http:// или https://.'); return; }
      const a = C.node('a','',label.trim()); a.href = url; a.target = '_blank'; a.rel = 'noopener noreferrer'; a.dataset.chatButton = 'true'; insert(a); C.error(error,'');
    });
    section.querySelector('[data-rich-image]').addEventListener('click',() => { remember(); file.click(); });
    file.addEventListener('change',async () => {
      if (!file.files[0]) return;
      const body = new FormData(); body.append('file',file.files[0]);
      uploads++; submit.disabled = true; C.error(error,'Загружаем картинку…');
      try {
        const csrf = form.querySelector('[name=csrfmiddlewaretoken]').value;
        const data = await C.request(root.dataset.uploadUrl,undefined,{method:'POST',headers:{'X-CSRFToken':csrf},body});
        if (section.isConnected) { const image = C.node('img'); image.src = data.url; image.alt = ''; insert(image); C.error(error,''); }
      } catch (e) { C.error(error,e.message); }
      finally { uploads--; submit.disabled = uploads > 0; file.value = ''; }
    });
    editor.addEventListener('click',event => {
      if (event.target.tagName !== 'IMG') return;
      event.preventDefault();
      const image = event.target, link = image.closest('a');
      const url = window.prompt('Ссылка картинки. Пустое поле убирает ссылку.', link?.getAttribute('href') || '');
      if (url === null) return;
      if (url && !C.safeUrl(url)) { C.error(error,'Укажите адрес с http:// или https://.'); return; }
      if (link) link.replaceWith(...link.childNodes);
      if (url) { const a = C.node('a'); a.href = url; a.target = '_blank'; a.rel = 'noopener noreferrer'; image.replaceWith(a); a.append(image); }
      refresh(); C.error(error,'');
    });
    section.querySelector('[data-rule-delete]').addEventListener('click',() => { section.remove(); dirty = true; updateOrder(); });
    section.querySelector('[data-rule-up]').addEventListener('click',() => { if (section.previousElementSibling) list.insertBefore(section,section.previousElementSibling); dirty = true; updateOrder(); });
    section.querySelector('[data-rule-down]').addEventListener('click',() => { if (section.nextElementSibling) list.insertBefore(section.nextElementSibling,section); dirty = true; updateOrder(); });
    C.rich(preview,rule.answer); list.append(section); updateOrder();
  }
  initial.rules.forEach(add); dirty = false;
  root.querySelector('[data-chat-export-legacy]')?.addEventListener('click',() => {
    const data = document.getElementById('chat-legacy-configs').textContent;
    const url = URL.createObjectURL(new Blob([data],{type:'application/json;charset=utf-8'}));
    const link = C.node('a'); link.href = url; link.download = 'chat-original-settings.json';
    document.body.append(link); link.click(); link.remove(); setTimeout(() => URL.revokeObjectURL(url),1000);
  });
  root.querySelector('[data-add-chat-rule]').addEventListener('click',() => { add(); dirty = true; list.lastElementChild?.querySelector('input[data-rule-triggers]').focus(); });
  form.addEventListener('input',() => { dirty = true; });
  form.addEventListener('submit',async event => {
    event.preventDefault(); if (uploads || form.inert) return;
    form.inert = true; submit.disabled = true; C.error(status,'Сохраняем…');
    try { const data = await C.request(root.dataset.chatSettings,{config:collect(),version}); version = data.version; dirty = false; C.error(status,'Настройки сохранены.'); }
    catch (e) { C.error(status,e.message); }
    finally { form.inert = false; submit.disabled = false; }
  });
  root.querySelector('[data-chat-test-send]').addEventListener('click',async event => {
    const button = event.currentTarget, result = root.querySelector('[data-chat-test-status]'); button.disabled = true;
    result.textContent = 'Готовим ответ…';
    try { const data = await C.request(root.dataset.previewUrl,{config:collect(),message:root.querySelector('[data-chat-test]').value}); result.textContent = data.source === 'ollama' ? 'Ответ модели Ollama.' : data.source === 'fallback' ? 'ИИ недоступен — вопрос будет передан вам. Проверьте настройки API на сервере.' : data.matched ? 'Найден ответ по кодовому слову.' : 'Совпадений нет — вопрос будет передан вам.'; C.rich(root.querySelector('[data-chat-test-answer]'),data.answer); }
    catch (e) { result.textContent = e.message; }
    finally { button.disabled = false; }
  });
  window.addEventListener('beforeunload',event => { if (dirty || uploads) { event.preventDefault(); event.returnValue = ''; } });
})();
