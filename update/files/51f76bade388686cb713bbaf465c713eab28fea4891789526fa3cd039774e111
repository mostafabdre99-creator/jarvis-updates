// الميكروفون، وتشغيل مقاطع الرد بالترتيب، وقياس الصوت الفعلي للحركة.
export class Audio {
  constructor() {
    this.rate = 24000; this.sources = new Set(); this.next = 0; this.stream = 0; this.stopped = 0; this.ended = false;
    this.onFrame = () => {}; this.onDone = () => {}; this.onLost = () => {};
  }

  async unlock() { // المتصفح لا يسمح بالصوت إلا بعد نقرة أو ضغطة مفتاح
    if (!this.ctx) {
      this.ctx = new AudioContext({ latencyHint: 'interactive' });
      this.out = this.analyser(1024, 0.6); this.gain = this.ctx.createGain(); this.gain.gain.value = this.volume ?? 1;
      this.out.connect(this.gain).connect(this.ctx.destination);
    }
    if (this.ctx.state !== 'running') await this.ctx.resume();
  }

  setVolume(v) { this.volume = v; if (this.gain) this.gain.gain.value = v; }

  analyser(size, smooth) {
    const a = this.ctx.createAnalyser(); a.fftSize = size; a.smoothingTimeConstant = smooth;
    a.time = new Float32Array(size); a.freq = new Uint8Array(a.frequencyBinCount); return a;
  }

  async startMic() {
    if (this.mic) return;
    await this.unlock();
    const media = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } });
    try {
      if (!this.worklet) { await this.ctx.audioWorklet.addModule('js/mic-worklet.js'); this.worklet = true; }
      const node = this.ctx.createMediaStreamSource(media), tap = new AudioWorkletNode(this.ctx, 'mic', { numberOfOutputs: 0 });
      this.in = this.analyser(1024, 0.55);
      node.connect(this.in); node.connect(tap);
      tap.port.onmessage = (e) => this.onFrame(e.data);
      media.getTracks()[0].onended = () => { this.stopMic(); this.onLost(); };
      this.mic = { media, node, tap };
    } catch (e) { media.getTracks().forEach((t) => t.stop()); throw e; }
  }

  stopMic() {
    if (!this.mic) return;
    const { media, node, tap } = this.mic;
    media.getTracks().forEach((t) => { t.onended = null; t.stop(); }); node.disconnect(); tap.port.onmessage = null;
    this.mic = this.in = null;
  }

  source(b64) {
    const raw = atob(b64), n = raw.length >> 1, buf = this.ctx.createBuffer(1, n, this.rate), ch = buf.getChannelData(0);
    for (let i = 0; i < n; i++) { const v = raw.charCodeAt(2 * i) | (raw.charCodeAt(2 * i + 1) << 8); ch[i] = (v > 32767 ? v - 65536 : v) / 32768; }
    const s = this.ctx.createBufferSource(); s.buffer = buf; s.connect(this.out);
    return s;
  }

  async sample(b64) { // عينة صوت من الإعدادات: واحدة في المرة
    await this.unlock();
    try { this.trial?.stop(); } catch { /* انتهت */ }
    this.trial = this.source(b64); this.trial.start();
  }

  play(stream, b64) {
    if (stream <= this.stopped) return; // مقطع من رد أُوقف
    if (stream !== this.stream) { this.stream = stream; this.ended = false; if (!this.sources.size) this.next = 0; }
    if (this.ctx?.state !== 'running') return;
    const s = this.source(b64), buf = s.buffer;
    const now = this.ctx.currentTime;
    if (this.next < now + 0.01) this.next = now + 0.05; // هامش صغير ضد التقطيع
    s.start(this.next); this.next += buf.duration;
    this.sources.add(s);
    s.onended = () => { this.sources.delete(s); this.check(); };
  }

  chime() { // نغمتان قصيرتان: سمعت اسمي، تفضل
    if (this.ctx?.state !== 'running') return;
    [[620, 0], [930, 0.09]].forEach(([hz, at]) => {
      const o = this.ctx.createOscillator(), g = this.ctx.createGain(), t = this.ctx.currentTime + at;
      o.frequency.value = hz; g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(0.09, t + 0.012); g.gain.exponentialRampToValueAtTime(0.0005, t + 0.2);
      o.connect(g).connect(this.ctx.destination); o.start(t); o.stop(t + 0.22);
    });
  }

  end(stream) { if (stream > this.stopped) { this.stream = stream; this.ended = true; this.check(); } }
  check() { if (this.ended && !this.sources.size) { this.ended = false; this.onDone(this.stream); } }

  stop(stream = this.stream) {
    this.stopped = Math.max(this.stopped, stream); this.ended = false; this.next = 0;
    for (const s of this.sources) { s.onended = null; try { s.stop(); } catch { /* لم يبدأ بعد */ } s.disconnect(); }
    this.sources.clear();
  }

  level(a, gain) {
    if (!a) return 0;
    a.getFloatTimeDomainData(a.time);
    let e = 0; for (const v of a.time) e += v * v;
    return Math.min(1, Math.sqrt(e / a.time.length) * gain);
  }
  outputLevel() { return this.level(this.out, 4.5); }
  inputLevel() { return this.level(this.in, 7); }

  spectrum(a, n) { // نطاقات لوغاريتمية من 90Hz إلى 6kHz
    const out = new Float32Array(n);
    if (!a) return out;
    a.getByteFrequencyData(a.freq);
    const hz = this.ctx.sampleRate / a.fftSize;
    for (let i = 0; i < n; i++) {
      const lo = Math.floor(90 * (66 ** (i / n)) / hz), hi = Math.max(lo + 1, Math.ceil(90 * (66 ** ((i + 1) / n)) / hz));
      let m = 0; for (let j = lo; j < hi && j < a.freq.length; j++) m = Math.max(m, a.freq[j]);
      out[i] = (m / 255) ** 1.6;
    }
    return out;
  }
  inputSpectrum(n) { return this.spectrum(this.in, n); }
  outputSpectrum(n) { return this.spectrum(this.out, n); }
}
