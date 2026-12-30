// الحركات فوق الصورة. كل توهج مصدره بكسلات الصورة نفسها، فيبقى مطابقًا لخطوطها.
const TAU = Math.PI * 2;

// قيم كل حالة؛ الانتقال بينها ناعم
const STATES = {
  idle:      { spin: 1,   glow: 0.16, breathe: 0.14, react: 0,   inflow: 0, scan: 0, waves: 0, ticks: 0 },
  listening: { spin: 1.5, glow: 0.26, breathe: 0.05, react: 0.9, inflow: 0, scan: 0, waves: 0, ticks: 1 },
  thinking:  { spin: 7,   glow: 0.30, breathe: 0.08, react: 0,   inflow: 1, scan: 1, waves: 0, ticks: 0 },
  speaking:  { spin: 2,   glow: 0.24, breathe: 0,    react: 1.1, inflow: 0, scan: 0, waves: 1, ticks: 0 },
  error:     { spin: 0.4, glow: 0.10, breathe: 0,    react: 0,   inflow: 0, scan: 0, waves: 0, ticks: 0 },
};
const SETTLE = 0.14; // ثابت زمني: يكتمل الانتقال تقريبًا خلال 450 مللي ثانية
const BOOT_STEP = 0.11, BOOT_DELAY = 0.7;

const canvas = (w, h) => Object.assign(document.createElement('canvas'), { width: w, height: h });

export class Effects {
  constructor(stage, cut, fx, audio) {
    Object.assign(this, { stage, cut, fx, audio });
    this.c = cut.getContext('2d'); this.g = fx.getContext('2d');
    this.p = { ...STATES.idle }; this.state = 'idle';
    this.angle = { disc: 0, core: 0, beam: 0 };
    this.level = 0; this.flash = 0; this.t = 0; this.boot = 0;
    this.mic = false; this.voice = true; this.typing = false;
    this.reduced = matchMedia('(prefers-reduced-motion: reduce)');
    this.particles = Array.from({ length: 90 }, (_, i) => ({ a: (i * 2.39996) % TAU, r: (i * 0.618) % 1, s: 0.6 + ((i * 7) % 10) / 12 }));
    this.prepare();
    stage.listeners.push(() => this.resize());
    document.addEventListener('visibilitychange', () => (document.hidden ? this.stop() : this.start()));
  }

  // يجهز القصاصات والتوهج من الصورة الأصلية مرة واحدة
  prepare() {
    const { img, layout } = this.stage, w = this.iw = img.naturalWidth, h = this.ih = img.naturalHeight;
    this.u = w / 1344; // المقاسات أدناه مكتوبة لعرض 1344، وتُضرب في هذا المعامل لأي دقة
    const src = canvas(w, h), sc = src.getContext('2d', { willReadFrequently: true });
    sc.drawImage(img, 0, 0);
    const px = sc.getImageData(0, 0, w, h);
    this.edge = this.stage.edgeColor(px.data, w, h);
    this.color = this.sample(px.data, w, h, layout.orb);

    // الأجزاء المضيئة فقط من الصورة
    const d = px.data;
    for (let i = 0; i < d.length; i += 4) {
      const m = Math.max(d[i], d[i + 1], d[i + 2]);
      const k = Math.min(1, Math.max(0, (m - 70) / 110));
      d[i + 3] = 255 * k * k * (3 - 2 * k);
    }
    const bright = canvas(w, h); bright.getContext('2d').putImageData(px, 0, 0);
    this.bloom = canvas(w, h);
    const b = this.bloom.getContext('2d');
    b.imageSmoothingQuality = 'high';
    b.drawImage(bright, 0, 0);
    b.globalCompositeOperation = 'lighter';
    for (const s of [4, 10]) { // تمويه بالتصغير ثم التكبير: يعمل في كل المتصفحات
      const small = canvas(Math.ceil(w / s / this.u), Math.ceil(h / s / this.u)), k = small.getContext('2d');
      k.imageSmoothingQuality = 'high';
      k.drawImage(bright, 0, 0, small.width, small.height);
      b.globalAlpha = s === 4 ? 0.7 : 0.6;
      b.drawImage(small, 0, 0, w, h);
    }
    this.src = src;
    this.buildParts();
  }

