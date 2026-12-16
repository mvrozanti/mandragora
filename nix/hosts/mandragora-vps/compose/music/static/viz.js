const BANDS = 64, SAMPLES = 512, LOWEST = 32, HIGHEST = 14000;
const TENSION = 2.6, LONGEST_SCENE = 45, MELT = 1.4, SETTLE = 5;

const SCENES = {
  Silk:      { zoom: 0.0042, rot: 0.0006, swirl: 0.0020, flow: 0.0016, rise: 0.0000, decay: 0.955, gain: 0.100, mirror: 0, calm: true },
  Mirror:    { zoom: 0.0120, rot: 0.0040, swirl: 0.0070, flow: 0.0004, rise: 0.0000, decay: 0.958, gain: 0.260, mirror: 1, calm: false },
  Tunnel:    { zoom: 0.0250, rot: 0.0050, swirl: 0.0120, flow: 0.0002, rise: 0.0000, decay: 0.970, gain: 0.300, mirror: 0, calm: false },
  Skyline:   { zoom: 0.0012, rot: 0.0000, swirl: 0.0000, flow: 0.0010, rise: 0.0052, decay: 0.940, gain: 0.520, mirror: 0, calm: false },
  Fireflies: { zoom: 0.0030, rot: 0.0016, swirl: 0.0080, flow: 0.0020, rise: 0.0000, decay: 0.974, gain: 0.700, mirror: 0, calm: true },
  Ink:       { zoom: 0.0012, rot: 0.0000, swirl: 0.0030, flow: 0.0046, rise: 0.0000, decay: 0.982, gain: 0.550, mirror: 0, calm: true },
};
export const SCENE_NAMES = Object.keys(SCENES);
const MOTION = ['zoom', 'rot', 'swirl', 'flow', 'rise', 'decay', 'gain', 'mirror'];

const VERTEX = `#version 300 es
in vec2 at; out vec2 uv;
void main() { uv = at * .5 + .5; gl_Position = vec4(at, 0., 1.); }`;

