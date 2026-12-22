import { Horizon, clock, fitTitle } from './horizon.js';
import { SCENE_NAMES, Visualizer } from './viz.js';

const $ = id => document.getElementById(id);
const audio = $('audio'), list = $('list'), find = $('find'), note = $('note'), title = $('title');

const SLOW = 1500, DEAD = 8000, REMEMBER_EVERY = 15000, REST = 3000, GRACE = 400, MEMORY = 'mv-player';
const SEEK_SMALL = 5, SEEK_BIG = 30;  // vim w/b and W/B seek steps, in seconds
const SIGN_IN = `https://auth.${location.hostname.split('.').slice(1).join('.')}/?rd=${encodeURIComponent(location.href)}`;

let songs = [], rows = [], queue = [], place = -1;
let wanted = false, resumeAt = 0, misses = 0, retry = 0, slow = 0, fed = 0;
let drawn = -1;
let repeatMode = 0, cursor = -1;  // repeat 0=off 1=one; cursor = j/k-highlighted list row

// Hovering the map borrows the player: the bar shows the map's clip while the player's own song waits.
// Leaving gives the player back (release), clicking keeps the song in it (keep).
let preview = null, leaving = 0;

const fold = s => s.normalize('NFKD').replace(/[̀-ͯ]/g, '').toLowerCase();
const url = i => `/songs/${songs[i].p}.m4a`;
const shapeUrl = i => `/shapes/${songs[i].p}.json`;
const current = () => queue[place] ?? -1;
const onAir = () => preview ? preview.i : current();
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
  if (trouble && onAir() !== current()) return;
  note.replaceChildren(text);
  note.classList.toggle('is-trouble', trouble);
}

function sayArtist() {
  say(onAir() < 0 ? '' : songs[onAir()].a || 'artist unknown');
}

function showSong() {
  const i = onAir(), s = songs[i];
  title.firstElementChild.textContent = s ? s.t : 'Pick a song';
  title.title = s ? s.t : '';
  document.title = s ? s.t : 'Music';
  $('length').textContent = clock(s ? s.s : 0);
  if (s && 'mediaSession' in navigator) navigator.mediaSession.metadata = new MediaMetadata({ title: s.t, artist: s.a });
  fitTitle(title); sayArtist(); showTime(); showShape(i); paintState();
}

function load(at = 0) {
  const i = current();
  clearTimeout(retry); clearTimeout(slow);
  resumeAt = at;
  audio.src = url(i);
  showSong();
  list.querySelector('[aria-current]')?.removeAttribute('aria-current');
  rows[i].firstChild.setAttribute('aria-current', 'true');
  mark(i);
  layOut();
}

async function showShape(i) {
  if (i === drawn) return;
  drawn = i;
  horizon.setShape(null); visuals.setSong();
  if (i < 0) return;
  try {
    const { shape, beats, force, cuts } = await (await fetch(shapeUrl(i))).json();
    if (drawn !== i) return;
    const unpack = text => Uint8Array.from(atob(text), c => c.charCodeAt(0));
    let sum = 0;
    horizon.setShape(unpack(shape));
    visuals.setSong({ cuts, force: Float32Array.from(unpack(force), f => f / 255), beats: Float32Array.from(new Uint16Array(unpack(beats).buffer), step => (sum += step) / 100) });
  } catch { if (drawn === i) drawn = -1; }
}

function start() {
  wanted = true;
  if (onAir() !== current()) return paintState();
  if (audio.error) load(time());
  visuals.open().catch(() => {});
  audio.play().catch(e => { if (e.name === 'NotAllowedError') { wanted = false; paintState(); } });
  paintState();
}

function pause() {
  wanted = false;
  audio.pause();
  paintState();
}

function playSong(i, ids = shown(), at = 0) {
  if (preview && preview.i !== i) silence();
  document.body.classList.remove('songs'); layOut();
  lineUp(ids.includes(i) ? ids : [i, ...ids], i);
  load(at); start(); remember();
}

function borrow(clip) {
  const i = songs.findIndex(s => s.p === clip.dataset.song);
  clearTimeout(leaving);
  if (i < 0) return;
  if (i === current() && wanted && audio.readyState > 2) { clip.pause(); return release(); }
  preview = { i, clip };
  if (i !== current()) audio.pause();
  showSong();
}

function silence() {
  clearTimeout(leaving);
  const clip = preview?.clip;
  preview = null;
  clip?.pause();
}

function release() {
  if (!preview) return;
  silence(); showSong();
  if (wanted) start();
}