  buildParts() {
    const o = this.stage.layout.orb, W = this.iw, u = this.u;
    this.parts = {
      disc: this.ring(o.core * W, o.disc * W, 6 * u, 3 * u),
      core: this.ring(0, o.core * W, 0, 6 * u),
    };
    // التدريجات الخارجية يقطعها المؤشر والمدارات، فتدويرها يكسرها. نمرر عليها شعاعًا بدل ذلك
    this.gauge = this.ring(o.disc * W, o.gauge * W, 3 * u, 6 * u);
    this.soft = {};
    this.beam = canvas(Math.ceil(this.gauge.R), Math.ceil(this.gauge.R));
  }

  // يقتطع حلقة من الصورة ومن توهجها بحواف ناعمة
  ring(r0, r1, f0, f1) {
    const o = this.stage.layout.orb, cx = o.cx * this.iw, cy = o.cy * this.ih;
    const R = Math.ceil(r1 + f1 + 2), S = R * 2;
    const make = (from) => {
      const c = canvas(S, S), x = c.getContext('2d');
      x.drawImage(from, R - cx, R - cy);
      x.globalCompositeOperation = 'destination-in';
      const g = x.createRadialGradient(R, R, 0, R, R, R);
      if (r0 > 0) { g.addColorStop(Math.max(0, (r0 - f0) / R), 'transparent'); g.addColorStop((r0 + f0) / R, '#000'); } else g.addColorStop(0, '#000');
      g.addColorStop((r1 - f1) / R, '#000'); g.addColorStop(Math.min(1, (r1 + f1) / R), 'transparent');
      x.fillStyle = g; x.fillRect(0, 0, S, S);
      return c;
    };
    return { img: make(this.src), bloom: make(this.bloom), R };
  }

  // لون المؤثرات = متوسط ألمع بكسلات الحلقة الرئيسية
  sample(d, w, h, o) {
    const all = [];
    for (let a = 0; a < 360; a++) for (const k of [0.98, 1, 1.02]) {
      const x = Math.round(o.cx * w + Math.cos(a * TAU / 360) * o.ring * w * k), y = Math.round(o.cy * h + Math.sin(a * TAU / 360) * o.ring * w * k);
      const i = (y * w + x) * 4; all.push([d[i], d[i + 1], d[i + 2]]);
    }
    all.sort((p, q) => (q[0] + q[1] + q[2]) - (p[0] + p[1] + p[2]));
    const top = all.slice(0, all.length >> 1);
    return [0, 1, 2].map((i) => Math.round(top.reduce((s, c) => s + c[i], 0) / top.length));
  }

  resize() {
    const dpr = Math.min(devicePixelRatio || 1, 2);
    for (const c of [this.cut, this.fx]) { c.width = Math.round(this.stage.w * dpr); c.height = Math.round(this.stage.h * dpr); }
    this.k = this.cut.width / this.iw;
    this.draw();
  }

  setState(s) { if (STATES[s]) { this.state = s; if (s === 'error') this.flash = 1; } }

  start() {
    if (this.raf || document.hidden) return;
    this.last = performance.now();
    const tick = (now) => {
      this.raf = requestAnimationFrame(tick);
      if (this.saver && now - this.last < 30) return; // وضع التوفير: 30 إطارًا في الثانية
      const dt = Math.min(0.05, (now - this.last) / 1000); this.last = now;
      this.step(dt); this.draw();
    };
    this.raf = requestAnimationFrame(tick);
  }

  stop() { cancelAnimationFrame(this.raf); this.raf = 0; }

  step(dt) {
    const e = 1 - Math.exp(-dt / SETTLE), to = STATES[this.state];
    for (const key in to) this.p[key] += (to[key] - this.p[key]) * e;
    this.t += dt; this.boot += dt;
    const target = this.state === 'speaking' ? this.audio.outputLevel() : this.state === 'listening' ? this.audio.inputLevel() : 0;
    this.level += (target - this.level) * (1 - Math.exp(-dt / (target > this.level ? 0.03 : 0.12)));
    this.flash = Math.max(0, this.flash - dt / 0.9);
    if (!this.reduced.matches) {
      const s = this.p.spin * dt;
      this.angle.disc += s * 0.05; this.angle.core -= s * 0.09; this.angle.beam += s * 0.32;
    }
    for (const q of this.particles) { q.r -= dt * 0.55 * q.s * this.p.inflow; if (q.r < 0) q.r += 1; }
  }

