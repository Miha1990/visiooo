/* This worker does not intercept requests or cache account/card pages. */
self.addEventListener('install',event => event.waitUntil(self.skipWaiting()));
self.addEventListener('activate',event => event.waitUntil(self.clients.claim()));
self.addEventListener('push',event => {
  event.waitUntil((async () => {
    let data; try { data = event.data?.json(); } catch { return; }
    if (!data || typeof data.workspace !== 'string') return;
    if (data.expiresAt && (!Number.isFinite(Date.parse(data.expiresAt)) || Date.parse(data.expiresAt) <= Date.now())) return;
    // A shared phone must not show the previous account's notifications.
    let current;
    try { const r = await fetch('/app/push/config',{credentials:'include',cache:'no-store'}); if (!r.ok) return; current = await r.json(); } catch { return; }
    if (current.workspace !== data.workspace) return;
    if (data.kind !== 'test' && !current.preferences[data.kind === 'visit' ? 'visits' : data.kind]) return;
    await self.registration.showNotification(String(data.title || 'Visiooo'),{
      body:String(data.body || ''),icon:'/static/brand/android-icon-192.png',badge:'/static/brand/favicon-32.png',
      tag:String(data.tag || ''),data:{url:data.url || '/app/cards',workspace:data.workspace}});
  })());
});
self.addEventListener('notificationclick',event => {
  event.notification.close();
  event.waitUntil((async () => {
    const url = new URL(event.notification.data?.url || '/app/cards',self.location.origin);
    if (url.origin !== self.location.origin || !url.pathname.startsWith('/app/')) return;
    const windows = await self.clients.matchAll({type:'window',includeUncontrolled:true});
    for (const window of windows) if (new URL(window.url).origin === url.origin) { await window.navigate(url.href); await window.focus(); return; }
    await self.clients.openWindow(url.href);
  })());
});
