const $ = (id) => document.getElementById(id);
const TEXT = ['GROQ_API_KEY', 'FISH_API_KEY', 'FISH_VOICE_MODEL_ID', 'FISH_TTS_MODEL', 'USER_TITLE', 'DEFAULT_CITY', 'WAKE_SENSITIVITY', 'VOICE_LOCK', 'BRIEF_TIME', 'SPEECH_LANGUAGE'];

window.jarvis.get().then((v) => {
  for (const id of TEXT) {
    if (typeof v[id] === 'boolean') { if (v[id]) $(id).placeholder = 'محفوظ. اتركه فارغًا للإبقاء عليه'; continue; }
    if (id === 'FISH_TTS_MODEL' && ![...$(id).options].some((o) => o.value === v[id])) $(id).add(new Option(v[id], v[id]));
    $(id).value = v[id];
  }
  for (const id of ['AUTO_LISTEN', 'CHAT_MODE']) $(id).checked = v[id] === '1';
  const saved = v.GROQ_API_KEY && v.FISH_API_KEY;
  $('keys').open = !saved; $('kstate').textContent = saved ? '(محفوظة)' : '';
  const missing = [['GROQ_API_KEY', 'مفتاح Groq'], ['FISH_API_KEY', 'مفتاح Fish Audio'], ['FISH_VOICE_MODEL_ID', 'الصوت']];

  $('form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const empty = missing.find(([id]) => !v[id] && !$(id).value.trim());
    if (empty && !$('msg').dataset.warned) {
      $('msg').textContent = `${empty[1]} غير موجود. اضغط حفظ مرة أخرى للمتابعة بدونه.`;
      $('msg').dataset.warned = '1'; $('keys').open = true; $(empty[0]).focus();
      return;
    }
    $('save').disabled = true; $('msg').textContent = 'جارٍ التشغيل…';
    const values = Object.fromEntries(TEXT.map((id) => [id, $(id).value]));
    for (const id of ['AUTO_LISTEN', 'CHAT_MODE']) values[id] = $(id).checked ? '1' : '0';
    await window.jarvis.save(values);
  });
});

// ---------- زر التحديث ----------
const show = (d) => {
  if (!d) return;
  $('ustatus').textContent = d.error || d.text || `جارٍ التنزيل ${Math.round(d.progress * 100)}%`;
  $('update').disabled = !d.error && !d.idle;
};
window.jarvis.version().then((v) => { $('ustatus').textContent = `النسخة ${v}`; });
window.jarvis.onUpdate(show);
$('update').addEventListener('click', async () => {
  show({ text: 'جارٍ البحث عن تحديث…' });
  const r = await window.jarvis.update();
  show(r && r.text?.startsWith('عندك') ? { ...r, idle: true } : r);
});

// ---------- بصمة الصوت ----------
const showVoice = (on) => {
  $('vstatus').textContent = on ? 'مسجلة. لا يستجيب إلا لصوتك.' : 'غير مسجلة. يستجيب لأي صوت.';
  $('enroll').textContent = on ? 'سجّل من جديد' : 'سجّل صوتي'; $('forget').hidden = !on;
};
window.jarvis.voiceState().then(showVoice);
$('enroll').addEventListener('click', () => window.jarvis.voice('enroll'));
$('forget').addEventListener('click', async () => {
  await window.jarvis.voice('forget');
  setTimeout(async () => showVoice(await window.jarvis.voiceState()), 400);
});
