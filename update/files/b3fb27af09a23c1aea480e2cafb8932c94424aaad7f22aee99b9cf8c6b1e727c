// كف مفتوحة أمام الكاميرا = اسكت. يعمل على الجهاز نفسه، ولا تُرسل أي صورة.
const dist = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);

// نقاط اليد الإحدى والعشرون: الأصابع كلها ممدودة ومتجهة لأعلى
export function isOpenPalm(p) {
  if (!p || p.length < 21) return false;
  const wrist = p[0], size = dist(wrist, p[9]);
  if (size < 0.08) return false; // يد بعيدة جدًا
  const straight = [[8, 6, 5], [12, 10, 9], [16, 14, 13], [20, 18, 17]]
    .every(([tip, mid, base]) => dist(p[tip], wrist) > dist(p[mid], wrist) * 1.12 && p[tip].y < p[base].y);
  return straight && dist(p[4], p[17]) > dist(p[3], p[17]) && dist(p[4], p[9]) > size * 0.55;
}

let loading;
function detector() {
  return loading ||= new Promise((ok, fail) => {
    const s = document.createElement('script');
    s.src = 'hands/hands.js'; s.onload = ok; s.onerror = fail; document.head.append(s);
  }).then(async () => {
    const hands = new window.Hands({ locateFile: (f) => `hands/${f}` });
    hands.setOptions({ maxNumHands: 1, modelComplexity: 0, minDetectionConfidence: 0.7, minTrackingConfidence: 0.6 });
    let found = null;
    hands.onResults((r) => { found = r.multiHandLandmarks?.[0] || null; });
    await hands.initialize();
    return async (video) => { found = null; await hands.send({ image: video }); return found; };
  });
}

// يراقب ما دام watching() صحيحًا، ويستدعي onPalm بعد ثبات الكف قليلًا
export async function watchPalm(video, watching, onPalm) {
  let look;
  try { look = await detector(); } catch (e) { loading = undefined; console.warn('palm', e); return false; }
  (async () => {
    let since = 0;
    while (video.srcObject) {
      await new Promise((r) => setTimeout(r, watching() ? 120 : 400));
      if (!watching() || video.readyState < 2) { since = 0; continue; }
      let open = false;
      try { open = isOpenPalm(await look(video)); } catch { /* إطار تالف */ }
      since = open ? since || performance.now() : 0;
      if (since && performance.now() - since > 250) { since = 0; onPalm(); }
    }
  })();
  return true;
}
