// قراءة ملف .env وكتابته. القيم المحفوظة لا تُرسل أبدًا إلى شاشة الإعدادات، بل نقول فقط إنها موجودة.
const fs = require('fs');
const path = require('path');

const FIELDS = {
  GROQ_API_KEY: { secret: true }, GEMINI_API_KEY: { secret: true }, NVIDIA_API_KEY: { secret: true },
  CUSTOM_BASE_URL: {}, CUSTOM_API_KEY: { secret: true }, CUSTOM_MODEL: {}, VOICE_NAME: { def: 'M5' }, VOICE_SPEED: { def: 'normal' }, VOICE_SOURCE: { def: 'local' }, PILL: { def: '1' },
  // ما يلي يخص النافذة وحدها، فلا يعيد تشغيل المحرك
  PILL_OPACITY: { def: '100', shell: true }, PILL_SCALE: { def: '100', shell: true }, VOICE_VOLUME: { def: '100', shell: true }, AUTOSTART: { def: '0', shell: true },
  TRAY: { def: '0', shell: true }, PERF: { def: 'balanced', shell: true }, CALM: { def: '0', shell: true },
  GOOGLE_CALENDAR_ICS: { secret: true }, GMAIL_ADDRESS: {}, GMAIL_APP_PASSWORD: { secret: true }, TELEGRAM_BOT_TOKEN: { secret: true },
  USER_TITLE: { def: 'سيدي' }, DEFAULT_CITY: { def: 'Alexandria' },
  AUTO_LISTEN: { def: '1' }, CHAT_MODE: { def: '0' }, WAKE_SENSITIVITY: { def: 'normal' }, VOICE_LOCK: { def: 'normal' }, BRIEF_TIME: {},
};

const GONE = ['FISH_API_KEY', 'FISH_VOICE_MODEL_ID', 'FISH_TTS_MODEL', 'BACKUP_VOICE', 'FLOATING', 'VOICE_GENDER', 'SPEECH_LANGUAGE'];

function read(file) {
  const out = {};
  let text = '';
  try { text = fs.readFileSync(file, 'utf8'); } catch { /* أول تشغيل */ }
  for (const line of text.split(/\r?\n/)) {
    const m = /^\s*([A-Z_]+)\s*=\s*(.*?)\s*$/.exec(line);
    if (m) out[m[1]] = m[2].replace(/^"(.*)"$/, '$1');
  }
  // الإصدار 1.2: السماع دائم، لأن الاسم صار يُكتشف على الجهاز. مرة واحدة فقط
  if (text && !out.SETTINGS_VERSION) delete out.AUTO_LISTEN;
  for (const k of GONE) delete out[k]; // 1.8: لم يعد Fish مستخدمًا، فلا نبقي مفتاحه على الجهاز
  if (text && !(Number(out.SETTINGS_VERSION) >= 4)) delete out.VOICE_SOURCE; // 1.9.1: صوت واحد ثابت من الجهاز
  out.SETTINGS_VERSION = '4';
  for (const [k, f] of Object.entries(FIELDS)) if (!(k in out) && f.def) out[k] = f.def;
  return out;
}

const clean = (v) => String(v ?? '').replace(/[\r\n"\\]/g, '').trim().slice(0, 300);

function write(file, changes) {
  const env = read(file);
  for (const [k, f] of Object.entries(FIELDS)) {
    if (!(k in changes)) continue;
    let v = clean(changes[k]);
    if (f.secret && !v) continue; // خانة فارغة = أبقِ المفتاح المحفوظ
    if (v === '-') v = '';
    env[k] = v || f.def || '';
  }
  fs.mkdirSync(path.dirname(file), { recursive: true });
  const body = Object.entries(env).map(([k, v]) => `${k}=${v ? `"${v}"` : ''}`).join('\n');
  fs.writeFileSync(file, `${body}\n`, { encoding: 'utf8', mode: 0o600 });
  return env;
}

function publicView(file) {
  const env = read(file), out = {};
  for (const [k, f] of Object.entries(FIELDS)) out[k] = f.secret ? Boolean(env[k]) : env[k] || '';
  return out;
}

// يثبّت الإعدادات المحدَّثة في الملف، لأن المحرك يقرؤه مباشرة
function migrate(file) {
  if (fs.existsSync(file) && !/SETTINGS_VERSION="4"/.test(fs.readFileSync(file, 'utf8'))) write(file, {});
}

const PERSONAL = ['USER_TITLE', 'DEFAULT_CITY'];
const defaults = () => Object.fromEntries(Object.entries(FIELDS).filter(([k, f]) => f.def && !PERSONAL.includes(k)).map(([k, f]) => [k, f.def]));
// هل تغيّر ما يقرؤه المحرك؟
const engineChanged = (a, b) => Object.entries(FIELDS).some(([k, f]) => !f.shell && !['PILL', 'AUTO_LISTEN'].includes(k) && (a[k] || '') !== (b[k] || ''));

module.exports = { defaults, engineChanged, migrate, FIELDS, read, write, publicView };
