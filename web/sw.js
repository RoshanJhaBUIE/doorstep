// Shows a notice when the page is closed, and keeps the last good copy of the pages so they open without internet.
const HERE = new URL(self.registration.scope).pathname, STORE = 'doorstep' + HERE;
const LAST = ['api/shop/all', 'api/shop/day', 'api/front'];              // read without internet; everything else under api/ needs the shop
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || u.origin !== location.origin || !u.pathname.startsWith(HERE)) return;
  const path = u.pathname.slice(HERE.length), api = path.startsWith('api/');
  if (api && (!LAST.includes(path) || path === 'api/shop/day' && u.search)) return;
  e.respondWith((async () => {
    const box = await caches.open(STORE), name = HERE + path;          // a family's own key is in the address, so the address is not kept
    try {
      const r = await fetch(e.request);
      if (r.ok && !r.redirected) await box.put(name, r.clone());
      else if (r.status === 401) await box.delete(name);
      return r;
    } catch (err) {
      const old = await box.match(name);
      if (!old) throw err;
      if (!api) return old;
      return Response.json({ ...await old.json(), old: true });
    }
  })());
});
self.addEventListener('push', e => {
  const n = e.data?.json() ?? { title: 'Your shop', body: '', url: './' };
  e.waitUntil(self.registration.showNotification(n.title, { body: n.body, icon: 'icon.svg', data: n.url }));
});
self.addEventListener('notificationclick', e => {
  e.notification.close();
  e.waitUntil(self.clients.openWindow(new URL(e.notification.data, self.registration.scope).href));
});
