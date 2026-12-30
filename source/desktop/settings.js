const SECRET = ['GROQ_API_KEY', 'GEMINI_API_KEY', 'NVIDIA_API_KEY', 'CUSTOM_API_KEY', 'GOOGLE_CALENDAR_ICS', 'GMAIL_APP_PASSWORD', 'TELEGRAM_BOT_TOKEN'];
const TEXT = [...SECRET, 'CUSTOM_BASE_URL', 'CUSTOM_MODEL', 'GMAIL_ADDRESS', 'USER_TITLE', 'DEFAULT_CITY', 'BRIEF_TIME'];
const CHOICE = ['VOICE_NAME', 'VOICE_SPEED', 'VOICE_SOURCE', 'WAKE_SENSITIVITY', 'VOICE_LOCK', 'PERF', 'PILL_OPACITY', 'PILL_SCALE', 'VOICE_VOLUME'];
const SWITCH = ['AUTOSTART', 'AUTO_LISTEN', 'TRAY', 'PILL', 'CHAT_MODE', 'CALM'];
const api = window.jarvis;
let warned = false;
const say = (text, ok) => { $('msg').textContent = text; $('msg').classList.toggle('ok', Boolean(ok)); };

// ---------- الأقسام: «عام» يعرض أهم ما في كل قسم، والبقية تعرض القسم كاملًا ----------
function go(page) {
  document.body.dataset.page = page;
  for (const b of document.querySelectorAll('nav button')) {
    if (b.dataset.go === page) { b.setAttribute('aria-current', 'page'); $('title').textContent = page === 'home' ? 'الإعدادات' : b.textContent.trim(); } else b.removeAttribute('aria-current');
  }
  for (const c of document.querySelectorAll('.card')) { c.hidden = !c.dataset.on.split(' ').includes(page); c.classList.toggle('wide', page !== 'home'); }
  $('cards').scrollTop = 0; drawGraphs();
}
for (const b of document.querySelectorAll('nav button')) b.addEventListener('click', () => go(b.dataset.go));

// ---------- القيم ----------
function paint(r) {
  r.style.setProperty('--p', `${((r.value - r.min) / (r.max - r.min)) * 100}%`);
  if (!r.disabled) r.nextElementSibling.textContent = `${r.value}%`;
  $('fake').style.opacity = $('PILL').checked ? $('PILL_OPACITY').value / 100 : 0.12;
  $('fake').style.scale = $('PILL_SCALE').value / 100;
}
function fill(v) {
  for (const id of [...TEXT, ...CHOICE]) if (id in v && typeof v[id] !== 'boolean') $(id).value = v[id];
  for (const id of SWITCH) if (id in v) $(id).checked = v[id] === '1';
  for (const r of document.querySelectorAll('input[type=range]')) paint(r);
}
for (const r of document.querySelectorAll('input[type=range]')) r.addEventListener('input', () => paint(r));
$('PILL').addEventListener('change', () => paint($('PILL_SCALE')));

const saved = (v) => { for (const id of SECRET) { $(id).value = ''; $(id).placeholder = v[id] ? 'محفوظ. اتركه فارغًا للإبقاء عليه' : ''; } };
api.get().then((v) => {
  fill(v); saved(v);
  document.body.classList.toggle('calm', v.CALM === '1');
  if (!v.GEMINI_API_KEY && !v.GROQ_API_KEY) { go('mind'); say('ضع مفتاح Gemini المجاني ليبدأ جارفيس.'); $('GEMINI_API_KEY').focus(); }

  $('form').addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!v.GEMINI_API_KEY && !v.GROQ_API_KEY && !$('GEMINI_API_KEY').value.trim() && !$('GROQ_API_KEY').value.trim() && !warned) {
      warned = true; go('mind'); say('مفتاح Gemini غير موجود. اضغط تطبيق مرة أخرى للمتابعة بدونه.'); $('GEMINI_API_KEY').focus();
      return;
    }
    $('save').disabled = true; say('جارٍ التطبيق…', true);
    const values = Object.fromEntries([...TEXT, ...CHOICE].map((id) => [id, $(id).value]));
    for (const id of SWITCH) values[id] = $(id).checked ? '1' : '0';
    const now = await api.save(values);
    $('save').disabled = false;
    if (!now) { say('لم يكتمل التطبيق. جرّب مرة أخرى.'); return; }
    v = now; fill(v); saved(v); document.body.classList.toggle('calm', v.CALM === '1');
    say('تم التطبيق.', true); readVolume();
  });
});
$('defaults').addEventListener('click', async () => { fill(await api.defaults()); say('عادت القيم الأصلية، ومفاتيحك وحساباتك كما هي. اضغط تطبيق للحفظ.', true); });

// ---------- صوت الجهاز: يتغير فورًا ----------
async function readVolume(level) {
  const now = await api.volume(level), r = $('sysvol');
  r.disabled = typeof now !== 'number';
  if (r.disabled) r.nextElementSibling.textContent = '—'; else if (level === undefined) r.value = now;
  paint(r);
}
let sending = 0;
$('sysvol').addEventListener('input', () => { clearTimeout(sending); sending = setTimeout(() => readVolume(Number($('sysvol').value)), 60); });
readVolume(); addEventListener('focus', () => readVolume());

