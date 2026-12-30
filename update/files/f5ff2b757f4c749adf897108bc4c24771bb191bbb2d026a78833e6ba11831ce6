// أيقونات وأزرار النافذة، مشتركة بين الإعدادات ونافذة التحديث
const $ = (id) => document.getElementById(id);
const ICONS = {
  gear: '<circle cx="12" cy="12" r="3.2"/><path d="M12 2.5l1 2.7 2.4 1 2.6-1.2 1.6 1.6L18.4 9.2l1 2.3 2.1.5v1.9l-2.4.8-1 2.3 1.2 2.4-1.7 1.6-2.5-1.1-2.3.9-.9 2.7h-2l-.9-2.7-2.3-.9L4.200 20l-1.500-1.700 1.200-2.300-1-2.300-2.400-.8V11l2.500-.7 1-2.300L2.900 5.500 4.500 4 7 5.200l2.300-1 .9-2.700z" transform="translate(1.200 1.100) scale(.9)"/>',
  palette: '<path d="M12 3a9 9 0 1 0 0 18c1.500 0 2-1 1.700-2.100-.5-1.700.5-2.900 2.100-2.900H18a3 3 0 0 0 3-3.200C20.600 7.300 16.800 3 12 3z"/><circle cx="7.500" cy="12" r="1"/><circle cx="9.500" cy="7.800" r="1"/><circle cx="14.500" cy="7.500" r="1"/>',
  speaker: '<path d="M3.500 9.500v5h3.500l5 4.200V5.300L7 9.500z"/><path d="M15.500 9a4.300 4.300 0 0 1 0 6M18.300 6.500a8 8 0 0 1 0 11"/>',
  brain: '<path d="M12 5.200A2.800 2.800 0 0 0 6.800 6 3 3 0 0 0 4.500 9.800 3.200 3.200 0 0 0 4.700 15 3 3 0 0 0 8 19a2.600 2.600 0 0 0 4-1.200zM12 5.200A2.800 2.800 0 0 1 17.200 6a3 3 0 0 1 2.300 3.800 3.200 3.200 0 0 1-.2 5.200A3 3 0 0 1 16 19a2.600 2.600 0 0 1-4-1.200z"/><path d="M8.200 9.800c1.200 0 1.900.7 1.900 1.800M15.800 9.800c-1.200 0-1.900.7-1.900 1.800M8 14.800c.9-.8 1.700-.8 2.400-.2M16 14.800c-.9-.8-1.700-.8-2.400-.2"/>',
  chip: '<rect x="6" y="6" width="12" height="12" rx="1.500"/><rect x="9.500" y="9.500" width="5" height="5"/><path d="M9 6V3M12 6V3M15 6V3M9 21v-3M12 21v-3M15 21v-3M6 9H3M6 12H3M6 15H3M21 9h-3M21 12h-3M21 15h-3"/>',
  shield: '<path d="M12 3l7.500 2.800v5.400c0 4.700-3.100 8-7.500 9.800-4.400-1.800-7.500-5.100-7.500-9.800V5.800z"/><path d="M8.800 11.800l2.300 2.300 4.200-4.500"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5.500M12 7.600v.1"/>',
  screen: '<rect x="3" y="4" width="18" height="12.500" rx="1.500"/><path d="M12 16.500V20M8 20.500h8"/>',
  mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.500 11.500a6.500 6.500 0 0 0 13 0M12 18v3"/>',
  key: '<circle cx="8" cy="15.500" r="4.300"/><path d="M11.200 12.400L20 3.600M16.500 7.200l2.700 2.700M14 9.700l1.700 1.700"/>',
  user: '<circle cx="12" cy="8" r="4.200"/><path d="M4 20.500c.8-4 4-6 8-6s7.200 2 8 6"/>',
  link: '<path d="M10 14a4 4 0 0 0 6 .4l3-3a4.200 4.200 0 0 0-6-6l-1.500 1.500M14 10a4 4 0 0 0-6-.4l-3 3a4.200 4.200 0 0 0 6 6l1.500-1.500"/>',
  spark: '<path d="M12 3l1.900 6.100L20 11l-6.100 1.900L12 19l-1.900-6.100L4 11l6.100-1.900zM19 16.500v4M17 18.500h4"/>',
  reset: '<path d="M20 5v5h-5M4 19v-5h5"/><path d="M19.300 10A8 8 0 0 0 5.500 7.500M4.700 14a8 8 0 0 0 13.800 2.500"/>',
  check: '<path d="M5 12.500l4.500 4.500L19 7.500"/>', down: '<path d="M12 3.500V15M7 10.500l5 5 5-5M4.500 20h15"/>', dot: '<path d="M12 7l5 5-5 5-5-5z"/>', warn: '<path d="M12 4L2.800 19.500h18.400zM12 10v4.500M12 17v.1"/>',
};
const icon = (name) => { const t = document.createElement('template'); t.innerHTML = `<svg class="i" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name]}</svg>`; return t.content.firstChild; };
for (const el of document.querySelectorAll('[data-icon]')) el.prepend(icon(el.dataset.icon));
for (const b of document.querySelectorAll('[data-win]')) b.addEventListener('click', () => window.jarvis.win(b.dataset.win));

// سطور «الجديد»: كل سطر نقطة، وما قبل النقطتين عنوانها
function news(box, notes) {
  box.replaceChildren(...String(notes || '').split('\n').map((l) => l.trim()).filter(Boolean).map((line) => {
    const row = document.createElement('div'), text = document.createElement('p'), m = /^([^:]{2,40}):\s+(.+)$/.exec(line);
    row.className = 'new'; row.append(icon('dot'));
    if (m) { const b = document.createElement('b'); b.textContent = m[1]; text.append(b, document.createElement('br'), m[2]); } else text.textContent = line;
    row.append(text); return row;
  }));
}
