// يعرض الصورة الأصلية بنسبتها، ويحوّل النسب في layout.json إلى مواضع فعلية.
export class Stage {
  constructor(el, img, layout) {
    this.el = el; this.img = img; this.layout = layout; this.listeners = [];
    this.fit = this.fit.bind(this);
    addEventListener('resize', this.fit);
  }

  fit() {
    const { naturalWidth: iw, naturalHeight: ih } = this.img;
    const k = Math.min(innerWidth / iw, innerHeight / ih);
    this.w = Math.round(iw * k); this.h = Math.round(ih * k);
    const s = this.el.style;
    s.left = `${Math.floor((innerWidth - this.w) / 2)}px`;
    s.top = `${Math.floor((innerHeight - this.h) / 2)}px`;
    s.width = `${this.w}px`; s.height = `${this.h}px`;
    s.setProperty('--u', `${this.w / 1344}px`);
    this.listeners.forEach((f) => f());
  }

  place(node, r) {
    Object.assign(node.style, { left: `${r.x * 100}%`, top: `${r.y * 100}%`, width: `${r.w * 100}%`, height: `${r.h * 100}%` });
  }

  // متوسط لون الحافة، لملء الفراغ حول الصورة
  edgeColor(data, w, h) {
    const sum = [0, 0, 0]; let n = 0;
    const add = (x, y) => { const i = (y * w + x) * 4; sum[0] += data[i]; sum[1] += data[i + 1]; sum[2] += data[i + 2]; n++; };
    for (let y = Math.floor(h * 0.08); y < h; y += 2) { add(0, y); add(w - 1, y); }
    for (let x = 0; x < w; x += 2) add(x, h - 1);
    return `rgb(${sum.map((v) => Math.round(v / n)).join(' ')})`;
  }
}