  lit(order) { // ظهور متتابع عند التشغيل
    const x = Math.min(1, Math.max(0, (this.boot - BOOT_DELAY - order * BOOT_STEP) / 0.4));
    return { on: x, spark: this.reduced.matches ? 0 : Math.sin(x * Math.PI) * 0.9 };
  }

  draw() {
    if (!this.k) return;
    const { c, g, k, p } = this, L = this.stage.layout, o = L.orb, W = this.iw, H = this.ih;
    const cx = o.cx * W, cy = o.cy * H, rgb = this.color.join(',');
    const still = this.reduced.matches;
    for (const x of [c, g]) { x.setTransform(1, 0, 0, 1, 0, 0); x.clearRect(0, 0, this.cut.width, this.cut.height); x.setTransform(k, 0, 0, k, 0, 0); x.imageSmoothingQuality = 'high'; }

    // 1) قصاصات تدور في مكانها فوق الأصل تمامًا
    const orb = this.lit(0);
    if (!still && orb.on > 0) {
      c.globalAlpha = Math.min(1, this.boot / 1.1);
      for (const name of ['disc', 'core']) this.spin(c, this.parts[name].img, this.parts[name].R, cx, cy, this.angle[name]);
      c.globalAlpha = 1;
    }
    // يغطي نص "How can I assist you" ببكسلات الشريط نفسه أثناء الكتابة فقط
    if (this.typing) {
      const a = L.text.bar_clean, b = L.text.placeholder;
      c.drawImage(this.src, a.x * W, a.y * H, a.w * W, a.h * H, b.x * W, b.y * H, b.w * W, b.h * H);
    }

    // 2) التوهج
    g.globalCompositeOperation = 'lighter';
    const breath = still ? 0.5 : 0.5 - 0.5 * Math.cos(this.t * TAU / 5.5);
    const energy = p.glow + p.breathe * breath + p.react * this.level;
    const orbGlow = Math.min(0.72, energy * 0.8 * orb.on + orb.spark);
    for (const name of ['disc', 'core']) {
      g.globalAlpha = Math.min(1, orbGlow * (name === 'core' ? 1 : 0.8));
      this.spin(g, this.parts[name].bloom, this.parts[name].R, cx, cy, still ? 0 : this.angle[name]);
    }
    g.globalAlpha = Math.min(1, orbGlow * 0.55);
    this.spin(g, this.gauge.bloom, this.gauge.R, cx, cy, 0);
    g.globalAlpha = 1;
    if (!still) this.drawBeam(cx, cy, orb.on * (0.55 + 0.45 * Math.min(1, energy)));
    const halo = g.createRadialGradient(cx, cy, o.core * W * 0.3, cx, cy, o.outer * W * 1.5);
    halo.addColorStop(0, `rgba(${rgb},${0.22 * energy})`); halo.addColorStop(0.45, `rgba(${rgb},${0.2 * energy})`); halo.addColorStop(1, `rgba(${rgb},0)`);
    g.fillStyle = halo; g.fillRect(cx - o.outer * W * 1.5, cy - o.outer * W * 1.5, o.outer * W * 3, o.outer * W * 3);

    for (const [name, r] of Object.entries(L.elements)) {
      const b = this.lit(r.order);
      let a = 0.04 + 0.05 * breath;
      if (name.startsWith('spark')) a = 0.1 + 0.35 * breath + 0.5 * this.level;
      if (name === 'online') a = 0.1 + 0.3 * breath;
      if (name === 'badge') a = 0.1 + 0.6 * energy;
      if (name === 'mic_icon') a = this.mic ? 0.5 + 0.5 * (this.state === 'listening' ? this.level : 0) : 0;
      if (name === 'wave_icon') a = this.voice ? 0.25 + (this.state === 'speaking' ? this.level : 0) : 0;
      if (name === 'input_bar') a = this.typing ? 0 : 0.03; // وإلا أضاء النص المغطى
      this.glowSoft(name, r, Math.min(1, a * b.on + b.spark));
    }
    if (!still) this.sweep(L.elements.sys_wave, 3.2);
    if (!still) this.sweep(L.elements.neural_sync, 4.5);

    // 3) مؤثرات الحالات
    if (p.ticks > 0.02) this.drawTicks(cx, cy, o, W, rgb);
    if (p.waves > 0.02) this.drawWaves(cx, cy, o, W, rgb, still);
    if (p.inflow > 0.02 && !still) this.drawInflow(cx, cy, o, W, rgb);
    if (p.scan > 0.02 && !still) this.drawScan(cx, cy, o, W, rgb);
    if (this.flash > 0) this.drawFlash(cx, cy, o, W, H);
  }