const WARP = `#version 300 es
precision highp float;
in vec2 uv; out vec4 ink;
uniform sampler2D uPrev, uSound;
uniform vec2 uRes;
uniform float uTime, uStep, uBass, uMid, uHigh, uBeat, uHit, uBurst, uTension, uTurn;
uniform float uZoom, uRot, uSwirl, uFlow, uRise, uDecay, uGain;
uniform vec2 uEye;
uniform float uWeight[6];
uniform vec3 uColor[4];
uniform vec4 uDrop[6];

float spectrum(float x) { return texture(uSound, vec2(clamp(x, 0., 1.), .25)).r; }
float wave(float x) { return texture(uSound, vec2(clamp(x, 0., 1.), .75)).r; }
mat2 spin(float a) { float c = cos(a), s = sin(a); return mat2(c, -s, s, c); }
float hash(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float noise(vec2 p) {
  vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f);
  return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}
float hills(vec2 p) { return noise(p) * .6 + noise(p * 2.1 + 7.) * .3 + noise(p * 4.3 + 3.) * .1; }
vec2 curl(vec2 p) {
  const float e = .04;
  return vec2(hills(p + vec2(0, e)) - hills(p - vec2(0, e)), hills(p - vec2(e, 0)) - hills(p + vec2(e, 0))) / (2. * e);
}
vec3 tint(float k) {
  k = fract(k) * 3.;
  return k < 1. ? mix(uColor[1], uColor[2], k) : k < 2. ? mix(uColor[2], uColor[3], k - 1.) : mix(uColor[3], uColor[1], k - 2.);
}
float glow(float d, float width) { return width * width / (d * d + width * width); }

vec3 silk(vec2 p, float wide) {
  vec3 sum = vec3(0);
  for (int i = 0; i < 6; i++) {
    float k = float(i), x = p.x / wide + .5, phase = uTime * (.22 + k * .03) + k * 1.1;
    float sway = sin(p.x * (1.3 + k * .12) + phase) * (.10 + .02 * k) + cos(p.x * 2.3 - phase * .7) * .05;
    float hush = smoothstep(0., .22, x) * smoothstep(1., .78, x);
    float y = sway + wave(x * .7 + k * .05) * (.10 + .10 * uBass) * hush;
    float y2 = sway + wave((x + .004) * .7 + k * .05) * (.10 + .10 * uBass) * hush;
    float slope = (y2 - y) / (.004 * wide);
    sum += tint(k / 6. + uTime * .015) * glow((p.y - y) / sqrt(1. + slope * slope), .0026 + .0016 * uMid) * (.25 + .75 * hush);
  }
  return sum * (.45 + .6 * uMid + .5 * uBeat);
}
vec3 mirror(vec2 p) {
  float r = length(p), f = abs(fract(atan(p.y, p.x) / 6.28318 * 3. + uTime * .012) * 2. - 1.);
  float outer = .13 + .10 * uBass + wave(f * .5) * .10, inner = .055 + .035 * uMid - wave(.5 + f * .4) * .045;
  float petals = spectrum(f * .85) * smoothstep(.42, .04, r) * glow(sin(f * 44.), .22);
  return tint(f * .5 + uTime * .03) * glow(r - outer, .0040) * (.35 + uBeat * .7)
    + tint(.35 + f * .3 - uTime * .03) * glow(r - inner, .0032) * (.25 + uHit * .8)
    + tint(.6 + f * .4) * petals * .16;
}
vec3 tunnel(vec2 p) {
  float r = length(p), f = abs(fract(atan(p.y, p.x) / 6.28318 * 2.) * 2. - 1.);
  float ring = .07 + .05 * uBass + wave(f * .6) * (.035 + .03 * uMid);
  vec3 c = tint(uTurn * .13 + f * .16) * glow(r - ring, .0050) * (.25 + .9 * uBeat + .3 * uMid);
  return c + uColor[3] * glow(r - ring * 1.5, .0020) * uHit * .5;
}
vec3 skyline(vec2 p, float wide) {
  float n = floor(clamp(wide * 24., 16., 52.)), side = abs(p.x) / (wide * .5) * n, i = floor(side), inside = fract(side) - .5;
  float h = pow(spectrum((i + .5) / n), 1.25) * .44, y = p.y + .16;
  float body = smoothstep(.40, .34, abs(inside)) * smoothstep(0., .006, y) * smoothstep(h + .004, h, y);
  float cap = smoothstep(.40, .34, abs(inside)) * glow(y - h, .0035);
  return tint(i / n * .55 + .02 * uTime) * body * (.04 + .12 * y / max(h, .02)) + mix(uColor[3], vec3(1), .5) * cap * (.12 + h * .5);
}
vec3 fireflies(vec2 p, float wide) {
  vec3 sum = vec3(0);
  for (int i = 0; i < 28; i++) {
    float k = float(i), e = spectrum((k + .5) / 28.), far = .16 + .30 * fract(k * .618);
    vec2 c = vec2(sin(uTime * (.31 + .017 * k) + k * 2.4) * wide * far, cos(uTime * (.37 + .019 * k) + k * 1.7) * far * .95);
    c += vec2(wave(k / 28.), wave(1. - k / 28.)) * .05 * e;
    sum += tint(k / 28. + .01 * uTime) * glow(length(p - c), .0035 + .013 * e) * (.12 + 1.6 * e * e);
  }
  return sum * (.8 + 1.1 * uBeat);
}
vec3 spill(vec2 p) {
  vec3 sum = vec3(0);
  for (int i = 0; i < 6; i++) {
    vec4 d = uDrop[i];
    float edge = hills(p * 7. + d.xy * 9.) * .05;
    sum += tint(float(i) * .29 + uTurn * .07) * smoothstep(d.z + edge, d.z * .35, length(p - d.xy)) * d.w;
  }
  return sum * .26 + tint(uTime * .02) * glow(length(p) - .03 - .05 * uBass, .012) * uMid * .06;
}

void main() {
  float across = uRes.x / uRes.y, unit = min(across * 1.2, 1.), wide = across / unit;
  vec2 box = vec2(wide, 1. / unit);
  float pull = 1. + 1.3 * uBass + 1.8 * uBeat + 5. * uBurst - 2.6 * uTension;
  vec2 p = (uv - uEye) * box, q = p;
  float r = length(q);
  q = spin((uRot * (1. + uMid) + uSwirl * exp(-r * 3.2) * (1. + uBass)) * uStep) * q * (1. - uZoom * pull * uStep);
  q += curl(p * 1.9 + uTime * .05) * uFlow * (.6 + uMid + uBeat) * uStep;
  q.y -= uRise * (1. + uBass) * uStep;
  vec3 c = texture(uPrev, q / box + uEye).rgb * pow(uDecay - .03 * uTension, uStep);
  vec3 add = vec3(0);
  if (uWeight[0] > .001) add += uWeight[0] * silk(p, wide);
  if (uWeight[1] > .001) add += uWeight[1] * mirror(p);
  if (uWeight[2] > .001) add += uWeight[2] * tunnel(p);
  if (uWeight[3] > .001) add += uWeight[3] * skyline(p, wide);
  if (uWeight[4] > .001) add += uWeight[4] * fireflies(p, wide);
  if (uWeight[5] > .001) add += uWeight[5] * spill(p);
  ink = vec4(min(c + add * uGain * uStep, vec3(5.)), 1.);
}`;

