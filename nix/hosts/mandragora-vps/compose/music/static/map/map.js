const $ = id => document.getElementById(id);
const canvas = $('map'), ctx = canvas.getContext('2d');
const find = $('find'), status = $('status'), tip = $('tip'), peek = $('peek');

const LABEL_ZOOM = 3, REGION_ZOOM = 7, HOVER_DELAY = 90, REACH = 14;

let D = null, vec = null, names = [], byArtist = new Map();
let W = 0, H = 0, view = { x: 0, y: 0, z: 1 }, framed = false, queued = false, flight = 0;
let picked = -1, hover = -1, found = null;
let peeking = -1, peekTimer = 0, needsClick = false;
let routeOn = false;
let ink = {}, sans = 'sans-serif';

const title = i => D.songs[i].t;
const artist = i => D.songs[i].a;
const everything = () => D.songs.map((_, i) => i);
const fold = s => s.normalize('NFKD').replace(/[̀-ͯ]/g, '').toLowerCase();
const sameArtist = i => i < 0 ? [] : byArtist.get(D.songs[i].k) || [i];

function readTheme() {
  const css = getComputedStyle(document.documentElement), token = n => css.getPropertyValue(`--mv-${n}`).trim();
  ink = { bg: token('bg'), text: token('text'), dim: token('text-dim'), ghost: token('text-ghost'), accent: token('accent'), near: token('tone-3') };
  sans = token('font-sans') + ', "DejaVu Sans", "Noto Sans", sans-serif';
}

function distance(a, b) {
  let sum = 0;
  for (let k = 0, p = a * D.dims, q = b * D.dims; k < D.dims; k++) { const d = vec[p + k] - vec[q + k]; sum += d * d; }
  return Math.round(Math.sqrt(sum) * D.scale / D.typical * 100);
}

function lerpHex(a, b, t) {
  const pa = a.slice(1).match(/../g).map(x => parseInt(x, 16));
  const pb = b.slice(1).match(/../g).map(x => parseInt(x, 16));
  return '#' + pa.map((v, i) => Math.round(v + (pb[i] - v) * t).toString(16).padStart(2, '0')).join('');
}

// Every dot is coloured by its TRUE distance to the selected song, so what looks
// bright is genuinely close even when the 2D layout has to bend it far away.
let prox = null;
function proxColor(i) {
  const d = prox[i], t = Math.min(Math.max((d - 55) / 55, 0), 1);
  return lerpHex(ink.accent, ink.ghost, t);
}

const unit = () => Math.min(W, H) * 0.47;
const toX = x => W / 2 + (x - view.x) * unit() * view.z;
const toY = y => H / 2 - (y - view.y) * unit() * view.z;
const sx = i => toX(D.x[i]);
const sy = i => toY(D.y[i]);

function draw() {
  if (queued || !D) return;
  queued = true;
  requestAnimationFrame(() => { queued = false; paint(); });
}

function frame(ids, pad, maxZoom) {
  const xs = ids.map(i => D.x[i]), ys = ids.map(i => D.y[i]);
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  const z = Math.min((W - pad * 2) / ((x1 - x0) * unit() || 1e-6), (H - pad * 2) / ((y1 - y0) * unit() || 1e-6), maxZoom);
  return { x: (x0 + x1) / 2, y: (y0 + y1) / 2, z: Math.max(z, 0.3) };
}

