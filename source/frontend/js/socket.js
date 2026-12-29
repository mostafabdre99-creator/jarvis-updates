// اتصال WebSocket مع إعادة اتصال تلقائية بتأخير متزايد.
export class Socket {
  constructor(onMessage, onStatus) { this.onMessage = onMessage; this.onStatus = onStatus; this.tries = 0; this.connect(); }

  connect() {
    const ws = this.ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws`);
    ws.onopen = () => { this.tries = 0; this.onStatus('open'); };
    ws.onmessage = (e) => this.onMessage(JSON.parse(e.data));
    ws.onclose = (e) => {
      if (e.code === 4000) return this.onStatus('replaced');
      this.onStatus('lost');
      setTimeout(() => this.connect(), Math.min(8000, 400 * 2 ** this.tries++) + Math.random() * 200);
    };
  }

  get open() { return this.ws.readyState === 1; }
  send(type, data = {}) { if (this.open) this.ws.send(JSON.stringify({ type, ...data })); return this.open; }
  // إن تراكم الصوت بسبب بطء الاتصال نتخلص من القديم بدل تأخير الجديد
  audio(buffer) { if (this.open && this.ws.bufferedAmount < 64000) this.ws.send(buffer); }
}