const SHOW = `#version 300 es
precision highp float;
in vec2 uv; out vec4 color;
uniform sampler2D uPrev;
uniform vec2 uRes, uEye;
uniform float uTime, uMirror, uBass, uBurst, uShade;
uniform vec3 uColor[4], uGround;

vec3 look(vec2 at) {
  vec3 c = texture(uPrev, at).rgb;
  return c + textureLod(uPrev, at, 2.).rgb * .22 + textureLod(uPrev, at, 4.).rgb * .16 + textureLod(uPrev, at, 6.).rgb * .10;
}
void main() {
  vec3 c = look(uv);
  float across = uRes.x / uRes.y, unit = min(across * 1.2, 1.);
  vec2 box = vec2(across, 1.) / unit, p = (uv - uEye) * box;
  if (uMirror > .001) {
    float slice = 6.28318 / 8., a = atan(p.y, p.x) + uTime * .04;
    a = abs(mod(a, slice) - slice * .5) + .25;
    vec2 folded = vec2(cos(a), sin(a)) * length(p) * .9;
    c = mix(c, look(folded / box + uEye), uMirror);
  }
  float peak = max(c.r, max(c.g, c.b)), shown = 1. - exp(-peak * (1.5 + .5 * uBurst));
  shown = mix(shown, shown * shown * (3. - 2. * shown), .55);
  c *= shown / max(peak, 1e-4);
  c = mix(c, vec3(shown), .42 * smoothstep(.72, 1., shown));
  vec3 ground = uGround + uColor[0] * (.030 + .045 * uBass) * exp(-dot(p, p) * 2.2);
  c = ground + c * (1. - ground);
  c *= 1. - .45 * smoothstep(.3, 1.1, length(p / box) * 1.5);
  c = mix(c, uGround, uShade * (1. - smoothstep(.02, .46, uv.y)) * .86);
  c = pow(max(c, 0.), vec3(1. / 2.2));
  c += (fract(sin(dot(gl_FragCoord.xy + uTime, vec2(12.9898, 78.233))) * 43758.5453) - .5) / 255.;
  color = vec4(c, 1.);
}`;