// ---------- المعالج والذاكرة: قراءات حقيقية ----------
const past = { cpu: [], ram: [] };
function graph(id, list) {
  const c = $(id), r = devicePixelRatio, W = c.width = c.clientWidth * r, H = c.height = c.clientHeight * r;
  if (!W || list.length < 2) return;
  const x = c.getContext('2d'), step = W / 59, at = (i) => [W - (list.length - 1 - i) * step, H - 3 * r - (list[i] / 100) * (H - 8 * r)];
  x.beginPath(); list.forEach((_v, i) => { const [a, b] = at(i); if (!i) x.moveTo(a, b); else { const [p, q] = at(i - 1); x.bezierCurveTo(p + step / 2, q, a - step / 2, b, a, b); } });
  x.strokeStyle = '#ff4a5c'; x.lineWidth = 1.6 * r; x.stroke();
  x.lineTo(W, H); x.lineTo(at(0)[0], H); x.closePath();
  const g = x.createLinearGradient(0, 0, 0, H); g.addColorStop(0, 'rgb(255 61 80 / .55)'); g.addColorStop(1, 'rgb(255 61 80 / .06)'); x.fillStyle = g; x.fill();
}
const drawGraphs = () => { graph('gcpu', past.cpu); graph('gram', past.ram); };
async function stats() {
  const s = await api.stats();
  if (!s) return;
  for (const k of ['cpu', 'ram']) { past[k].push(s[k]); if (past[k].length > 60) past[k].shift(); $(k).textContent = `${Math.round(s[k])}%`; }
  drawGraphs();
}
stats(); setInterval(stats, 1000); addEventListener('resize', drawGraphs);

// ---------- الساعة والبطارية ----------
const clock = () => { const d = new Date(); $('time').textContent = d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' }); $('date').textContent = d.toLocaleDateString('en-US', { month: 'short', day: '2-digit' }).toUpperCase(); };
clock(); setInterval(clock, 5000);
navigator.getBattery?.().then((b) => { const show = () => { $('bat').hidden = b.level === 1 && b.charging; $('bat').textContent = `${Math.round(b.level * 100)}%`; }; show(); b.onlevelchange = b.onchargingchange = show; }).catch(() => {});
const net = () => { $('online').textContent = navigator.onLine ? 'متصل' : 'لا يوجد إنترنت'; }; net(); addEventListener('online', net); addEventListener('offline', net);

// ---------- النسخة والتحديث ----------
api.version().then((i) => { if (!i) return; $('ver').textContent = `v${i.version}`; $('built').textContent = i.date ? `ثُبّتت ${i.date}` : ''; news($('news'), i.notes || 'لا توجد ملاحظات لهذه النسخة.'); });
api.onUpdate((d) => { $('ustatus').textContent = d.error || d.text || `جارٍ التنزيل ${Math.round(d.progress * 100)}%`; });
$('update').addEventListener('click', async () => {
  $('update').disabled = true; $('ustatus').textContent = 'جارٍ البحث…';
  const r = await api.update();
  $('ustatus').textContent = r?.error || r?.text || ''; $('update').disabled = false;
});

// ---------- ما تعلمه ----------
const KINDS = { skill: 'مهارات علّمتها له', alias: 'كلمات كان يسمعها خطأ', fact: 'ما يعرفه عنك', habit: 'جمل صار ينفذها فورًا' };
async function learned(remove) {
  const items = await api.learned(remove), box = $('learned');
  box.replaceChildren();
  if (!items?.length) { const p = document.createElement('p'); p.className = 'hint'; p.textContent = items ? 'لم يتعلم شيئًا بعد.' : 'تعذرت القراءة الآن.'; box.append(p); return; }
  for (const [kind, title] of Object.entries(KINDS)) {
    const mine = items.filter((x) => x.kind === kind);
    if (!mine.length) continue;
    const h = document.createElement('h3'); h.textContent = title; box.append(h);
    for (const x of mine) {
      const row = document.createElement('div'), p = document.createElement('p'), small = document.createElement('small'), b = document.createElement('button');
      row.className = 'row'; p.textContent = x.title; small.textContent = x.detail; p.append(small);
      b.type = 'button'; b.className = 'btn small'; b.textContent = 'امسح'; b.setAttribute('aria-label', `امسح ${x.title}`);
      b.addEventListener('click', () => { if (b.dataset.sure) learned({ kind: x.kind, id: x.id }); else { b.dataset.sure = '1'; b.textContent = 'متأكد؟'; setTimeout(() => { delete b.dataset.sure; b.textContent = 'امسح'; }, 4000); } });
      row.append(p, b); box.append(row);
    }
  }
}
document.querySelector('[data-go=mind]').addEventListener('click', () => learned());

// ---------- أزرار الأفعال ----------
$('hear').addEventListener('click', async () => { const b = $('hear'); b.disabled = true; b.textContent = 'لحظة…'; const ok = await api.preview($('VOICE_NAME').value); b.textContent = ok ? 'اسمعه' : 'تعذر'; b.disabled = false; });
$('unphone').addEventListener('click', async () => { await api.forgetPhone(); $('unphone').textContent = 'تم الفصل'; });
$('speed').addEventListener('click', () => api.speed());
$('clear').addEventListener('click', async () => {
  const b = $('clear');
  if (!b.dataset.sure) { b.dataset.sure = '1'; b.textContent = 'متأكد؟'; setTimeout(() => { delete b.dataset.sure; if (!b.disabled) b.textContent = 'مسح'; }, 4000); return; }
  b.disabled = true; const ok = await api.clearChat(); b.textContent = ok ? 'تم' : 'تعذر'; setTimeout(() => { b.disabled = false; b.textContent = 'مسح'; }, 2000);
});
const showVoice = (on) => { $('vstatus').textContent = on ? 'مسجلة. لا يستجيب إلا لصوتك.' : 'غير مسجلة. يستجيب لأي صوت.'; $('enroll').textContent = on ? 'سجّل من جديد' : 'سجّل صوتي'; $('forget').hidden = !on; };
api.voiceState().then(showVoice);
$('enroll').addEventListener('click', () => api.voice('enroll'));
$('forget').addEventListener('click', async () => { await api.voice('forget'); setTimeout(async () => showVoice(await api.voiceState()), 400); });
go('home');
