(() => {
  const CHUNK = 256 * 1024, KEEP_SONGS = 250, STALL = 5000, SLOWEST_RETRY = 20000;

  class SignedOut extends Error {}
  class Missing extends Error {}

  const cacheFor = url => `song:${url}`;
  const keyFor = (url, n) => `${url}?chunk=${n}`;

  const nap = ms => new Promise(wake => {
    const done = () => { clearTimeout(timer); self.removeEventListener('online', done); wake(); };
    const timer = setTimeout(done, ms);
    self.addEventListener('online', done);
  });

  function joined(parts, size) {
    const all = new Uint8Array(size);
    let at = 0;
    for (const p of parts) { all.set(p, at); at += p.length; }
    return all;
  }

  async function download(url, n, signal) {
    const start = n * CHUNK, parts = [];
    let got = 0, misses = 0;
    for (;;) {
      signal?.throwIfAborted();
      const quit = new AbortController(), stop = () => quit.abort();
      signal?.addEventListener('abort', stop, { once: true });
      let timer = setTimeout(stop, STALL);
      try {
        // Without the marker sw.js would answer the page's download by waiting for that same download.
        const r = await fetch(`${url}?direct`, {
          headers: { Range: `bytes=${start + got}-${start + CHUNK - 1}` },
          cache: 'no-store', credentials: 'same-origin', redirect: 'manual', signal: quit.signal,
        });
        if (r.type === 'opaqueredirect' || r.status === 401 || r.status === 403) throw new SignedOut(url);
        if (r.status === 404 || r.status === 416) throw new Missing(url);
        if (r.status !== 206) throw new Error(`${url} answered ${r.status}`);
        const total = Number(r.headers.get('content-range').split('/')[1]), reader = r.body.getReader();
        for (;;) {
          const { done, value } = await reader.read();
          if (done) break;
          clearTimeout(timer);
          timer = setTimeout(stop, STALL);
          parts.push(value); got += value.length; misses = 0;
        }
        if (got >= Math.min(CHUNK, total - start)) return { body: joined(parts, got), total };
      } catch (e) {
        if (e instanceof SignedOut || e instanceof Missing) throw e;
        signal?.throwIfAborted();
      } finally {
        clearTimeout(timer);
        signal?.removeEventListener('abort', stop);
      }
      await nap(Math.min(500 * 2 ** misses++, SLOWEST_RETRY) * (0.7 + Math.random() * 0.6));
    }
  }

  async function kept(cache, url, n) {
    const r = await cache.match(keyFor(url, n));
    return r && { response: r, total: Number(r.headers.get('x-total')) };
  }

  const unpack = async hit => ({ body: new Uint8Array(await hit.response.arrayBuffer()), total: hit.total });

  async function chunk(url, n, signal) {
    const cache = await caches.open(cacheFor(url)), hit = await kept(cache, url, n);
    if (hit) return unpack(hit);
    return navigator.locks.request(keyFor(url, n), async () => {
      const raced = await kept(cache, url, n);
      if (raced) return unpack(raced);
      const fresh = await download(url, n, signal);
      const save = () => cache.put(keyFor(url, n), new Response(fresh.body, { headers: { 'x-total': fresh.total } }));
      await save().catch(() => evict(20).then(save)).catch(() => {});
      return fresh;
    });
  }

  async function keepAhead(url, fraction, chunks, signal) {
    const cache = await caches.open(cacheFor(url));
    const total = (await kept(cache, url, 0))?.total ?? (await chunk(url, 0, signal)).total;
    const last = Math.ceil(total / CHUNK) - 1, from = Math.min(Math.floor(fraction * total / CHUNK), last);
    for (let n = from; n <= Math.min(from + chunks, last); n++) {
      signal?.throwIfAborted();
      if (!await kept(cache, url, n)) await chunk(url, n, signal);
    }
    return from + chunks >= last;
  }

  async function evict(extra = 0) {
    const songs = (await caches.keys()).filter(k => k.startsWith('song:'));
    await Promise.all(songs.slice(0, Math.max(songs.length - KEEP_SONGS + extra, 0)).map(k => caches.delete(k)));
  }

  async function forgetAllBut(urls) {
    const wanted = new Set(urls.map(cacheFor));
    await Promise.all((await caches.keys()).filter(k => k.startsWith('song:') && !wanted.has(k)).map(k => caches.delete(k)));
  }

  self.SongStore = { CHUNK, SignedOut, Missing, chunk, keepAhead, evict, forgetAllBut };
})();