const cube = v => v * v * v;
function toOklch(hex) {
  const n = parseInt(hex.replace('#', '').slice(0, 6), 16);
  const [r, g, b] = [n >> 16, n >> 8 & 255, n & 255].map(v => { v /= 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; });
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
  const A = 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s, B = 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s;
  return { l: 0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s, c: Math.hypot(A, B), h: Math.atan2(B, A) };
}
function toLinear({ l, c, h }) {
  const a = Math.cos(h) * c, b = Math.sin(h) * c;
  const L = cube(l + 0.3963377774 * a + 0.2158037573 * b), M = cube(l - 0.1055613458 * a - 0.0638541728 * b), S = cube(l - 0.0894841775 * a - 1.291485548 * b);
  return [4.0767416621 * L - 3.3077115913 * M + 0.2309699292 * S, -1.2684380046 * L + 2.6097574011 * M - 0.3413193965 * S, -0.0041960863 * L - 0.7034186147 * M + 1.707614701 * S].map(v => Math.max(v, 0));
}

class Ear {
  constructor(audio) {
    this.audio = audio;
    this.bands = new Float32Array(BANDS); this.row = new Float32Array(SAMPLES * 2);
    this.bass = this.mid = this.high = this.beat = this.hit = 0;
    this.turn = 0; this.peak = { bass: 1e-4, mid: 1e-4, high: 1e-4, wave: 0.05, band: 0.2 };
    this.last = { bass: 0, high: 0 }; this.average = { bass: 0.02, high: 0.02 }; this.quietUntil = { beat: 0, hit: 0 };
    this.held = [];
  }

  async open() {
    const Context = window.AudioContext || window.webkitAudioContext;
    if (!Context) return;
    this.context ??= new Context({ latencyHint: 'playback' });
    if (this.context.state !== 'running') await Promise.race([this.context.resume(), new Promise(r => setTimeout(r, 800))]).catch(() => {});
    if (this.context.state !== 'running') return;
    if (!this.analyser) {
      this.analyser = this.context.createAnalyser();
      this.analyser.fftSize = 2048; this.analyser.smoothingTimeConstant = 0;
      this.db = new Float32Array(this.analyser.frequencyBinCount); this.raw = new Float32Array(2048);
    }
    // A copied stream leaves playback alone. Firefox has no copy, so there the sound itself runs through the
    // context: that is why nothing is connected until the context is running, or the song would go silent.
    if (this.audio.captureStream) this.listen();
    else if (!this.source) {
      this.source = this.context.createMediaElementSource(this.audio);
      this.source.connect(this.analyser); this.analyser.connect(this.context.destination);
    }
  }

  listen() {
    if (!this.analyser || !this.audio.captureStream) return;
    this.stream ??= this.audio.captureStream();
    const track = this.stream.getAudioTracks().at(-1);
    if (!track || track === this.track) return;
    this.source?.disconnect(); this.track = track;
    this.source = this.context.createMediaStreamSource(new MediaStream([track]));
    this.source.connect(this.analyser);
  }

  // The browser's clock already matches what is heard, except where the sound runs through our context.
  get late() {
    return this.audio.captureStream ? 0 : Math.min(Math.max((this.context?.outputLatency || 0) + (this.context?.baseLatency || 0), 0), 0.35);
  }

  level(name, value, dt) {
    this.peak[name] = Math.max(value, this.peak[name] * Math.exp(-dt / 9), name === 'wave' ? 0.02 : 1e-5);
    return value / this.peak[name];
  }

  strike(name, value, dt, now, gap) {
    const key = name === 'beat' ? 'bass' : 'high', rise = Math.max(value - this.last[key], 0);
    this.last[key] = value;
    const hot = rise > this.average[key] * 2.2 + 0.07 && now > this.quietUntil[name];
    this.average[key] += (rise - this.average[key]) * Math.min(dt * 2.5, 1);
    if (hot) this.quietUntil[name] = now + gap;
    return hot;
  }

