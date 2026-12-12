(() => {
  'use strict';
  const links = [...document.querySelectorAll('.ai-tabs a')];
  const panels = links.map(a => document.querySelector(a.getAttribute('href'))).filter(Boolean);
  const submitted = document.getElementById('ai-submitted');
  const post = submitted ? JSON.parse(submitted.textContent) : null;
  const initial = post && post.operation !== 'settings' ? '#ai-knowledge' : location.hash;
  function show(hash) {
    if (!links.some(a => a.getAttribute('href') === hash)) hash = '#ai-main';
    panels.forEach(panel => { panel.hidden = '#' + panel.id !== hash; });
    document.querySelector('[data-ai-config]').hidden = hash === '#ai-knowledge';
    document.querySelector('[data-ai-check]').hidden = hash === '#ai-knowledge';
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
