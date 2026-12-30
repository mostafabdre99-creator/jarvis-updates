// الحبّاية: تنزل من حافة الشاشة عند النداء، وتتمدد مع الكلام، وتعود إلى الحافة بعده. الحركة كلها بنوابض، فتبقى متصلة لو تغيّر الهدف في منتصفها.
const $ = (id) => document.getElementById(id);
const pill = $('pill'), words = $('words'), system = matchMedia('(prefers-reduced-motion: reduce)').matches;
let calm = system;
const TOP = 14, SEED = { w: 96, h: 10, y: -14 };

class Spring {
  constructor(v, k = 230, c = 21) { this.v = this.to = v; this.s = 0; this.k = k; this.c = c; }
  step(dt) {
    if (calm) { this.v = this.to; this.s = 0; return; }
    for (let n = Math.ceil(dt / 0.008), h = dt / n, i = 0; i < n; i++) { this.s += ((this.to - this.v) * this.k - this.s * this.c) * h; this.v += this.s * h; }
  }
  get still() { return Math.abs(this.to - this.v) < 0.15 && Math.abs(this.s) < 1; }
}
// العرض يسبق الارتفاع قليلًا، وهذا ما يعطي إحساس المطاط
const w = new Spring(SEED.w, 260, 22), h = new Spring(SEED.h, 210, 20), y = new Spring(SEED.y, 240, 23), seen = new Spring(0, 320, 34), lit = new Spring(0, 90, 17), shake = new Spring(0, 900, 14);

let state = 'idle', open = false, level = 0, target = 0, asking = false, spoken = '', shownText = null, t = 0, turn = 0, spin = [0, 0], last = 0, raf = 0, closing = 0;

// ---------- الكرة: طبقتان من صورة الواجهة نفسها تدوران عكس بعضهما ----------
const layout = await (await fetch('layout.json')).json(), img = new Image();
img.src = layout.image; await img.decode();
function ring(r0, r1) {
  const o = layout.orb, W = img.naturalWidth, cx = o.cx * W, cy = o.cy * img.naturalHeight, R = r1 * W, c = Object.assign(document.createElement('canvas'), { width: 300, height: 300 }), x = c.getContext('2d');
  x.drawImage(img, cx - R, cy - R, 2 * R, 2 * R, 0, 0, 300, 300);
  x.globalCompositeOperation = 'destination-in';
  const g = x.createRadialGradient(150, 150, 0, 150, 150, 150), a = r0 / r1;
  if (a) { g.addColorStop(Math.max(0, a - .05), 'transparent'); g.addColorStop(a + .05, '#000'); } else g.addColorStop(0, '#000');
  g.addColorStop(.93, '#000'); g.addColorStop(1, 'transparent');
  x.fillStyle = g; x.fillRect(0, 0, 300, 300);
  return c;
}
const disc = ring(layout.orb.core, layout.orb.disc), core = ring(0, layout.orb.core);
const oc = $('orb').getContext('2d'), wc = $('wave').getContext('2d');

function drawOrb() {
  oc.clearRect(0, 0, 150, 150);
  oc.save(); oc.translate(75, 75);
  const breathe = 1 + .02 * Math.sin(t * 2.2) + level * .16;
  const layer = (im, size, a, light) => {
    oc.save(); oc.rotate(a); oc.scale(breathe, breathe); oc.globalAlpha = 1; oc.drawImage(im, -size, -size, size * 2, size * 2);
    oc.globalCompositeOperation = 'lighter'; oc.globalAlpha = light; oc.drawImage(im, -size, -size, size * 2, size * 2); oc.restore();
  };
  layer(disc, 62, spin[0], .25 + lit.v * .5 + level * .6);
  layer(core, 33 * (1 + level * .22), spin[1], .35 + lit.v * .6 + level * .8);
  oc.restore();
}

// ---------- الموجة: تتبع الصوت الحقيقي، وأثناء التفكير نقاط تمر كنبضة ----------
const BARS = 9, bar = Array.from({ length: BARS }, () => new Spring(.08, 420, 26)), mix = new Spring(0, 160, 22);
function drawWave(dt) {
  mix.to = state === 'thinking' ? 1 : 0; mix.step(dt);
  wc.clearRect(0, 0, 174, 102);
  const [r, g, b] = getComputedStyle(document.body).getPropertyValue('--ink').trim().split(' ');
  for (let i = 0; i < BARS; i++) {
    const mid = 1 - Math.abs(i - (BARS - 1) / 2) / BARS * 1.5;
    const voice = .07 + level * mid * (.6 + .4 * Math.sin(t * (9 + i * 1.7) + i * 2.1));
    const pulse = .1 + .34 * Math.max(0, Math.sin(t * 5.2 - i * .62)) ** 3;
    bar[i].to = voice * (1 - mix.v) + pulse * mix.v; bar[i].step(dt);
    const H = Math.max(7, Math.min(1, bar[i].v) * 98), X = 6 + i * 18.4, W = 8;
    const fade = wc.createLinearGradient(0, 51 - H / 2, 0, 51 + H / 2);
    fade.addColorStop(0, `rgb(${r} ${g} ${b})`); fade.addColorStop(.5, '#ffe3e7'); fade.addColorStop(1, `rgb(${r} ${g} ${b})`);
    wc.fillStyle = fade; wc.globalAlpha = .55 + .45 * Math.min(1, bar[i].v * 3);
    wc.beginPath(); wc.roundRect(X, 51 - H / 2, W, H, W / 2); wc.fill();
  }
}

// ---------- الكلام ----------
const probe = document.createElement('p');
probe.style.cssText = 'position:fixed;visibility:hidden;white-space:nowrap;font-size:15.5px;line-height:1.5;font-weight:500';
document.body.append(probe);

