// وضع المعايرة: ?calibrate=1  يظهر حدود المناطق، ويسمح بسحبها وتغيير حجمها وحفظها.
export function calibrate(stage, effects) {
  const L = stage.layout, aspect = stage.img.naturalWidth / stage.img.naturalHeight;
  const clamp = (v, max = 1) => Math.min(max, Math.max(0, v));

  function drag(node, onMove) {
    node.addEventListener('pointerdown', (e) => {
      e.preventDefault(); e.stopPropagation(); node.setPointerCapture(e.pointerId);
      let { clientX: x, clientY: y } = e;
      const move = (m) => { onMove((m.clientX - x) / stage.w, (m.clientY - y) / stage.h); x = m.clientX; y = m.clientY; };
      node.addEventListener('pointermove', move);
      node.addEventListener('pointerup', () => node.removeEventListener('pointermove', move), { once: true });
    });
  }
  function box(name, circle) {
    const n = document.createElement('div'), b = document.createElement('b'), h = document.createElement('i');
    n.className = `cal${circle ? ' circle' : ''}`; b.textContent = name; n.append(b, h); stage.el.append(n);
    return [n, h];
  }

  for (const group of ['elements', 'zones', 'text']) for (const [name, r] of Object.entries(L[group])) {
    const [n, h] = box(`${group}.${name}`), show = () => stage.place(n, r);
    drag(n, (dx, dy) => { r.x = clamp(r.x + dx, 1 - r.w); r.y = clamp(r.y + dy, 1 - r.h); show(); });
    drag(h, (dx, dy) => { r.w = clamp(r.w + dx, 1 - r.x); r.h = clamp(r.h + dy, 1 - r.y); show(); });
    show();
  }
  // دوائر الكرة: السحب يحرك المركز المشترك، والمقبض يغير نصف القطر
  const o = L.orb, circles = [];
  const showAll = () => circles.forEach((f) => f());
  for (const name of ['outer', 'arcs_out', 'arcs_in', 'disc', 'ring', 'core']) {
    const [n, h] = box(`orb.${name}`, true);
    circles.push(() => stage.place(n, { x: o.cx - o[name], y: o.cy - o[name] * aspect, w: o[name] * 2, h: o[name] * 2 * aspect }));
    drag(n, (dx, dy) => { o.cx = clamp(o.cx + dx); o.cy = clamp(o.cy + dy); showAll(); });
    drag(h, (dx) => { o[name] = clamp(o[name] + dx, 0.5); showAll(); });
  }
  showAll();
  addEventListener('pointerup', () => effects.buildParts());

  const bar = document.createElement('div'), save = document.createElement('button'), msg = document.createElement('span');
  bar.id = 'calbar'; save.textContent = 'حفظ المواضع'; msg.textContent = 'اسحب المستطيل لتحريكه، والمربع الصغير لتغيير حجمه';
  save.onclick = async () => {
    const r = await fetch('/api/layout', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(L) });
    msg.textContent = r.ok ? 'حُفظت المواضع في layout.json' : 'تعذر الحفظ';
  };
  bar.append(save, msg); document.body.append(bar);
}
