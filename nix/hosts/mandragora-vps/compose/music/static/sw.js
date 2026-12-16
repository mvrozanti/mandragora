importScripts('/store.js');

const { CHUNK, SignedOut, Missing, chunk } = self.SongStore;
const SHELL = /^\/($|player\.|viz\.js|horizon\.js|store\.js|theme\.|components\.css|favicon\.svg)/;
const SHELL_CACHE = 'shell-v2', FIXED_CACHE = 'fixed-v2';
const FIXED = /^\/(shapes|fonts)\//;
const PATIENCE = 4000;

self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil((async () => {
  const keys = await caches.keys();
  await Promise.all(keys.filter(k => (k.startsWith('shell') || k.startsWith('fixed')) && k !== SHELL_CACHE && k !== FIXED_CACHE).map(k => caches.delete(k)));
  await self.clients.claim();
})()));

async function song(request, url) {
  const asked = /^bytes=(\d+)-(\d*)$/.exec(request.headers.get('range') || '');
  const from = asked ? Number(asked[1]) : 0;
  let total;
  try {
    ({ total } = await chunk(url, Math.floor(from / CHUNK), request.signal));
  } catch (e) {
    return new Response(null, { status: e instanceof SignedOut ? 401 : e instanceof Missing ? 404 : 503 });
  }
  const to = asked?.[2] ? Math.min(Number(asked[2]), total - 1) : total - 1;
  if (from > to) return new Response(null, { status: 416, headers: { 'Content-Range': `bytes */${total}` } });

  const quit = new AbortController();
  let at = from;
  const body = new ReadableStream({
    async pull(out) {
      const n = Math.floor(at / CHUNK), { body } = await chunk(url, n, quit.signal);
      const piece = body.subarray(at - n * CHUNK, Math.min(body.length, to + 1 - n * CHUNK));
      out.enqueue(piece);
      at += piece.length;
      if (at > to) out.close();
    },
    cancel() { quit.abort(); },
  });
  const headers = { 'Content-Type': 'audio/webm', 'Accept-Ranges': 'bytes', 'Content-Length': String(to - from + 1) };
  if (asked) headers['Content-Range'] = `bytes ${from}-${to}/${total}`;
  return new Response(body, { status: asked ? 206 : 200, headers });
}

async function shell(event) {
  const cache = await caches.open(SHELL_CACHE), saved = await cache.match(event.request, { ignoreSearch: true });
  const live = fetch(event.request).then(async r => {
    if (r.ok && r.type === 'basic' && !r.redirected) await cache.put(event.request, r.clone());
    return r;
  });
  if (!saved) return live;
  event.waitUntil(live.catch(() => {}));
  return Promise.race([live.catch(() => saved), new Promise(give => setTimeout(give, PATIENCE, saved))]);
}

async function fixed(request) {
  const cache = await caches.open(FIXED_CACHE), saved = await cache.match(request);
  if (saved) return saved;
  const r = await fetch(request);
  if (r.ok && r.type === 'basic' && !r.redirected) await cache.put(request, r.clone());
  return r;
}

self.addEventListener('fetch', event => {
  const url = new URL(event.request.url);
  if (event.request.method !== 'GET' || url.origin !== location.origin) return;
  if (url.search === '?direct') return;
  if (url.pathname.startsWith('/songs/')) event.respondWith(song(event.request, url.pathname));
  else if (FIXED.test(url.pathname)) event.respondWith(fixed(event.request));
  else if (SHELL.test(url.pathname)) event.respondWith(shell(event));
});