function keep(i) {
  if (i < 0) return;
  if (preview && preview.i !== i) silence();
  if (!preview && i === current() && wanted) { showSong(); return start(); }
  playSong(i, shown(), preview ? time() : songs[i].c);
}

// The bar's controls act on what it shows, so using one on a preview moves that song into the player.
function take(at = time()) {
  const { i } = preview;
  silence();
  playSong(i, shown(), at);
}

function step(by) {
  if (preview) take();
  if (!queue.length) return;
  if (by < 0 && time() > 3) return jump(0);
  place = (place + by + queue.length) % queue.length;
  load(); start(); remember();
}

function toggle() {
  if (preview) take();
  if (wanted) return pause();
  if (current() < 0) {
    const ids = shown();
    if (!ids.length) return;
    return playSong(shuffling() ? ids[Math.floor(Math.random() * ids.length)] : ids[0], ids);
  }
  start();
}

function mark(i) {
  if (cursor >= 0 && rows[cursor]) rows[cursor].firstChild.classList.remove('pick');
  cursor = i;
  if (i >= 0 && rows[i]) rows[i].firstChild.classList.add('pick');
}

function moveCursor(by) {
  if (tab() !== 'player') location.hash = '#player';
  showSongs(true);
  const vis = shown();
  if (!vis.length) return;
  let pos = vis.indexOf(cursor);
  pos = pos < 0 ? (by > 0 ? -1 : 0) : pos;
  const next = vis[Math.max(0, Math.min(vis.length - 1, pos + by))];
  mark(next);
  rows[next].firstChild.scrollIntoView({ block: 'nearest' });
}

function seekBy(delta) {
  jump(Math.max(0, Math.min(length(), time() + delta)));
}

function restart() {
  jump(0);
  if (current() >= 0) start();
}

function toggleRepeat() {
  repeatMode = repeatMode ? 0 : 1;
  $('repeat').setAttribute('aria-pressed', String(repeatMode === 1));
}

function toggleShuffle() {
  $('shuffle').setAttribute('aria-pressed', String(!shuffling()));
  if (current() >= 0) lineUp([...queue].sort((a, b) => a - b), current());
  remember();
}

function paintState() {
  const on = wanted || !!preview;
  document.body.classList.toggle('playing', on);
  $('play').setAttribute('aria-label', on ? 'Pause' : 'Play');
  if ('mediaSession' in navigator) navigator.mediaSession.playbackState = on ? 'playing' : 'paused';
}

const length = () => !preview && Number.isFinite(audio.duration) ? audio.duration : songs[onAir()]?.s || 0;

const time = () => preview ? songs[preview.i].c + preview.clip.currentTime : resumeAt || audio.currentTime || 0;

function showTime() {
  $('at').textContent = clock(time());
  const s = $('seek');
  s.setAttribute('aria-valuemax', Math.round(length())); s.setAttribute('aria-valuenow', Math.round(time())); s.setAttribute('aria-valuetext', clock(time()));
  horizon.draw();
}

function jump(t) {
  if (preview) return take(t);
  if (current() < 0) return;
  if (audio.readyState) audio.currentTime = t; else resumeAt = t;
  showTime();
}

// A browser waits forever on a connection that went quiet without closing. As long as bytes still
// arrive, a slow song is left alone: starting over would throw away what it has.
function starve() {
  clearTimeout(slow);
  fed = Date.now();
  slow = setTimeout(function check() {
    if (!wanted || audio.error || audio.readyState > 2) return;
    say('Waiting for the network', true);
    if (Date.now() - fed > DEAD) return recover();
    slow = setTimeout(check, 1000);
  }, SLOW);
}

