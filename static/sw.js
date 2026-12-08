// Jarvis service worker: only notifications (approve / cancel from the lock screen). No caching.
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('notificationclick', e => {
  e.notification.close();
  const id = e.notification.data && e.notification.data.id;
  e.waitUntil((async () => {
    // Yamen's own tap on Confirm / Cancel is the approval
    if (id && (e.action === 'ok' || e.action === 'no')) {
      try { await fetch('/api/confirm', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Jarvis': '1' }, body: JSON.stringify({ id, ok: e.action === 'ok' }) }); } catch (err) {}
      if (e.action === 'no') return;
    }
    const all = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
    if (all.length) return all[0].focus();
    return self.clients.openWindow('/');
  })());
});
