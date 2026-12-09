(() => {
  const toggle = document.querySelector('.site-menu-toggle');
  if (!toggle) return;
  const header = toggle.closest('.header');
  const nav = document.getElementById(toggle.getAttribute('aria-controls'));
  if (!header || !nav) return;
  const mobile = window.matchMedia('(max-width:780px)');
  const setOpen = (open) => {
    header.classList.toggle('site-menu-open', open);
    toggle.setAttribute('aria-expanded', String(open));
    toggle.setAttribute('aria-label', open ? 'Закрыть меню' : 'Открыть меню');
  };
  header.classList.add('site-navigation-ready');
  toggle.hidden = false;
  toggle.addEventListener('click', () => setOpen(toggle.getAttribute('aria-expanded') !== 'true'));
  document.addEventListener('click', (event) => {
    if (!header.contains(event.target)) setOpen(false);
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && toggle.getAttribute('aria-expanded') === 'true') {
      setOpen(false);
      toggle.focus();
    }
  });
  nav.addEventListener('click', (event) => {
    if (event.target.closest('a')) setOpen(false);
  });
  header.addEventListener('focusout', (event) => {
    if (!header.contains(event.relatedTarget)) setOpen(false);
  });
  mobile.addEventListener('change', () => setOpen(false));
})();
