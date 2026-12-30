import { Stage } from './stage.js';
import { Effects } from './effects.js';
import { Audio } from './audio.js';
import { Socket } from './socket.js';
import { Camera } from './camera.js';
import { calibrate } from './calibrate.js';

const $ = (id) => document.getElementById(id);
const query = new URLSearchParams(location.search);
const layout = await (await fetch('layout.json')).json();
const img = $('base');
img.src = layout.image;
await img.decode();

const stage = new Stage($('stage'), img, layout);
const audio = new Audio();
const effects = new Effects(stage, $('cut'), $('fx'), audio);
document.body.style.background = effects.edge;
document.documentElement.style.setProperty('--ink', effects.color.join(' '));
stage.place($('transcript'), layout.text.transcript); stage.place($('response'), layout.text.response);
stage.place($('input'), layout.zones.input); stage.place($('z-orb'), layout.zones.orb);
stage.place($('z-mic'), layout.zones.mic); stage.place($('z-voice'), layout.zones.voice);
stage.fit();

if (query.has('static')) document.body.classList.add('static'); // اختبار القبول: الصورة وحدها
else {
  document.body.classList.add('boot');
  effects.start();
  if (query.has('calibrate')) calibrate(stage, effects); else assistant();
}

function assistant() {
  const transcript = $('transcript'), response = $('response'), input = $('input'), toast = $('toast'), dialog = $('confirm');
  let state = 'idle', fresh = true, confirmId = null, toastTimer = 0, wantMic = false;
  const HINT = query.has('listen') ? 'قل: جارفيس' : 'انقر على الدائرة أو اضغط Ctrl+Space، ثم قل: جارفيس';

  const notice = (text, ms = 7000) => {
    toast.textContent = text.replaceAll('.env', '\u2066.env\u2069'); toast.hidden = false; clearTimeout(toastTimer);
    if (ms) toastTimer = setTimeout(() => { toast.hidden = true; }, ms);
  };
  const setState = (s) => { state = s; effects.setState(s); };
  // الحبّاية أعلى الشاشة (داخل البرنامج فقط): نفس الأحداث، ومستوى الصوت الحقيقي
  const hud = (type, data = {}) => window.jarvisShell?.hud({ type, ...data });
  if (window.jarvisShell) setInterval(() => {
    if (state === 'listening') hud('level', { value: audio.inputLevel() }); else if (state === 'speaking') hud('level', { value: audio.outputLevel() });
  }, 40);
  const issues = [];

  const handlers = {
    hello: (m) => { audio.rate = m.sample_rate; issues.length = 0; },
    state: (m) => { setState(m.state); hud('state', { state: m.state, quiet: m.quiet === true }); },
    transcript: (m) => { hud('heard', { text: m.text }); transcript.textContent = m.text; response.textContent = ''; fresh = false; },
    response_start: () => { transcript.textContent = ''; response.textContent = ''; fresh = false; },
    response_delta: (m) => { hud('said', { text: m.text }); if (fresh) { response.textContent = ''; fresh = false; } response.append(m.text); response.scrollTop = response.scrollHeight; },
    tool_call: () => { if (response.textContent) response.append(' '); },
    list: (m) => {
      const ol = document.createElement('ol');
      m.items.forEach((x) => {
        const li = document.createElement('li'), b = document.createElement('button');
        b.type = 'button'; b.textContent = x.where ? `${x.name}  (${x.where})` : x.name; b.dir = 'auto';
        b.onclick = () => { audio.unlock(); socket.send('pick', { number: x.number }); };
        li.append(b); ol.append(li);
      });
      response.append(ol);
    },
    tool_result: () => {},
    step: (m) => { hud('step', { text: m.text }); transcript.textContent = m.text; },
    camera: async (m) => {
      try { await camera.setLive(m.on); } catch { notice('لم أستطع فتح الكاميرا. تأكد أنها موصلة وغير مستخدمة في برنامج آخر.'); }
    },
    camera_shot: async () => {
      let data = '';
      try { data = await camera.shot(); } catch { /* الخادم يشرح السبب */ }
      socket.send('camera_frame', { data });
    },
    report: (m) => {
      const ul = document.createElement('ul');
      m.rows.forEach((x) => {
        const li = document.createElement('li');
        li.textContent = `${x.kind}: ${x.seconds === null ? 'لم يرد' : `${x.seconds} ث`}  (\u2066${x.name}\u2069)`; ul.append(li);
      });
      response.textContent = ''; response.append(ul); fresh = false;
    },
    enroll: (m) => {
      transcript.textContent = m.note || `بصمة الصوت: ${m.step} من ${m.total}`;
      response.textContent = `قل: «${m.text}»`; fresh = true;
      if (m.step > 1 && !m.note) audio.chime();
    },
    enroll_done: () => { transcript.textContent = 'اكتملت بصمة الصوت'; response.textContent = ''; fresh = false; },
    wake: (m) => m.sound && audio.chime(),
    response_end: () => { fresh = true; },
    audio_chunk: (m) => audio.play(m.stream, m.data),
    audio_end: (m) => audio.end(m.stream),
    stop_audio: (m) => audio.stop(m.stream),
    metrics: (m) => console.info('latency', m),
    error: (m) => notice(m.message),
    notice: (m) => { issues.push(m.message); notice(issues.join('\n'), 12000); },
    confirmation_request: (m) => { hud('ask', { text: m.message });
      confirmId = m.id; $('confirm-text').textContent = m.message;
      if (!dialog.open) dialog.showModal();
      $('no').focus();
    },
    confirmation_closed: (m) => { hud('answered'); if (m.id === confirmId) { confirmId = null; dialog.close(); } },
  };

  const socket = new Socket((m) => handlers[m.type]?.(m), (status) => {
    if (status === 'open') { toast.hidden = true; audio.stopped = 0; audio.stream = 0; socket_ready(); return; }
    audio.stop(); audio.stopped = 0; setState('idle'); confirmId = null; if (dialog.open) dialog.close();
    notice(status === 'replaced' ? 'المساعد مفتوح في نافذة أخرى. أعد تحميل هذه الصفحة لاستخدامه هنا.' : 'انقطع الاتصال بالخادم. أعيد المحاولة تلقائيًا…', 0);
    if (status === 'replaced') micOff();
  });
  function socket_ready() { socket.send('voice', { enabled: effects.voice }); socket.send('mic', { enabled: !!audio.mic }); }

  audio.onFrame = (b) => socket.audio(b);
  audio.onDone = (stream) => socket.send('playback_done', { stream });
  audio.onLost = () => { micOff(); notice('انفصل الميكروفون.'); };

  function micOff() {
    audio.stopMic(); wantMic = false; effects.mic = false;
    $('z-mic').setAttribute('aria-pressed', 'false'); $('z-mic').setAttribute('aria-label', 'تشغيل الميكروفون');
    socket.send('mic', { enabled: false });
  }
  async function micOn() {
    if (audio.mic) return true;
    if (wantMic) return false; // طلب الإذن ما زال مفتوحًا
    wantMic = true;
    try { await audio.startMic(); } catch (e) {
      wantMic = false;
      notice(e.name === 'NotAllowedError' ? 'لم يُسمح باستخدام الميكروفون. اسمح به من إعدادات الموقع في المتصفح.' : 'لم أجد ميكروفونًا يعمل.');
      return false;
    }
    effects.mic = true;
    $('z-mic').setAttribute('aria-pressed', 'true'); $('z-mic').setAttribute('aria-label', 'إيقاف الميكروفون');
    socket.send('mic', { enabled: true });
    if (response.textContent === HINT) response.textContent = 'قل: جارفيس';
    return true;
  }

  const camera = new Camera($('cam'), () => state === 'speaking' || state === 'thinking', stopAll, () => notice('انفصلت الكاميرا.'));
  function stopAll() { audio.stop(); socket.send('stop'); }
  async function activate() {
    if (state === 'speaking' || state === 'thinking') return stopAll();
    audio.stop();
    if (await micOn()) socket.send('activate');
  }

  $('z-orb').onclick = activate;
  $('z-mic').onclick = async () => { if (audio.mic) micOff(); else if (await micOn()) socket.send('activate'); };
  $('z-voice').onclick = () => {
    effects.voice = !effects.voice; $('z-voice').setAttribute('aria-pressed', effects.voice);
    if (!effects.voice) audio.stop();
    socket.send('voice', { enabled: effects.voice });
  };
  $('yes').onclick = () => socket.send('confirmation_response', { id: confirmId, approved: true });
  $('no').onclick = () => socket.send('confirmation_response', { id: confirmId, approved: false });
  dialog.addEventListener('cancel', (e) => { e.preventDefault(); $('no').click(); });

  input.addEventListener('input', () => { effects.typing = input.value !== ''; });
  input.addEventListener('keydown', async (e) => {
    if (e.key !== 'Enter' || e.isComposing || !input.value.trim()) return;
    await audio.unlock();
    audio.stop();
    if (socket.send('text', { text: input.value.trim() })) { input.value = ''; effects.typing = false; }
  });
  addEventListener('keydown', (e) => {
    if (e.code === 'Space' && e.ctrlKey) { e.preventDefault(); activate(); }
    if (e.key === 'Escape' && !dialog.open) stopAll();
  });

  response.textContent = HINT;
  // داخل البرنامج المثبَّت: الصوت مسموح دون نقرة، والاستماع يبدأ وحده إن اختاره المستخدم
  window.jarvisActivate = activate;
  window.jarvisVoice = async (action) => {
    if (action === 'forget') socket.send('forget_voice');
    else if (await micOn()) socket.send('enroll');
  };
  window.jarvisAnswer = (yes) => { if (confirmId) $(yes ? 'yes' : 'no').click(); };
  // من شاشة الإعدادات
  window.jarvisPrefs = (p) => { audio.setVolume(p.volume); effects.saver = p.saver; effects.reduced = p.calm ? { matches: true } : matchMedia('(prefers-reduced-motion: reduce)'); };
  window.jarvisVolume = async (level) => { const r = await fetch('/api/volume', { method: 'POST', body: JSON.stringify({ level }) }); return r.ok ? (await r.json()).level : null; };
  window.jarvisPreview = async (name) => { const r = await fetch('/api/preview', { method: 'POST', body: JSON.stringify({ name }) }); if (r.ok) audio.sample((await r.json()).pcm); return r.ok; };
  window.jarvisLearned = async (remove) => { const r = await fetch('/api/learned', { method: 'POST', body: JSON.stringify({ remove }) }); return r.ok ? (await r.json()).items : null; };
  window.jarvisClear = async () => (await fetch('/api/clear', { method: 'POST' })).ok;
  window.jarvisForgetPhone = () => socket.send('forget_phone');
  window.jarvisSpeed = () => socket.send('speedtest');
  if (query.has('app')) audio.unlock();
  if (query.has('listen')) micOn();
}
