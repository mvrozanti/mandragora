import { Horizon, clock, fitTitle } from './horizon.js';
import { SCENE_NAMES, Visualizer } from './viz.js';

const $ = id => document.getElementById(id);
const audio = $('audio'), list = $('list'), find = $('find'), note = $('note'), title = $('title');
const store = window.SongStore;

const LISTENED = 8, AHEAD_CHUNKS = 40, REFILL_EVERY = 15000, REST = 3000, MEMORY = 'mv-player';
const SIGN_IN = `https://auth.${location.hostname.split('.').slice(1).join('.')}/?rd=${encodeURIComponent(location.href)}`;

let songs = [], rows = [], queue = [], place = -1;
let wanted = false, resumeAt = 0, misses = 0, retry = 0, slow = 0, fillTimer = 0;
let filling = null;

const fold = s => s.normalize('NFKD').replace(/[̀-ͯ]/g, '').toLowerCase();
const url = i => `/songs/${songs[i].p}.webm`;
const shapeUrl = i => `/shapes/${songs[i].p}.json`;
const current = () => queue[place] ?? -1;
const upNext = () => queue[(place + 1) % queue.length];
const shuffling = () => $('shuffle').getAttribute('aria-pressed') === 'true';

function remember() {
  if (current() < 0) return;
  try { localStorage.setItem(MEMORY, JSON.stringify({ song: songs[current()].p, at: audio.currentTime || resumeAt, shuffle: shuffling(), scene: $('scenes').value })); } catch {}
}

function recall() {
  try { return JSON.parse(localStorage.getItem(MEMORY)) || {}; } catch { return {}; }
}

function shuffled(ids) {
  const a = [...ids];
  for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; }
  return a;
}

function lineUp(ids, first) {
  queue = shuffling() ? [first, ...shuffled(ids.filter(i => i !== first))] : [...ids];
  place = queue.indexOf(first);
}

const shown = () => songs.map((_, i) => i).filter(i => !rows[i].hidden);

function say(text = '', trouble = false) {
  note.replaceChildren(text);
  note.classList.toggle('is-trouble', trouble);
}

function sayArtist() {
  say(current() < 0 ? '' : songs[current()].a || 'artist unknown');
}

function load(at = 0) {
  const i = current(), s = songs[i];
  clearTimeout(retry); filling?.abort(); filling = null;
  resumeAt = at;
  audio.src = url(i);
  title.firstElementChild.textContent = document.title = s.t;
  title.title = s.t;
  $('length').textContent = clock(s.s);
  fitTitle(title); sayArtist(); showTime(); showShape(i);
  list.querySelector('[aria-current]')?.removeAttribute('aria-current');
  rows[i].firstChild.setAttribute('aria-current', 'true');
  layOut();
  if ('mediaSession' in navigator) navigator.mediaSession.metadata = new MediaMetadata({ title: s.t, artist: s.a });
}

async function showShape(i) {
  horizon.setShape(null); visuals.setSong();
  try {
    const { shape, beats, force, cuts } = await (await fetch(shapeUrl(i))).json();
    if (current() !== i) return;
    const unpack = text => Uint8Array.from(atob(text), c => c.charCodeAt(0));
    let sum = 0;
    horizon.setShape(unpack(shape));
    visuals.setSong({ cuts, force: Float32Array.from(unpack(force), f => f / 255), beats: Float32Array.from(new Uint16Array(unpack(beats).buffer), step => (sum += step) / 100) });
  } catch {}
}

function start() {
  wanted = true;
  visuals.open().catch(() => {});
  for (const f of document.querySelectorAll('iframe')) f.contentDocument?.querySelectorAll('audio').forEach(a => a.pause());
  audio.play().catch(e => { if (e.name === 'NotAllowedError') { wanted = false; paintState(); } });
  paintState();
}

function pause() {
  wanted = false;
  audio.pause();
  paintState();
}

