// Devices that visited before 2026-12-16 hold a worker that kept songs, and still ask for this file.
// This version deletes what was kept and removes itself.
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil((async () => {
  for (const kept of await caches.keys()) await caches.delete(kept);
  await self.registration.unregister();
})()));
