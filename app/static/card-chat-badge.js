(() => {
  const link = document.querySelector('[data-chat-waiting]');
  if (!link) return;
  let busy = false;
  async function load() {
    if (busy || document.hidden) return;
    busy = true;
    try {
      const r = await fetch(link.dataset.chatWaiting, {credentials:'same-origin',cache:'no-store'});
      if (r.ok) {
        const data = await r.json();
        const count = Math.max(0,Number(data.attentionCount)||0), badge = link.querySelector('[data-chat-waiting-count]');
        badge.textContent = count > 99 ? '99+' : String(count);
        badge.hidden = !count;
        link.setAttribute('aria-label',count ? `Диалоги аккаунта: требуют внимания ${count}` : 'Диалоги аккаунта');
      }
      else if (r.status === 404) link.hidden = true;
    } catch {} finally { busy = false; }
  }
  load(); setInterval(load,8000); document.addEventListener('visibilitychange',load);
  window.addEventListener('pageshow',load); window.addEventListener('online',load);
})();