  spin(x, image, R, cx, cy, a) { x.save(); x.translate(cx, cy); x.rotate(a); x.drawImage(image, -R, -R); x.restore(); }

  drawBeam(cx, cy, a) { // شعاعان متقابلان يضيئان خطوط التدريج المرسومة نفسها
    const b = this.beam.getContext('2d'), S = this.beam.width, R = this.gauge.R;
    b.globalCompositeOperation = 'copy';
    b.drawImage(this.gauge.bloom, 0, 0, S, S);
    b.globalCompositeOperation = 'destination-in';
    const c = b.createConicGradient(this.angle.beam, S / 2, S / 2);
    for (const at of [0, 0.5]) { c.addColorStop(at, 'transparent'); c.addColorStop(at + 0.16, '#000'); c.addColorStop(at + 0.166, 'transparent'); }
    c.addColorStop(1, 'transparent');
    b.fillStyle = c; b.fillRect(0, 0, S, S);
    this.g.globalAlpha = a; this.g.drawImage(this.beam, cx - R, cy - R, R * 2, R * 2); this.g.globalAlpha = 1;
  }

  // عنصر كامل بحواف متلاشية، فلا يظهر حوله مستطيل إن كانت خلفيته مضيئة
  glowSoft(name, r, a) {
    if (a <= 0.005) return;
    const W = this.iw, H = this.ih, m = 9 * this.u, x = r.x * W - m, y = r.y * H - m, w = Math.ceil(r.w * W + 2 * m), h = Math.ceil(r.h * H + 2 * m);
    const key = `${x},${y},${w},${h}`;
    if (this.soft[name]?.key !== key) {
      const c = canvas(w, h), t = c.getContext('2d');
      t.drawImage(this.bloom, -x, -y);
      t.globalCompositeOperation = 'destination-in';
      const round = /icon|spark/.test(name);
      for (const [gx, len] of [[1, w], [0, h]]) {
        const f = Math.min(0.5, (round ? len * 0.42 : m) / len), l = t.createLinearGradient(0, 0, gx * w, (1 - gx) * h);
        l.addColorStop(0, 'transparent'); l.addColorStop(f, '#000'); l.addColorStop(1 - f, '#000'); l.addColorStop(1, 'transparent');
        t.fillStyle = l; t.fillRect(0, 0, w, h);
      }
      this.soft[name] = { key, c };
    }
    this.g.globalAlpha = a; this.g.drawImage(this.soft[name].c, x, y); this.g.globalAlpha = 1;
  }

  glow(r, a) {
    if (a <= 0.005) return;
    const W = this.iw, H = this.ih, m = 0;
    const x = Math.max(0, r.x * W - m), y = Math.max(0, r.y * H - m), w = Math.min(W - x, r.w * W + 2 * m), h = Math.min(H - y, r.h * H + 2 * m);
    this.g.globalAlpha = a; this.g.drawImage(this.bloom, x, y, w, h, x, y, w, h); this.g.globalAlpha = 1;
  }

  // ومضة تمر على خط مرسوم في الصورة
  sweep(r, period) {
    const f = (this.t / period) % 1.5; if (f > 1) return;
    const n = 14, w = r.w * 0.34, x = r.x + (r.w - w) * f;
    for (let i = 0; i < n; i++) this.glow({ x: x + w * i / n, y: r.y, w: w / n, h: r.h }, 0.7 * Math.sin(f * Math.PI) * Math.sin((i + 0.5) / n * Math.PI));
  }

