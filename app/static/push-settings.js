(() => {
  'use strict';
  const root = document.querySelector('[data-push-settings]'); if (!root) return;
  const find = s => root.querySelector(s), form = find('[data-push-preferences]');
  const status = find('[data-push-status]'), state = find('[data-push-device-state]');
  const enable = find('[data-push-enable]'), disable = find('[data-push-disable]'), test = find('[data-push-test]');
  let config, registration, subscription, busy = false;
  async function request(url,body) {
    const r = await fetch(url,{credentials:'same-origin',cache:'no-store',...(body ? {method:'POST',headers:{'Content-Type':'application/json','X-CSRFToken':form.querySelector('[name=csrfmiddlewaretoken]').value},body:JSON.stringify(body)} : {})});
    const data = await r.json(); if (!r.ok) throw new Error(data.error || 'Не удалось сохранить настройки.'); return data;
  }
  function show(connected) { enable.hidden = connected; disable.hidden = test.hidden = !connected; state.textContent = connected ? 'Уведомления подключены в этом браузере.' : 'Уведомления на этом устройстве не подключены.'; }
  async function init() {
    try {
      config = await request('/app/push/config');
      root.querySelectorAll('[data-push-option]').forEach(input => { input.checked = !!config.preferences[input.dataset.pushOption]; });
      if (!window.isSecureContext || !('serviceWorker' in navigator) || !('PushManager' in window) || !('Notification' in window)) { state.textContent = 'Этот браузер пока не поддерживает push. На iPhone откройте приложение с экрана «Домой».'; return; }
      if (!config.publicKey) { state.textContent = 'Уведомления ещё не настроены на сервере.'; return; }
      registration = await navigator.serviceWorker.register('/app/push-worker.js',{scope:'/app/'});
      await navigator.serviceWorker.ready;
      subscription = await registration.pushManager.getSubscription();
      // Registration here never requests notification permission or changes accounts.
      let connected = false;
      if (subscription && Notification.permission === 'granted') {
        const digest = await crypto.subtle.digest('SHA-256',new TextEncoder().encode(subscription.endpoint));
        connected = config.devices.includes([...new Uint8Array(digest)].map(n=>n.toString(16).padStart(2,'0')).join(''));
      }
      show(connected); enable.disabled = false;
      if (Notification.permission === 'denied') state.textContent = 'Уведомления запрещены браузером. Разрешите их в настройках сайта.';
    } catch (e) { status.textContent = e.message; }
  }
  form.addEventListener('submit',async event => {
    event.preventDefault(); if (!config || busy) return; busy = true; const button = find('[data-push-save]'); button.disabled = true;
    try { const preferences = Object.fromEntries([...root.querySelectorAll('[data-push-option]')].map(e=>[e.dataset.pushOption,e.checked])); const data = await request('/app/push/preferences',{preferences,version:config.version}); config.version = data.version; find('[data-push-save-status]').textContent = 'Выбор сохранён.'; }
    catch(e) { find('[data-push-save-status]').textContent = e.message; } finally { busy = false; button.disabled = false; }
  });
  function key(value) { const raw = atob(value.replace(/-/g,'+').replace(/_/g,'/')); return Uint8Array.from(raw,c=>c.charCodeAt(0)); }
  enable.addEventListener('click',async () => {
    if (busy) return; busy = true; enable.disabled = true; status.textContent = '';
    try {
      // Keep the permission request in the user's direct click handler (iOS).
      const permission = await Notification.requestPermission();
      if (permission !== 'granted') throw new Error('Разрешите уведомления в настройках браузера.');
      subscription = await registration.pushManager.getSubscription() || await registration.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:key(config.publicKey)});
      await request('/app/push/subscription',{subscription:subscription.toJSON()}); show(true);
    } catch(e) { status.textContent = e.message; } finally { busy = false; enable.disabled = false; }
  });
  disable.addEventListener('click',async () => {
    if (busy || !subscription) return; busy = true;
    try { await request('/app/push/subscription',{operation:'unsubscribe',endpoint:subscription.endpoint}); await subscription.unsubscribe(); subscription = null; show(false); }
    catch(e) { status.textContent = e.message; } finally { busy = false; }
  });
  test.addEventListener('click',async () => {
    if (busy || !subscription) return; busy = true;
    try { await request('/app/push/subscription',{operation:'test',endpoint:subscription.endpoint}); status.textContent = 'Проверка поставлена в очередь. Уведомление появится после доставки браузером.'; }
    catch(e) { status.textContent = e.message; } finally { busy = false; }
  });
  init();
})();