async function recover() {
  if (current() < 0) return;
  clearTimeout(retry);
  const at = resumeAt || audio.currentTime || 0;
  let status = 0, type = '';
  try { ({ status, type } = await fetch(url(current()), { method: 'HEAD', cache: 'no-store', redirect: 'manual', signal: AbortSignal.timeout(DEAD) })); } catch {}
  // The login answers with a redirect, which the browser reports as status 0, just like a dead network.
  if (type === 'opaqueredirect' || status === 401 || status === 403) {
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

audio.onloadedmetadata = () => {
  const at = preview && preview.i === current() ? time() : resumeAt;
  if (at) audio.currentTime = at;
  resumeAt = 0;
  showTime();
};
audio.ontimeupdate = showTime;
audio.onprogress = () => { fed = Date.now(); };
// The tabs go quiet only once the song is really heard: until then, and for a visitor who may not
// play whole songs, the map's clip is the only sound there is.
audio.onplaying = () => {
  if (audio.paused) return;
  silence();
  for (const f of document.querySelectorAll('iframe')) f.contentDocument?.querySelectorAll('audio').forEach(a => a.pause());
  visuals.hearSong(); watch(); misses = 0; clearTimeout(slow);
  showSong();
};
audio.onwaiting = starve;
audio.onended = () => {
  if (repeatMode === 1) { load(0); start(); return; }
  if (place < queue.length - 1) step(1);
  else { wanted = false; paintState(); }
};
audio.onerror = recover;
audio.onpause = () => { if (!audio.ended && !audio.error && wanted && !audio.seeking && !preview) { wanted = false; paintState(); } };
setInterval(() => { if (wanted) remember(); }, REMEMBER_EVERY);
addEventListener('pagehide', remember);
addEventListener('online', () => { if (wanted && audio.readyState < 3) recover(); });

$('play').onclick = toggle;
$('prev').onclick = () => step(-1);
$('next').onclick = () => step(1);
$('shuffle').onclick = toggleShuffle;
$('repeat').onclick = toggleRepeat;

if ('mediaSession' in navigator) {
  const on = (what, act) => { try { navigator.mediaSession.setActionHandler(what, act); } catch {} };
  on('play', start); on('pause', () => preview ? toggle() : pause()); on('previoustrack', () => step(-1)); on('nexttrack', () => step(1));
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
  else if (e.key === 'j') moveCursor(1);
  else if (e.key === 'k') moveCursor(-1);
  else if (e.key === 'w') seekBy(SEEK_SMALL);
  else if (e.key === 'W') seekBy(SEEK_BIG);
  else if (e.key === 'b') seekBy(-SEEK_SMALL);
  else if (e.key === 'B') seekBy(-SEEK_BIG);
  else if (e.key === '0') restart();
  else if (e.key === 'r') toggleRepeat();
  else if (e.key === 's') toggleShuffle();
  else if (e.key === '<') step(-1);
  else if (e.key === '>') step(1);
  else if (e.key === 'Enter' && !e.target.matches('button, a') && cursor >= 0) { const vis = shown(); if (vis.includes(cursor)) playSong(cursor, vis); }
});

$('analyses').onload = () => $('analyses').contentDocument?.addEventListener('play', () => { silence(); pause(); showSong(); }, true);

$('map').onload = () => {
  release();
  const page = $('map').contentDocument;
  page?.addEventListener('play', e => borrow(e.target), true);
  page?.addEventListener('timeupdate', () => { if (preview) showTime(); }, true);
  page?.addEventListener('pause', () => {
    clearTimeout(leaving);
    if (preview) leaving = setTimeout(release, GRACE);
  }, true);
  page?.addEventListener('keep', e => keep(songs.findIndex(s => s.p === e.detail)));
};

const narrow = matchMedia('(max-width: 760px)'), tab = () => document.body.dataset.tab;

function layOut() {
  // The one place the body state classes are derived, so they cannot drift.
  document.body.classList.toggle('compact', tab() !== 'player' || (narrow.matches && document.body.classList.contains('songs')));
  // Not onAir(): a bar that came and went with each hover would resize the map under the cursor.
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
  visuals.run(!document.body.classList.contains('compact') && !document.hidden && document.hasFocus());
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
addEventListener('blur', watch);
addEventListener('focus', watch);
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

// Songs were kept on the device until 2026-12-16. Nothing is now, so whatever an older visit left goes,
// and the page starts over without the worker that kept it.
async function forgetKeptSongs() {
  if ('caches' in window) await Promise.all((await caches.keys()).map(k => caches.delete(k)));
  const workers = await navigator.serviceWorker?.getRegistrations() ?? [];
  if (!workers.length) return;
  await Promise.all(workers.map(w => w.unregister()));
  location.reload();
  await new Promise(() => {});
}

async function begin() {
  await forgetKeptSongs().catch(() => {});
  readInk();
  const last = recall();
  if (SCENE_NAMES.includes(last.scene)) { $('scenes').value = last.scene; visuals.choose(last.scene); }
  if (!last.song) document.body.classList.add('songs');
  openTab();
  const r = await fetch('/data/songs.json');
  if (!r.ok) throw new Error(`songs.json answered ${r.status}`);
  songs = (await r.json()).map(s => ({ ...s, find: fold(`${s.a} ${s.t}`) }));
  drawList();
  find.oninput();
  const i = songs.findIndex(s => s.p === last.song);
  $('shuffle').setAttribute('aria-pressed', String(last.shuffle ?? true));
  if (i >= 0) { lineUp(songs.map((_, k) => k), i); load(last.at || 0); }
}

begin().catch(e => { $('count').textContent = 'The songs could not be loaded. Reload to try again.'; console.error(e); });
