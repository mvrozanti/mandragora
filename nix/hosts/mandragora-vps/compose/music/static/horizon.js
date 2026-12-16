const COLS = 320, STRETCH = [25, 151];

export class Horizon {
  constructor(box, peek, { time, length, jump }) {
    this.box = box; this.peek = peek; this.canvas = box.querySelector('canvas'); this.pen = this.canvas.getContext('2d');
    this.time = time; this.length = length; this.jump = jump;
    this.shape = null; this.held = null; this.over = null;
    new ResizeObserver(() => this.draw()).observe(box);
    box.onpointerdown = e => { if (!this.length()) return; box.setPointerCapture(e.pointerId); this.held = this.at(e); this.draw(); this.tell(e); };
    box.onpointermove = e => { this.over = this.at(e); if (this.held != null) this.held = this.over; this.draw(); this.tell(e); };
    box.onpointerup = () => { if (this.held != null) this.jump(this.held * this.length()); this.held = null; this.draw(); if (!matchMedia('(hover: hover)').matches) this.away(); };
    box.onpointercancel = () => { this.held = null; this.away(); };
    box.onpointerleave = () => { if (this.held == null) this.away(); };
    box.onkeydown = e => {
      const by = { ArrowRight: 5, ArrowLeft: -5, PageUp: 30, PageDown: -30 }[e.key];
      if (by) { e.preventDefault(); this.jump(Math.min(Math.max(this.time() + by, 0), this.length())); }
    };
  }

  away() { this.over = null; this.peek.hidden = true; this.draw(); }

  at(e) {
    const r = this.box.getBoundingClientRect();
    return Math.min(Math.max((e.clientX - r.left) / r.width, 0), 1);
  }

  tell(e) {
    const total = this.length();
    this.peek.hidden = !total;
    this.peek.textContent = clock(this.at(e) * total);
    const w = this.box.clientWidth, half = this.peek.offsetWidth / 2;
    this.peek.style.transform = `translateX(${Math.min(Math.max(this.at(e) * w - half, 4), w - half * 2 - 4)}px)`;
  }

  setShape(bytes) { this.shape = bytes; this.draw(); }

  setInk(ink) { this.ink = ink; this.draw(); }

  draw() {
    const { canvas, pen, box, ink } = this, w = box.clientWidth, h = box.clientHeight, dpr = devicePixelRatio || 1;
    if (!w || !h || !ink) return;
    if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) { canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr); }
    pen.setTransform(dpr, 0, 0, dpr, 0, 0);
    pen.clearRect(0, 0, w, h);
    const total = this.length(), now = this.held ?? (total ? this.time() / total : 0), x = now * w, floor = 3, tall = h - 14;
    const height = (c, top) => {
      if (!this.shape) return 0;
      let sum = 0;
      for (let band = 0; band <= top; band++) sum += this.shape[band * COLS + c];
      return Math.min(sum / 255, 1) ** 0.8 * tall;
    };
    const hill = (top, whole) => {
      let px = 0, py = h - floor - height(0, top);
      pen.beginPath(); pen.moveTo(0, py);
      for (let c = 1; c < COLS; c++) {
        const cx = c / (COLS - 1) * w, cy = h - floor - height(c, top);
        pen.quadraticCurveTo(px, py, (px + cx) / 2, (py + cy) / 2);
        px = cx; py = cy;
      }
      pen.lineTo(w, py);
      if (whole) { pen.lineTo(w, h); pen.lineTo(0, h); pen.closePath(); }
    };
    const fill = (top, color, crest, foot) => {
      hill(top, true); pen.globalAlpha = foot; pen.fillStyle = color; pen.fill();
      if (!crest) return;
      hill(top, false); pen.globalAlpha = crest; pen.strokeStyle = color; pen.lineWidth = 1.5; pen.lineJoin = 'round'; pen.stroke();
    };
    pen.save(); pen.beginPath(); pen.rect(x, 0, w - x, h); pen.clip();
    fill(2, ink.text, 0.34, 0.07); fill(0, ink.text, 0, 0.07);
    pen.restore();
    pen.save(); pen.beginPath(); pen.rect(0, 0, x, h); pen.clip();
    fill(2, ink.accent, 1, 0.22); fill(0, ink.accent, 0, 0.34);
    pen.restore(); pen.globalAlpha = 1;
    if (!total) return;
    pen.fillStyle = ink.text;
    pen.fillRect(Math.min(Math.max(x - 1, 0), w - 2), 0, 2, h);
    if (this.over != null && this.held == null) { pen.globalAlpha = 0.5; pen.fillRect(this.over * w, 0, 1, h); pen.globalAlpha = 1; }
  }
}

export const clock = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;

export function fitTitle(box) {
  const span = box.firstElementChild, style = getComputedStyle(box);
  const room = box.clientWidth, wide = Math.min(room, 1180), big = Math.min(Math.max(innerHeight * 0.13, 44), room < 700 ? 76 : 148);
  if (!room || box.closest('.compact')) return;
  const measure = (size, stretch) => { box.style.fontSize = `${size}px`; box.style.fontStretch = `${stretch}%`; return span.getBoundingClientRect().width; };
  span.style.display = 'inline-block';
  let size = big;
  const narrowest = measure(size, STRETCH[0]);
  if (narrowest > wide) size = Math.max(size * wide / narrowest, 26);
  let [lo, hi] = STRETCH;
  if (measure(size, hi) > wide) {
    for (let i = 0; i < 8; i++) { const mid = (lo + hi) / 2; if (measure(size, mid) > wide) hi = mid; else lo = mid; }
    measure(size, lo);
  }
}