  hear(now, dt) {
    if (!this.analyser || this.audio.paused) return null;
    const { db, raw } = this, rate = this.context.sampleRate, size = this.analyser.fftSize;
    this.analyser.getFloatFrequencyData(db); this.analyser.getFloatTimeDomainData(raw);
    const power = (lo, hi) => {
      const a = Math.max(Math.floor(lo * size / rate), 1), b = Math.max(Math.ceil(hi * size / rate), a + 1);
      let sum = 0;
      for (let i = a; i < b; i++) sum += 10 ** (db[i] / 10);
      return Math.sqrt(sum / (b - a));
    };
    const bands = new Float32Array(BANDS);
    let loudest = 0;
    for (let i = 0; i < BANDS; i++) {
      const lo = LOWEST * (HIGHEST / LOWEST) ** (i / BANDS), hi = LOWEST * (HIGHEST / LOWEST) ** ((i + 1) / BANDS);
      bands[i] = Math.sqrt(power(lo, hi)) * (0.55 + i / BANDS * 1.7);
      loudest = Math.max(loudest, bands[i]);
    }
    this.level('band', loudest, dt);
    const top = this.peak.band;
    for (let i = 0; i < BANDS; i++) bands[i] = Math.min(bands[i] / top, 1);
    let edge = 0, tall = 0;
    for (let i = 1; i < size - SAMPLES * 2; i++) if (raw[i - 1] < 0 && raw[i] >= 0) { edge = i; break; }
    const wave = new Float32Array(SAMPLES);
    for (let i = 0; i < SAMPLES; i++) { wave[i] = raw[edge + i * 2] || 0; tall = Math.max(tall, Math.abs(wave[i])); }
    this.level('wave', tall, dt);
    for (let i = 0; i < SAMPLES; i++) wave[i] /= this.peak.wave;
    const bass = this.level('bass', power(32, 130), dt), mid = this.level('mid', power(250, 2200), dt), high = this.level('high', power(4500, 13000), dt);
    return { now, bands, wave, bass, mid, high, beat: this.strike('beat', bass, dt, now, 0.28), hit: this.strike('hit', high, dt, now, 0.11) };
  }

  follow(now, dt) {
    const fresh = this.hear(now, dt);
    if (fresh) this.held.push(fresh); else this.held.length = 0;
    let heard = null, beat = false, hit = false;
    while (this.held.length && this.held[0].now <= now - this.late) { heard = this.held.shift(); beat ||= heard.beat; hit ||= heard.hit; }
    const ease = (from, to, up, down) => from + (to - from) * (1 - Math.exp(-dt * (to > from ? up : down)));
    if (heard || !fresh) {
      const zero = !heard;
      this.bass = ease(this.bass, zero ? 0 : heard.bass ** 1.5, 40, 7);
      this.mid = ease(this.mid, zero ? 0 : heard.mid, 22, 6);
      this.high = ease(this.high, zero ? 0 : heard.high, 40, 10);
      for (let i = 0; i < BANDS; i++) this.bands[i] = ease(this.bands[i], zero ? 0 : heard.bands[i], 45, 7);
      for (let i = 0; i < SAMPLES; i++) {
        const x = i / (SAMPLES - 1) * (BANDS - 1), k = Math.floor(x), f = x - k;
        this.row[i] = this.bands[k] * (1 - f) + this.bands[Math.min(k + 1, BANDS - 1)] * f;
        this.row[SAMPLES + i] = zero ? this.row[SAMPLES + i] * Math.exp(-dt * 6) : heard.wave[i];
      }
    }
    this.hit = hit ? 1 : this.hit * Math.exp(-dt * 11);
    this.beat *= Math.exp(-dt * 6.5);
    return beat;
  }
}