function fly(to) {
  const from = { ...view }, t0 = performance.now(), id = ++flight;
  const ms = matchMedia('(prefers-reduced-motion: reduce)').matches ? 1 : 420;
  const step = now => {
    if (id !== flight) return;
    const p = Math.min(Math.max(now - t0, 0) / ms, 1), e = 1 - (1 - p) ** 3;
    view = { x: from.x + (to.x - from.x) * e, y: from.y + (to.y - from.y) * e, z: from.z * (to.z / from.z) ** e };
    draw();
    if (p < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

function dot(i, r, fill) {
  ctx.beginPath(); ctx.arc(sx(i), sy(i), r, 0, 7); ctx.fillStyle = fill; ctx.fill();
}

function ringed(i, r, fill) {
  dot(i, r + 1.5, ink.bg); dot(i, r, fill);
}

let boxes = [];
function label(text, x, y, font, fill, force = false) {
  ctx.font = font;
  const w = ctx.measureText(text).width, box = [x - 3, y - 9, x + w + 3, y + 9];
  if (!force && boxes.some(b => box[0] < b[2] && box[2] > b[0] && box[1] < b[3] && box[3] > b[1])) return false;
  boxes.push(box);
  ctx.textBaseline = 'middle'; ctx.lineJoin = 'round';
  ctx.strokeStyle = ink.bg; ctx.lineWidth = 4; ctx.strokeText(text, x, y);
  ctx.fillStyle = fill; ctx.fillText(text, x, y);
  return true;
}

function beside(text, i, gap, font, fill) {
  const x = sx(i), y = sy(i);
  ctx.font = font;
  const w = ctx.measureText(text).width;
  return label(text, x + gap, y, font, fill) || label(text, x - gap - w, y, font, fill)
    || label(text, x - w / 2, y - gap - 9, font, fill) || label(text, x - w / 2, y + gap + 9, font, fill);
}

function paint() {
  ctx.clearRect(0, 0, W, H);
  if (routeOn && D.tour) {
    ctx.strokeStyle = ink.accent; ctx.lineWidth = 1; ctx.globalAlpha = 0.55;
    ctx.beginPath();
    const t = D.tour;
    ctx.moveTo(sx(t[0]), sy(t[0]));
    for (let k = 1; k < t.length; k++) ctx.lineTo(sx(t[k]), sy(t[k]));
    ctx.stroke();
    ctx.globalAlpha = 1;
  }
  const near = picked >= 0 ? D.nn[picked] : [], artistSongs = sameArtist(hover);
  const quiet = picked >= 0 || found || artistSongs.length > 1;
  const r = Math.max(3.5, Math.min(W * 0.006 + view.z * 0.3, 13));

  ctx.globalAlpha = quiet ? 0.5 : 1;
  if (picked >= 0 && prox) {
    for (let i = 0; i < D.songs.length; i++) if (i !== picked) dot(i, r, proxColor(i));
  } else {
    for (let i = 0; i < D.songs.length; i++) dot(i, r, ink.text);
  }
  ctx.globalAlpha = 1;
  if (found) for (const i of found) dot(i, r + 1.5, ink.accent);

  ctx.strokeStyle = ink.near; ctx.lineWidth = 1; ctx.globalAlpha = 0.65;
  for (const j of near) { ctx.beginPath(); ctx.moveTo(sx(picked), sy(picked)); ctx.lineTo(sx(j), sy(j)); ctx.stroke(); }
  ctx.globalAlpha = 1;
  for (const j of near) ringed(j, r + 2, ink.near);
  for (const i of artistSongs) if (i !== picked) ringed(i, i === hover ? r + 4.5 : r + 2, ink.text);
  if (picked >= 0) ringed(picked, r + 5, ink.accent);

  boxes = near.map(i => [sx(i) - r, sy(i) - r, sx(i) + r, sy(i) + r]);
  for (const e of [find, status, $('scale')]) {
    const b = e.getBoundingClientRect();
    if (b.width && e.textContent + e.placeholder) boxes.push([b.left, b.top, b.right, b.bottom]);
  }
  const song = `13px ${sans}`;
  if (picked >= 0) label(title(picked), sx(picked) + r + 10, sy(picked), `600 14px ${sans}`, ink.text, true);
  for (const j of near) {
    const d = distance(picked, j);
    beside(`${title(j)}  ${d}`, j, r + 6, song, ink.text) || beside(`${d}`, j, r + 5, song, ink.text);
  }
  if (view.z < REGION_ZOOM) {
    ctx.globalAlpha = quiet ? 0.5 : 1;
    const font = `600 15px ${sans}`;
    for (const g of D.regions) {
      ctx.font = font;
      label(g.name, toX(g.x) - ctx.measureText(g.name).width / 2, toY(g.y), font, ink.dim);
    }
    ctx.globalAlpha = 1;
  }
  if (found) for (const i of found.slice(0, 80)) beside(title(i), i, r + 5, song, ink.text);
  if (view.z < LABEL_ZOOM) return;
  ctx.globalAlpha = quiet ? 0.45 : 1;
  for (let i = 0; i < D.songs.length; i++) {
    const x = sx(i), y = sy(i);
    if (x > -100 && x < W && y > 0 && y < H) label(title(i), x + r + 5, y, `12px ${sans}`, ink.dim);
  }
  ctx.globalAlpha = 1;
}

function songAt(x, y) {
  let best = -1, reach = REACH * REACH;
  for (let i = 0; i < D.songs.length; i++) {
    const d = (sx(i) - x) ** 2 + (sy(i) - y) ** 2;
    if (d < reach) { reach = d; best = i; }
  }
  return best;
}

function line(tag, text) {
  const e = document.createElement(tag);
  e.textContent = text;
  return e;
}

function showTip(i, x, y) {
  tip.hidden = i < 0;
  if (i < 0) return;
  tip.replaceChildren(line('b', title(i)), line('span', artist(i)));
  if (picked >= 0 && picked !== i) tip.append(line('div', `${distance(picked, i)} from ${title(picked)}`));
  const w = tip.offsetWidth, h = tip.offsetHeight;
  const left = Math.min(x + 14, W - w - 8), top = y + 18 + h > H ? y - h - 12 : y + 18;
  tip.style.transform = `translate(${left}px, ${top}px)`;
}

function setHover(i) {
  if (i !== hover) { hover = i; draw(); }
}

function play(i) {
  clearTimeout(peekTimer);
  peeking = i;
  if (i < 0) { peek.pause(); return; }
  peek.dataset.song = D.songs[i].p;
  peek.src = `/clips/${D.songs[i].p}.ogg`;
  peek.play().then(() => { needsClick = false; }, e => {
    if (e.name !== 'NotAllowedError' || needsClick) return;
    needsClick = true;
  });
}

function playSoon(i) {
  if (i === peeking) return;
  clearTimeout(peekTimer);
  peeking = i;
  if (i < 0) play(i); else peekTimer = setTimeout(() => play(i), HOVER_DELAY);
}

function leave() {
  playSoon(-1); setHover(-1); tip.hidden = true;
}

function pick(i) {
  picked = i; found = null; hover = -1; find.value = ''; status.textContent = ''; tip.hidden = true;
  $('scale').hidden = i < 0;
  prox = i < 0 ? null : D.songs.map((_, j) => distance(i, j));
  if (i >= 0) fly(frame([i, ...D.nn[i]], Math.min(W, H) * 0.16, 14));
  draw();
}

function search() {
  const words = fold(find.value.trim()).split(/\s+/);
  found = words.join('').length > 1 ? names.flatMap((n, i) => words.every(w => n.includes(w)) ? [i] : []) : null;
  picked = -1; $('scale').hidden = true;
  status.textContent = !found ? '' : found.length ? `${found.length} ${found.length === 1 ? 'song' : 'songs'}` : 'Nothing by that name';
  if (found?.length) fly(frame(found, 80, 6));
  draw();
}

function zoomAt(x, y, factor) {
  const z = Math.min(Math.max(view.z * factor, 0.5), 60), k = unit();
  view.x += (x - W / 2) / k * (1 / view.z - 1 / z);
  view.y -= (y - H / 2) / k * (1 / view.z - 1 / z);
  view.z = z; flight++; draw();
}

function resize() {
  if (!innerWidth) return;
  const ratio = devicePixelRatio || 1;
  W = innerWidth; H = innerHeight;
  canvas.width = W * ratio; canvas.height = H * ratio;
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  if (D && !framed) { framed = true; view = frame(everything(), 40, 4); }
  draw();
}

const touches = new Map();
let moved = 0, pinch = 0;

canvas.onwheel = e => { e.preventDefault(); if (D) zoomAt(e.clientX, e.clientY, Math.exp(-e.deltaY * 0.0016)); };
canvas.onpointerdown = e => {
  canvas.setPointerCapture(e.pointerId);
  touches.set(e.pointerId, [e.clientX, e.clientY]);
  moved = 0; pinch = 0; find.blur();
};
canvas.onpointermove = e => {
  if (!D) return;
  const was = touches.get(e.pointerId);
  if (!was) {
    const i = songAt(e.clientX, e.clientY);
    canvas.classList.toggle('hit', i >= 0);
    playSoon(i); setHover(i); showTip(i, e.clientX, e.clientY);
    return;
  }
  const dx = e.clientX - was[0], dy = e.clientY - was[1];
  touches.set(e.pointerId, [e.clientX, e.clientY]);
  moved += Math.abs(dx) + Math.abs(dy);
  if (touches.size === 2) {
    const [a, b] = [...touches.values()], gap = Math.hypot(a[0] - b[0], a[1] - b[1]);
    if (pinch) zoomAt((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, gap / pinch);
    pinch = gap;
  } else if (moved > 4) {
    if (e.pointerType === 'mouse') leave();
    flight++; canvas.classList.add('drag');
    view.x -= dx / unit() / view.z; view.y += dy / unit() / view.z;
    draw();
  }
};
canvas.onpointerup = canvas.onpointercancel = e => {
  touches.delete(e.pointerId); canvas.classList.remove('drag'); pinch = 0;
  if (!D || e.type !== 'pointerup' || moved > 4) return;
  const i = songAt(e.clientX, e.clientY);
  if (e.pointerType !== 'mouse' || needsClick) play(i);
  pick(i);
  if (i >= 0) document.dispatchEvent(new CustomEvent('keep', { detail: D.songs[i].p }));
};
canvas.onpointerleave = e => { if (D && e.pointerType === 'mouse') leave(); };

find.oninput = () => { if (D) search(); };
find.onkeydown = e => { if (e.key === 'Enter' && found?.length) { pick(found[0]); find.blur(); } };
const route = $('route');
route.onclick = () => { routeOn = !routeOn; route.setAttribute('aria-pressed', String(routeOn)); draw(); };
addEventListener('keydown', e => {
  if (!D) return;
  if (e.key === 'Escape') { find.blur(); pick(-1); fly(frame(everything(), 40, 4)); }
  else if (e.key === '/' && document.activeElement !== find) { e.preventDefault(); find.focus(); }
});
addEventListener('resize', resize);
addEventListener('mv-theme', () => { readTheme(); draw(); });

async function start() {
  readTheme();
  const r = await fetch('/data/map.json');
  if (!r.ok) throw new Error(`map.json answered ${r.status}`);
  const data = await r.json();
  vec = new Int16Array(Uint8Array.from(atob(data.vec), c => c.charCodeAt(0)).buffer);
  names = data.songs.map(s => fold(`${s.a} ${s.t}`));
  data.songs.forEach((s, i) => { if (s.k >= 0) byArtist.set(s.k, [...(byArtist.get(s.k) || []), i]); });
  D = data;
  status.textContent = '';
  resize();
}

start().catch(e => { status.textContent = 'The songs could not be loaded. Reload to try again.'; console.error(e); });
