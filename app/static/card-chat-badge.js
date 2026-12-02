(() => {
  const link = document.querySelector('[data-chat-waiting]');
  if (!link) return;
  let busy = false;
  async function load() {
    if (busy || document.hidden) return;
    busy = true;
    try {
      const r = await fetch(link.dataset.chatWaiting, {credentials:'same-origin',cache:'no-store'});
      if (r.ok) { const data = await r.json(); link.querySelector('[data-chat-waiting-count]').textContent = data.waiting ? `(${data.waiting})` : ''; }
      else if (r.status === 404) link.closest('p').hidden = true;
    } catch {} finally { busy = false; }
  }
  load(); setInterval(load,8000); document.addEventListener('visibilitychange',load);
})();