export class Visualizer {
  constructor(canvas, audio, onScene) {
    this.canvas = canvas; this.audio = audio; this.onScene = onScene;
    this.ear = new Ear(audio);
    this.scene = 'Silk'; this.auto = true; this.since = 0; this.cuts = []; this.burst = 0; this.direction = 1;
    this.weights = SCENE_NAMES.map(n => +(n === this.scene)); this.motion = { ...SCENES[this.scene] };
    this.drops = Array.from({ length: 6 }, () => [0, 0, 0.01, 0]); this.nextDrop = 0;
    this.gentle = matchMedia('(prefers-reduced-motion: reduce)');
    this.scale = 1; this.slow = 0; this.clock = 0; this.on = false; this.ready = this.build();
    canvas.addEventListener('webglcontextlost', e => { e.preventDefault(); this.ready = false; });
    canvas.addEventListener('webglcontextrestored', () => { this.ready = this.build(); this.resize(); });
    new ResizeObserver(() => this.resize()).observe(canvas);
  }

  build() {
    const gl = this.gl = this.canvas.getContext('webgl2', { alpha: false, antialias: false, powerPreference: 'high-performance' });
    if (!gl) return false;
    this.deep = !!gl.getExtension('EXT_color_buffer_float') || !!gl.getExtension('EXT_color_buffer_half_float');
    const program = source => {
      const p = gl.createProgram();
      for (const [kind, text] of [[gl.VERTEX_SHADER, VERTEX], [gl.FRAGMENT_SHADER, source]]) {
        const s = gl.createShader(kind);
        gl.shaderSource(s, text); gl.compileShader(s);
        if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
        gl.attachShader(p, s);
      }
      gl.bindAttribLocation(p, 0, 'at'); gl.linkProgram(p);
      const at = {};
      for (let i = 0; i < gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i++) {
        const name = gl.getActiveUniform(p, i).name;
        at[name.replace('[0]', '')] = gl.getUniformLocation(p, name);
      }
      return { p, at };
    };
    try { this.warp = program(WARP); this.show = program(SHOW); } catch (e) { console.error(e); return false; }
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    this.sound = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, this.sound);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.R16F, SAMPLES, 2, 0, gl.RED, gl.FLOAT, null);
    for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
    this.pages = null;
    return true;
  }

  resize() {
    if (!this.ready || !this.canvas.clientWidth) return;
    const gl = this.gl, touch = matchMedia('(pointer: coarse)').matches, budget = (touch ? 0.55e6 : 1.5e6) * this.scale;
    const full = this.canvas.clientWidth * this.canvas.clientHeight * Math.min(devicePixelRatio || 1, 2) ** 2, k = Math.min(Math.sqrt(budget / full), 1) * Math.min(devicePixelRatio || 1, 2);
    const w = Math.max(Math.round(this.canvas.clientWidth * k), 2), h = Math.max(Math.round(this.canvas.clientHeight * k), 2);
    if (this.pages && this.canvas.width === w && this.canvas.height === h) return;
    this.canvas.width = w; this.canvas.height = h;
    this.pages?.forEach(p => { gl.deleteTexture(p.texture); gl.deleteFramebuffer(p.frame); });
    this.levels = Math.floor(Math.log2(Math.max(w, h))) + 1;
    this.pages = [0, 1].map(() => {
      const texture = gl.createTexture(), frame = gl.createFramebuffer();
      gl.bindTexture(gl.TEXTURE_2D, texture);
      gl.texStorage2D(gl.TEXTURE_2D, this.levels, this.deep ? gl.RGBA16F : gl.RGBA8, w, h);
      for (const [k2, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.MIRRORED_REPEAT], [gl.TEXTURE_WRAP_T, gl.MIRRORED_REPEAT]]) gl.texParameteri(gl.TEXTURE_2D, k2, v);
      gl.bindFramebuffer(gl.FRAMEBUFFER, frame);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, texture, 0);
      gl.clearColor(0, 0, 0, 1); gl.clear(gl.COLOR_BUFFER_BIT);
      return { texture, frame };
    });
    if (!this.on) this.once();
  }

  setPalette(ground, accent, second) {
    const a = toOklch(accent), b = toOklch(second), g = toOklch(ground);
    let apart = ((b.h - a.h + 3 * Math.PI) % (2 * Math.PI)) - Math.PI;
    if (Math.abs(apart) < 1.1) apart = (Math.sign(apart) || 1) * 1.1;
    this.hues = { a: a.h, b: a.h + apart }; this.ground = toLinear({ ...g, l: Math.min(g.l, 0.2) });
  }

  colors() {
    const drift = Math.sin(this.clock * 0.021) * 0.45, { a, b } = this.hues ?? { a: 1, b: 3 };
    return [{ l: 0.5, c: 0.16, h: a + Math.PI + drift }, { l: 0.68, c: 0.2, h: a + drift }, { l: 0.66, c: 0.19, h: b + drift }, { l: 0.58, c: 0.21, h: a + Math.PI + drift }].flatMap(toLinear);
  }

  frame(eye, shade) { this.eye = eye; this.shade = shade; this.once(); }

  setSong({ cuts = [], beats = [], force = [] } = {}) {
    this.cuts = cuts; this.beats = beats; this.force = force; this.at = null;
  }

  // Beats were found in advance with the whole song in view; listening live is only the fallback.
  pulse(past, at, heard) {
    if (!this.beats?.length) return heard ? 1 : 0;
    let lo = 0, hi = this.beats.length;
    while (lo < hi) { const mid = (lo + hi) >> 1; if (this.beats[mid] <= at) lo = mid + 1; else hi = mid; }
    const last = lo - 1;
    return last >= 0 && this.beats[last] > past ? this.force[last] : 0;
  }

  choose(name) {
    this.auto = !SCENES[name];
    if (!this.auto) this.go(name);
  }

  go(name) {
    if (name === this.scene) return;
    this.scene = name; this.since = 0;
    this.onScene?.(name);
  }

  another(calm) {
    const fits = SCENE_NAMES.filter(n => n !== this.scene && (calm == null || SCENES[n].calm === calm));
    this.go(fits[Math.floor(Math.random() * fits.length)]);
  }

  hearSong() { this.ear.listen(); }
  open() { return this.ear.open(); }

  run(on) {
    this.on = on;
    if (on && !this.ticking && this.ready) { this.ticking = true; this.before = performance.now(); requestAnimationFrame(t => this.tick(t)); }
  }

  once() { if (!this.ticking && this.ready && this.pages) { this.before = performance.now() - 16; this.paint(1 / 60); } }

  tick(t) {
    const dt = Math.min(Math.max((t - this.before) / 1000, 0.001), 0.1);
    this.before = t;
    if (this.audio.paused) this.idle = (this.idle ?? 0) + dt; else this.idle = 0;
    if (!this.on || !this.ready || this.idle > SETTLE) { this.ticking = false; return; }
    this.slow = this.slow * 0.97 + dt * 0.03;
    if (this.slow > 0.024 && this.scale > 0.35) { this.scale *= 0.8; this.slow = 0.016; this.resize(); }
    this.paint(dt);
    requestAnimationFrame(n => this.tick(n));
  }

  conduct(dt, heard) {
    const at = this.audio.currentTime - this.ear.late, past = this.at != null && Math.abs(at - this.at) < 0.5 ? this.at : at;
    const force = this.pulse(past, at, heard), beat = force > 0.12;
    if (beat) { this.ear.beat = Math.max(this.ear.beat, force); this.ear.turn++; }
    this.at = at; this.since += dt;
    let tension = 0;
    for (const [when, way] of this.cuts) {
      if (way > 0 && at < when && when - at < TENSION) tension = (1 - (when - at) / TENSION) ** 2;
      if (past < when && at >= when && at - past < 0.5) {
        if (way > 0) this.burst = 1;
        if (this.auto && this.since > 6) this.another(way < 0);
      }
    }
    if (this.auto && beat && this.since > LONGEST_SCENE) this.another(null);
    if (beat && this.ear.turn % 8 === 0) this.direction *= -1;
    if (beat || this.ear.hit > 0.99) {
      const wide = this.canvas.width / this.canvas.height;
      this.drops[this.nextDrop] = [(Math.random() - 0.5) * wide * 0.8, (Math.random() - 0.5) * 0.75, beat ? 0.05 + 0.13 * force : 0.025, 1];
      this.nextDrop = (this.nextDrop + 1) % this.drops.length;
    }
    for (const d of this.drops) d[3] *= Math.exp(-dt * 9);
    this.burst *= Math.exp(-dt * 2.6);
    return tension;
  }

  paint(dt) {
    if (!this.pages) { this.resize(); if (!this.pages) return; }
    const gl = this.gl, ear = this.ear, calm = this.gentle.matches ? 0.35 : 1;
    this.clock += dt * calm;
    const beat = ear.follow(performance.now() / 1000, dt), tension = this.conduct(dt, beat) * calm;
    const melt = 1 - Math.exp(-dt * 3 / MELT);
    SCENE_NAMES.forEach((n, i) => { this.weights[i] += ((n === this.scene) - this.weights[i]) * melt; });
    for (const k of MOTION) this.motion[k] += (SCENES[this.scene][k] - this.motion[k]) * melt;

    const [from, to] = this.pages, colors = this.colors(), w = this.canvas.width, h = this.canvas.height;
    gl.viewport(0, 0, w, h);
    gl.useProgram(this.warp.p); gl.bindFramebuffer(gl.FRAMEBUFFER, to.frame);
    gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, this.sound);
    gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, SAMPLES, 2, gl.RED, gl.FLOAT, ear.row);
    gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, from.texture);
    const u = this.warp.at, set = (name, v) => gl.uniform1f(u[name], v);
    gl.uniform1i(u.uPrev, 0); gl.uniform1i(u.uSound, 1); gl.uniform2f(u.uRes, w, h);
    set('uTime', this.clock); set('uStep', dt * 60 * calm); set('uBass', ear.bass); set('uMid', ear.mid); set('uHigh', ear.high);
    set('uBeat', ear.beat * calm); set('uHit', ear.hit * calm); set('uBurst', this.burst * calm); set('uTension', tension); set('uTurn', ear.turn);
    set('uZoom', this.motion.zoom); set('uRot', this.motion.rot * this.direction); set('uSwirl', this.motion.swirl * this.direction);
    set('uFlow', this.motion.flow); set('uRise', this.motion.rise); set('uDecay', this.motion.decay); set('uGain', this.motion.gain); gl.uniform2fv(u.uEye, this.eye ?? [0.5, 0.5]);
    gl.uniform1fv(u.uWeight, this.weights); gl.uniform3fv(u.uColor, colors); gl.uniform4fv(u.uDrop, this.drops.flat());
    gl.drawArrays(gl.TRIANGLES, 0, 3);

    gl.bindTexture(gl.TEXTURE_2D, to.texture); gl.generateMipmap(gl.TEXTURE_2D);
    gl.useProgram(this.show.p); gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    const s = this.show.at;
    gl.uniform1i(s.uPrev, 0); gl.uniform2f(s.uRes, w, h); gl.uniform1f(s.uTime, this.clock); gl.uniform1f(s.uMirror, this.motion.mirror);
    gl.uniform1f(s.uBass, ear.bass); gl.uniform2fv(s.uEye, this.eye ?? [0.5, 0.5]); gl.uniform1f(s.uShade, this.shade ?? 0); gl.uniform1f(s.uBurst, this.burst * calm); gl.uniform3fv(s.uColor, colors); gl.uniform3fv(s.uGround, this.ground ?? [0.01, 0.01, 0.01]);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    this.pages.reverse();
  }
}
