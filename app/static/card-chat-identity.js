(() => {
  'use strict';
  const C = window.VisioooChat;
  if (!C) return;
  C.visitorIdentity = account => {
    const key = `visiooo-chat-recovery-v1:${account}`;
    let credential = '';
    try { credential = window.localStorage.getItem(key) || ''; } catch (_) { /* Cookie-only browsers still work. */ }
    if (credential.length > 2048) credential = '';
    return {
      headers: () => {
        const headers = credential ? {'X-Chat-Recovery': credential} : {};
        const initData = window.WebApp?.initData;
        if (typeof initData === 'string' && initData && initData.length <= 16384) headers['X-Chat-Max-Init-Data'] = initData;
        return headers;
      },
      remember(value) {
        if (typeof value !== 'string' || !value || value.length > 2048 || value === credential) return;
        credential = value;
        try { window.localStorage.setItem(key, value); } catch (_) { /* Keep it in memory for this opening. */ }
      },
    };
  };
})();