function playSong(i, ids = shown()) {
  document.body.classList.remove('songs'); layOut();
  lineUp(ids.includes(i) ? ids : [i, ...ids], i);
  load(); start(); remember();
}

function step(by) {
  if (!queue.length) return;
  if (by < 0 && audio.currentTime > 3) { audio.currentTime = 0; return; }
  place = (place + by + queue.length) % queue.length;
  load(); start(); remember();
}

function toggle() {
  if (wanted) return pause();
  if (current() < 0) {
    const ids = shown();
    if (!ids.length) return;
    return playSong(shuffling() ? ids[Math.floor(Math.random() * ids.length)] : ids[0], ids);
  }
  start();
}

function paintState() {
  document.body.classList.toggle('playing', wanted);
  $('play').setAttribute('aria-label', wanted ? 'Pause' : 'Play');
  if ('mediaSession' in navigator) navigator.mediaSession.playbackState = wanted ? 'playing' : 'paused';
}

const length = () => Number.isFinite(audio.duration) ? audio.duration : songs[current()]?.s || 0;

const time = () => resumeAt || audio.currentTime || 0;

function showTime() {
  $('at').textContent = clock(time());
  const s = $('seek');
  s.setAttribute('aria-valuemax', Math.round(length())); s.setAttribute('aria-valuenow', Math.round(time())); s.setAttribute('aria-valuetext', clock(time()));
  horizon.draw();
}

function jump(t) {
  if (current() < 0) return;
  if (audio.readyState) audio.currentTime = t; else resumeAt = t;
  filling?.abort(); filling = null;
  showTime();
}

async function fill() {
  if (filling || !wanted || audio.currentTime < LISTENED || !navigator.serviceWorker?.controller) return;
  const mine = filling = new AbortController(), next = upNext(), fraction = audio.currentTime / length();
  try {
    const whole = await store.keepAhead(url(current()), fraction, AHEAD_CHUNKS, mine.signal);
    if (whole && !navigator.connection?.saveData) await Promise.all([fetch(shapeUrl(next)), store.keepAhead(url(next), 0, AHEAD_CHUNKS, mine.signal)]);
    await store.evict();
  } catch {} finally {
    if (filling === mine) filling = null;
  }
}

async function recover() {
  if (current() < 0 || !audio.error) return;
  const at = audio.currentTime || resumeAt;
  let status = 0;
  try { status = (await fetch(url(current()), { method: 'HEAD', cache: 'no-store', redirect: 'manual' })).status; } catch {}
  if (status === 401 || status === 403) {
    say('Signed out. ', true);
    const a = document.createElement('a');
    a.href = SIGN_IN; a.textContent = 'Sign in';
    note.append(a);
    return pause();
  }
  if (status === 404) { say('This song is gone from the server', true); retry = setTimeout(() => { if (wanted) step(1); }, 2500); return; }
  say('Waiting for the network', true);
  retry = setTimeout(() => { load(at); if (wanted) start(); }, Math.min(1000 * 2 ** misses++, 20000));
}

audio.onloadedmetadata = () => { if (resumeAt) { audio.currentTime = resumeAt; resumeAt = 0; } showTime(); };
audio.ontimeupdate = () => { showTime(); if (!filling && audio.currentTime > LISTENED && !fillTimer) fillTimer = setTimeout(() => { fillTimer = 0; fill(); }, 500); };
audio.onplaying = () => { visuals.hearSong(); watch(); misses = 0; clearTimeout(slow); sayArtist(); };
audio.onwaiting = () => { clearTimeout(slow); slow = setTimeout(() => { if (wanted && audio.readyState < 3) say('Waiting for the network', true); }, 1500); };
audio.onended = () => step(1);
audio.onerror = recover;
audio.onpause = () => { if (!audio.ended && !audio.error && wanted && !audio.seeking && !yielded) { wanted = false; paintState(); } };
setInterval(() => { if (wanted) { remember(); fill(); } }, REFILL_EVERY);
addEventListener('pagehide', remember);
addEventListener('online', () => { if (audio.error) recover(); });

