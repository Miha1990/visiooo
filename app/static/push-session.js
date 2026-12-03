/* Stop this browser's delivery on an explicit logout without changing permission. */
(() => {
  if (!('serviceWorker' in navigator)) return;
  document.querySelectorAll('form[action="/accounts/logout"]').forEach(form => {
    let approved = false, busy = false;
    form.addEventListener('submit',async event => {
      if (approved) return;
      event.preventDefault(); if (busy) return; busy = true;
      const disconnect = async () => {
        const registration = await navigator.serviceWorker.getRegistration('/app/');
        if (!registration) return;
        const subscription = await registration.pushManager.getSubscription();
        if (subscription) {
          const csrf = form.querySelector('[name=csrfmiddlewaretoken]')?.value || '';
          await fetch('/app/push/subscription',{method:'POST',credentials:'same-origin',keepalive:true,
            headers:{'Content-Type':'application/json','X-CSRFToken':csrf},
            body:JSON.stringify({operation:'unsubscribe',endpoint:subscription.endpoint})});
        }
        const notifications = await registration.getNotifications();
        notifications.forEach(notification => notification.close());
      };
      try { await Promise.race([disconnect(),new Promise(resolve=>setTimeout(resolve,2000))]); } catch {}
      approved = true; busy = false; form.requestSubmit();
    });
  });
})();
