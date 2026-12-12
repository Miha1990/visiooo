(() => {
  'use strict';
  const links = [...document.querySelectorAll('.ai-tabs a')];
  const panels = links.map(a => document.querySelector(a.getAttribute('href'))).filter(Boolean);
  const submitted = document.getElementById('ai-submitted');
  const post = submitted ? JSON.parse(submitted.textContent) : null;
  const initial = post?.operation === 'goals' ? '#ai-goals' : post && post.operation !== 'settings' ? '#ai-knowledge' : location.hash;
  function show(hash) {
    if (!links.some(a => a.getAttribute('href') === hash)) hash = '#ai-main';
    panels.forEach(panel => { panel.hidden = '#' + panel.id !== hash; });
    const separateForm = ['#ai-knowledge', '#ai-goals'].includes(hash);
    document.querySelector('[data-ai-config]').hidden = separateForm;
    document.querySelector('[data-ai-check]').hidden = separateForm;
    links.forEach(a => a.setAttribute('aria-current', String(a.getAttribute('href') === hash)));
  }
  links.forEach(link => link.addEventListener('click',event => {
    event.preventDefault(); const hash = link.getAttribute('href'); show(hash); history.replaceState(null,'',hash);
  }));
  // Required fields inside hidden sections must still be reachable on validation failure.
  document.querySelector('[data-ai-config]')?.addEventListener('invalid', event => {
    const panel = event.target.closest('.panel'); if (panel) show('#' + panel.id);
  }, true);
  show(initial);
  const goals = document.querySelector('[data-ai-goals]');
  goals?.querySelector('[data-add-goal]').addEventListener('click', () => {
    const total = goals.elements.namedItem('goals-TOTAL_FORMS');
    const index = Number(total.value);
    const status = goals.querySelector('[data-goals-status]');
    if (index >= 16) { status.textContent = 'Можно добавить до 16 целей. Ненужные цели можно выключить.'; return; }
    const template = document.getElementById('ai-empty-goal');
    const fragment = template.content.cloneNode(true);
    fragment.querySelectorAll('*').forEach(element => {
      for (const attr of ['name', 'id', 'for']) {
        if (element.hasAttribute(attr)) element.setAttribute(attr, element.getAttribute(attr).replaceAll('__prefix__', String(index)));
      }
    });
    const id = 'custom_' + crypto.randomUUID();
    fragment.querySelector('[name="goals-' + index + '-id"]').value = id;
    fragment.querySelector('[name="primary"]').value = id;
    fragment.querySelector('[name="goals-' + index + '-enabled"]').checked = true;
    fragment.querySelector('[data-goal-row]').open = true;
    goals.querySelector('[data-goal-list]').append(fragment);
    total.value = String(index + 1);
    goals.elements.namedItem('goals-' + index + '-name').focus();
    status.textContent = 'Новая цель добавлена в форму. Заполните её и сохраните цели визитки.';
  });
  // Bound goal forms are rendered by Django with their field errors and values.
  if (post?.operation === 'goals') return;
  const saved = document.getElementById('ai-submitted');
  if (!saved) return;
  const data = JSON.parse(saved.textContent);
  const form = data.operation === 'settings' ? document.querySelector('[data-ai-config]') :
    data.entry_id ? [...document.forms].find(f => f.elements.entry_id?.value === data.entry_id) : document.querySelector('[data-ai-knowledge]');
  if (!form) return;
  if (form.closest('details')) form.closest('details').open = true;
  for (const [name, value] of Object.entries(data)) {
    if (['version', 'csrfmiddlewaretoken', 'operation'].includes(name)) continue;
    const field = form.elements.namedItem(name);
    if (field && field.type !== 'checkbox') field.value = value;
  }
  if (data.operation === 'settings') form.elements.enabled.checked = data.enabled === 'on';
  else if (form.elements.entry_enabled) form.elements.entry_enabled.checked = data.entry_enabled === 'on';
})();