  drawTicks(cx, cy, o, W, rgb) {
    const g = this.g, spec = this.audio.inputSpectrum(48), u = this.u, r0 = o.ticks * W + 2 * u, max = (o.outer - o.ticks) * W - 3 * u;
    g.lineWidth = 1.4 * u; g.lineCap = 'round';
    for (let i = 0; i < 96; i++) {
      const v = spec[i < 48 ? i : 95 - i], a = Math.PI / 2 + (i + 0.5) / 96 * TAU, r1 = r0 + u + v * max;
      g.strokeStyle = `rgba(${rgb},${this.p.ticks * (0.12 + 0.75 * v)})`;
      g.beginPath(); g.moveTo(cx + Math.cos(a) * r0, cy + Math.sin(a) * r0); g.lineTo(cx + Math.cos(a) * r1, cy + Math.sin(a) * r1); g.stroke();
    }
  }

  drawWaves(cx, cy, o, W, rgb, still) {
    const g = this.g, spec = this.audio.outputSpectrum(24), lv = this.level, u = this.u;
    for (let n = 0; n < 3; n++) { // حلقات تتموج بطيف الصوت الفعلي
      const base = (o.ring + (o.outer - o.ring) * (0.15 + n * 0.36)) * W + lv * 10 * u;
      g.strokeStyle = `rgba(${rgb},${this.p.waves * Math.min(0.75, lv * (1.1 - n * 0.28))})`;
      g.lineWidth = (1.8 - n * 0.4) * u; g.beginPath();
      for (let i = 0; i <= 144; i++) {
        const a = i / 144 * TAU, m = Math.abs(((i / 144) * 4) % 2 - 1) * 23, j = Math.floor(m), v = spec[j] + (spec[Math.min(23, j + 1)] - spec[j]) * (m - j);
        const r = base + v * 15 * u * Math.sin(a * 8 + (still ? 0 : this.t * (2 + n)));
        g[i ? 'lineTo' : 'moveTo'](cx + Math.cos(a) * r, cy + Math.sin(a) * r);
      }
      g.closePath(); g.stroke();
    }
  }

  drawInflow(cx, cy, o, W, rgb) {
    const g = this.g, r0 = o.core * W * 0.5, r1 = o.outer * W * 1.45;
    for (const q of this.particles) {
      const e = q.r * q.r, r = r0 + (r1 - r0) * e, a = q.a + (1 - q.r) * 1.6, al = this.p.inflow * Math.sin(q.r * Math.PI) * 0.85;
      g.fillStyle = `rgba(${rgb},${al})`; g.beginPath(); g.arc(cx + Math.cos(a) * r, cy + Math.sin(a) * r, (0.8 + q.s * 0.8) * this.u, 0, TAU); g.fill();
    }
  }

  drawScan(cx, cy, o, W, rgb) {
    const g = this.g, u = this.u, band = 46 * u, R = o.ring * W, y = cy + Math.sin(this.t * 2.2) * R * 0.92, dir = Math.cos(this.t * 2.2) > 0 ? -1 : 1;
    g.save(); g.beginPath(); g.arc(cx, cy, R - 3 * u, 0, TAU); g.clip();
    const l = g.createLinearGradient(0, y, 0, y + dir * band);
    l.addColorStop(0, `rgba(${rgb},${0.38 * this.p.scan})`); l.addColorStop(1, `rgba(${rgb},0)`);
    g.fillStyle = l; g.fillRect(cx - R, Math.min(y, y + dir * band), R * 2, band);
    g.fillStyle = `rgba(${rgb},${0.8 * this.p.scan})`; g.fillRect(cx - R, y - 0.7 * u, R * 2, 1.4 * u);
    g.restore();
  }

  drawFlash(cx, cy, o, W, H) {
    const g = this.g, a = (this.reduced.matches ? 0.6 : 0.7 + 0.3 * Math.cos(this.flash * TAU * 2)) * Math.sqrt(this.flash);
    const f = g.createRadialGradient(cx, cy, 0, cx, cy, o.outer * W * 1.6);
    f.addColorStop(0, `rgba(255,170,60,${0.55 * a})`); f.addColorStop(0.55, `rgba(255,150,50,${0.4 * a})`); f.addColorStop(1, 'rgba(255,150,50,0)');
    g.fillStyle = f; g.fillRect(0, 0, W, H);
    g.strokeStyle = `rgba(255,180,80,${0.9 * a})`; g.lineWidth = 2.5 * this.u; g.beginPath(); g.arc(cx, cy, o.ring * W, 0, TAU); g.stroke();
  }
}