$('play').onclick = toggle;
$('prev').onclick = () => step(-1);
$('next').onclick = () => step(1);
$('shuffle').onclick = () => {
  $('shuffle').setAttribute('aria-pressed', String(!shuffling()));
  if (current() >= 0) lineUp([...queue].sort((a, b) => a - b), current());
  filling?.abort(); filling = null;
  remember();
};

if ('mediaSession' in navigator) {
  const on = (what, act) => { try { navigator.mediaSession.setActionHandler(what, act); } catch {} };
  on('play', start); on('pause', pause); on('previoustrack', () => step(-1)); on('nexttrack', () => step(1));
  on('seekto', d => jump(d.seekTime));
}

list.onclick = e => { const b = e.target.closest('button'); if (b) playSong(Number(b.dataset.i)); };

find.oninput = () => {
  const words = fold(find.value.trim()).split(/\s+/);
  let n = 0;
  rows.forEach((r, i) => { r.hidden = !words.every(w => songs[i].find.includes(w)); n += !r.hidden; });
  $('count').textContent = n ? `${n.toLocaleString('en')} ${n === 1 ? 'song' : 'songs'}` : 'Nothing by that name';
  list.scrollTop = 0;
};
find.onkeydown = e => { if (e.key === 'Enter') { const ids = shown(); if (ids.length) { playSong(ids[0], ids); find.blur(); } } };

addEventListener('keydown', e => {
  if (e.target.matches('input[type="search"]')) { if (e.key === 'Escape') { find.value = ''; find.oninput(); find.blur(); } return; }
  if (e.target.matches('select') || e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.key === ' ' && !e.target.matches('button, a')) { e.preventDefault(); toggle(); }
  else if (e.key === '/') { e.preventDefault(); location.hash = '#player'; showSongs(true); find.focus(); }
  else if (e.key === 'f') fullScreen();
  else if (e.key === 'v') nextScene();
});

let yielded = false, back = 0;
for (const frame of document.querySelectorAll('iframe')) frame.onload = () => {
  const page = frame.contentDocument;
  page?.addEventListener('play', () => {
    clearTimeout(back);
    if (!wanted) return;
    yielded = frame.id === 'map';
    if (yielded) audio.pause(); else pause();
  }, true);
  page?.addEventListener('pause', () => {
    if (!yielded) return;
    clearTimeout(back);
    back = setTimeout(() => { yielded = false; if (wanted) start(); }, 400);
  }, true);
};

const narrow = matchMedia('(max-width: 760px)'), tab = () => document.body.dataset.tab;

function layOut() {
  // The one place the body state classes are derived, so they cannot drift.
  document.body.classList.toggle('compact', tab() !== 'player' || (narrow.matches && document.body.classList.contains('songs')));
  document.body.classList.toggle('idle', current() < 0);
  $('songs').setAttribute('aria-expanded', String(document.body.classList.contains('songs')));
  title.removeAttribute('style'); fitTitle(title);
  const wide = $('viz').clientWidth, hidden = narrow.matches || document.body.classList.contains('immersive') ? 0 : 96;
  if (wide) visuals.frame([0.5 + hidden / 2 / wide, narrow.matches ? 0.64 : 0.6], 1);
  watch();
}

function showSongs(on = !document.body.classList.contains('songs')) {
  document.body.classList.toggle('songs', on);
  layOut();
}

function watch() {
  visuals.run(!document.body.classList.contains('compact') && !document.hidden);
}

function openTab() {
  const name = ['map', 'analyses'].includes(location.hash.slice(1)) ? location.hash.slice(1) : 'player';
  document.body.dataset.tab = name;
  for (const view of document.querySelectorAll('iframe')) {
    view.hidden = view.id !== name;
    if (!view.hidden && !view.src) view.src = view.dataset.src;
  }
  for (const a of document.querySelectorAll('#tabs a')) {
    if (a.hash === `#${name}`) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
  }
  layOut();
}