function say(text, who) {
  text = text.replace(/\s+/g, ' ').trim();
  if (text === shownText) return;
  const now = words.querySelector('p:not(.out)');
  if (now && who === 'jarvis' && now.dataset.who === who && text.startsWith(shownText)) now.textContent = tail(text); // الرد يتدفق: نكمل في مكانه
  else {
    if (now) { now.classList.add('out'); setTimeout(() => now.remove(), 300); }
    const p = document.createElement('p'); p.dataset.who = who; p.dir = 'auto'; p.className = `in ${who}`; p.textContent = tail(text); words.append(p);
    p.offsetWidth; p.classList.remove('in');
  }
  shownText = text; fit();
}
const tail = (s) => (s.length > 120 && !asking ? `… ${s.slice(s.indexOf(' ', s.length - 112) + 1)}` : s);

function fit() {
  if (!open) return;
  const p = words.querySelector('p:not(.out)');
  probe.textContent = p?.textContent || '';
  const side = asking ? 86 : 152, one = Math.ceil(probe.getBoundingClientRect().width) + 4, max = 560 - side, inner = Math.min(max, Math.max(one, asking ? 300 : 60));
  probe.style.whiteSpace = 'normal'; probe.style.width = `${inner}px`;
  const lines = Math.min(3, Math.round(probe.getBoundingClientRect().height / 23.25)) || 1;
  probe.style.whiteSpace = 'nowrap'; probe.style.width = 'auto';
  w.to = inner + side; h.to = asking ? 74 + lines * 23.25 : [60, 76, 98][lines - 1];
}

// ---------- الظهور والاختفاء ----------
function show() {
  clearTimeout(closing);
  if (open) return;
  open = true; seen.to = 1; y.to = TOP; fit(); lit.to = .6;
  if (!raf) { last = performance.now(); raf = requestAnimationFrame(tick); }
}
function hide(wait = 0) {
  clearTimeout(closing);
  closing = setTimeout(() => {
    if (!open) return;
    open = asking = false; document.body.classList.remove('asking'); lit.to = 0; target = 0;
    words.querySelectorAll('p').forEach((p) => { p.classList.add('out'); setTimeout(() => p.remove(), 260); }); shownText = null; spoken = '';
    setTimeout(() => { if (!open) { w.to = SEED.w; h.to = SEED.h; } }, 90);
    setTimeout(() => { if (!open) { y.to = SEED.y; seen.to = 0; } }, 250);
  }, wait);
}

function tick(now) {
  const dt = Math.min(.04, (now - last) / 1000); last = now; t += dt;
  level += (target - level) * (1 - Math.exp(-dt / (target > level ? .035 : .13)));
  for (const s of [w, h, y, seen, lit, shake]) s.step(dt);
  const speed = { listening: .5, thinking: 3.4, speaking: 1.1 }[state] || .25;
  if (!calm) { spin[0] += dt * speed * .8; spin[1] -= dt * speed * 1.5; turn += dt * (state === 'thinking' ? 300 : 46); }
  const W = Math.max(20, w.v), H = Math.max(6, h.v);
  pill.style.width = `${W}px`; pill.style.height = `${H}px`; pill.style.borderRadius = `${Math.min(H / 2, 32)}px`;
  pill.style.transform = `translate(calc(-50% + ${shake.v}px), ${y.v}px)`; pill.style.opacity = Math.max(0, Math.min(1, seen.v));
  pill.style.setProperty('--lit', Math.max(0, Math.min(1, lit.v + level * .5)).toFixed(3)); pill.style.setProperty('--turn', `${turn % 360}deg`);
  const inside = Math.max(0, Math.min(1, (H - 26) / 26)); // المحتوى يظهر بعد أن تتسع له
  for (const id of ['orb', 'wave', 'words']) $(id).style.opacity = id === 'wave' && asking ? 0 : inside;
  drawOrb(); drawWave(dt);
  if (!open && seen.still && y.still && seen.v < .01) { raf = 0; window.hud?.gone(); return; }
  raf = requestAnimationFrame(tick);
}

const NAMES = { listening: 'سامعك', thinking: 'ثانية…' };
export const on = {
  state(m) {
    const before = state; state = m.state;
    document.body.classList.toggle('error', state === 'error');
    if (state === 'idle') { target = 0; lit.to = .25; return hide(before === 'speaking' ? 1100 : 500); }
    show();
    lit.to = { listening: .75, thinking: .55, speaking: 1, error: .8 }[state];
    if (state === 'listening' && !asking) { spoken = ''; say(NAMES.listening, 'jarvis'); }
    if (state === 'thinking' && !shownText) say(NAMES.thinking, 'jarvis');
    if (state === 'error') shake.s = 420;
  },
  heard(m) { if (open) { spoken = ''; say(m.text, 'user'); } },
  said(m) { if (open) { spoken += m.text; if (spoken.trim()) say(spoken, 'jarvis'); } },
  step(m) { if (open) say(m.text, 'user'); },
  level(m) { target = m.value; },
  ask(m) { asking = true; show(); document.body.classList.add('asking'); say(m.text, 'jarvis'); fit(); },
  answered() { asking = false; document.body.classList.remove('asking'); shownText = null; say(NAMES.thinking, 'jarvis'); },
  close() { hide(0); },
  look(m) { document.documentElement.style.zoom = m.scale; calm = m.calm || system; },
};
$('yes').onclick = () => window.hud?.answer(true);
$('no').onclick = () => window.hud?.answer(false);
window.hud?.on((m) => on[m.type]?.(m));
window.pillTest = on;
window.hud?.ready();
