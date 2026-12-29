// يحوّل صوت الميكروفون إلى 16kHz PCM16 ويرسله في إطارات 32 مللي ثانية.
class Mic extends AudioWorkletProcessor {
  constructor() {
    super();
    this.ratio = sampleRate / 16000; this.sum = 0; this.weight = 0; this.out = new Int16Array(512); this.n = 0;
  }
  process([input]) {
    const x = input[0];
    if (!x) return true;
    for (let i = 0; i < x.length; i++) { // متوسط العينات الواقعة داخل كل عينة ناتجة
      let left = 1;
      while (left > 1e-9) {
        const take = Math.min(left, this.ratio - this.weight);
        this.sum += x[i] * take; this.weight += take; left -= take;
        if (this.weight >= this.ratio - 1e-9) {
          this.out[this.n++] = Math.max(-1, Math.min(1, this.sum / this.ratio)) * 32767;
          this.sum = this.weight = 0;
          if (this.n === 512) { this.port.postMessage(this.out.buffer, [this.out.buffer]); this.out = new Int16Array(512); this.n = 0; }
        }
      }
    }
    return true;
  }
}
registerProcessor('mic', Mic);
