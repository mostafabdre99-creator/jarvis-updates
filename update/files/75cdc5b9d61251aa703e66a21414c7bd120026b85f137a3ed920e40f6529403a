// الكاميرا لا تعمل إلا حين يطلب المستخدم. الصورة الصغيرة تظهر ما دامت مفتوحة، فيعرف دائمًا متى تراه.
import { watchPalm } from './palm.js';

export class Camera {
  constructor(video, watching, onPalm, onLost) {
    this.video = video; this.watching = watching; this.onPalm = onPalm; this.onLost = onLost; this.live = false; this.timer = 0;
  }

  async open() {
    clearTimeout(this.timer);
    if (this.video.srcObject) return;
    const media = await navigator.mediaDevices.getUserMedia({ video: { width: { ideal: 1280 }, height: { ideal: 720 } } });
    media.getVideoTracks()[0].onended = () => { this.close(); this.onLost(); };
    this.video.srcObject = media; this.video.hidden = false;
    await this.video.play();
    this.fresh = performance.now();
  }

  close() {
    clearTimeout(this.timer); this.live = false;
    this.video.srcObject?.getTracks().forEach((t) => { t.onended = null; t.stop(); });
    this.video.srcObject = null; this.video.hidden = true;
  }

  async setLive(on) {
    if (!on) return this.close();
    await this.open(); this.live = true;
    watchPalm(this.video, this.watching, this.onPalm);
  }

  async shot() {
    await this.open();
    const wait = 900 - (performance.now() - this.fresh); // الكاميرا تحتاج لحظة لتضبط إضاءتها
    if (wait > 0) await new Promise((r) => setTimeout(r, wait));
    const { videoWidth: w, videoHeight: h } = this.video, k = Math.min(1, 1280 / w);
    const c = Object.assign(document.createElement('canvas'), { width: Math.round(w * k), height: Math.round(h * k) });
    c.getContext('2d').drawImage(this.video, 0, 0, c.width, c.height);
    if (!this.live) this.timer = setTimeout(() => this.close(), 6000); // لقطة واحدة: تُغلق وحدها
    return c.toDataURL('image/jpeg', 0.85).split(',')[1];
  }
}