const horizon = new Horizon($('seek'), $('peek'), { time, length, jump });
const visuals = new Visualizer($('viz'), audio);

function readInk() {
  const css = getComputedStyle(document.documentElement), token = n => css.getPropertyValue(`--mv-${n}`).trim();
  horizon.setInk({ text: token('text'), accent: token('accent'), second: token('tone-2'), third: token('tone-3') });
  visuals.setPalette(token('bg'), token('accent'), token('tone-3'));
  visuals.once();
}

function nextScene() {
  const pick = $('scenes'), i = SCENE_NAMES.indexOf(visuals.scene);
  pick.value = SCENE_NAMES[(i + 1) % SCENE_NAMES.length];
  pick.onchange();
}

function fullScreen() {
  if (document.fullscreenElement) document.exitFullscreen();
  else document.documentElement.requestFullscreen?.().catch(() => {});
}

let restTimer = 0;
function stir() {
  document.body.classList.remove('resting');
  clearTimeout(restTimer);
  if (document.body.classList.contains('immersive')) restTimer = setTimeout(() => document.body.classList.add('resting'), REST);
}

for (const n of SCENE_NAMES) $('scenes').add(new Option(n, n));
$('scenes').onchange = () => { visuals.choose($('scenes').value); remember(); };
$('songs').onclick = () => showSongs();
$('full').onclick = fullScreen;
$('viz').onclick = () => { if (narrow.matches) nextScene(); else toggle(); };
$('viz').ondblclick = fullScreen;
document.addEventListener('fullscreenchange', () => { document.body.classList.toggle('immersive', !!document.fullscreenElement); stir(); layOut(); });
for (const what of ['pointermove', 'pointerdown', 'keydown']) addEventListener(what, stir, { passive: true });
addEventListener('mv-theme', readInk);
addEventListener('resize', layOut);
document.addEventListener('visibilitychange', watch);
document.fonts?.ready.then(layOut);
addEventListener('hashchange', openTab);

function drawList() {
  rows = songs.map((s, i) => {
    const li = document.createElement('li'), b = document.createElement('button');
    b.type = 'button'; b.dataset.i = i;
    for (const [tag, text] of [['b', s.t], ['small', s.a || 'artist unknown'], ['time', clock(s.s)]]) {
      const e = document.createElement(tag);
      e.textContent = text;
      b.append(e);
    }
    li.append(b);
    return li;
  });
  list.replaceChildren(...rows);
}

async function begin() {
  readInk();
  const last = recall();
  if (SCENE_NAMES.includes(last.scene)) { $('scenes').value = last.scene; visuals.choose(last.scene); }
  if (!last.song) document.body.classList.add('songs');
  openTab();
  if ('serviceWorker' in navigator) {
    await navigator.serviceWorker.register('/sw.js').catch(() => {});
    await Promise.race([
      navigator.serviceWorker.controller || new Promise(ok => navigator.serviceWorker.addEventListener('controllerchange', ok, { once: true })),
      new Promise(ok => setTimeout(ok, 2500)),
    ]);
  }
  const r = await fetch('/data/songs.json');
  if (!r.ok) throw new Error(`songs.json answered ${r.status}`);
  songs = (await r.json()).map(s => ({ ...s, find: fold(`${s.a} ${s.t}`) }));
  drawList();
  find.oninput();
  const i = songs.findIndex(s => s.p === last.song);
  $('shuffle').setAttribute('aria-pressed', String(last.shuffle ?? true));
  if (i >= 0) { lineUp(songs.map((_, k) => k), i); load(last.at || 0); }
  store.forgetAllBut(songs.map((_, k) => url(k))).catch(() => {});
}

begin().catch(e => { $('count').textContent = 'The songs could not be loaded. Reload to try again.'; console.error(e); });
