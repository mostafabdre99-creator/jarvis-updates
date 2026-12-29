// قراءة ملف .env وكتابته. القيم المحفوظة لا تُرسل أبدًا إلى شاشة الإعدادات، بل نقول فقط إنها موجودة.
const fs = require('fs');
const path = require('path');

const FIELDS = {
  GROQ_API_KEY: { secret: true }, FISH_API_KEY: { secret: true }, FISH_VOICE_MODEL_ID: {},
  FISH_TTS_MODEL: { def: 's2.1-pro' }, USER_TITLE: { def: 'سيدي' }, DEFAULT_CITY: { def: 'Alexandria' },
  AUTO_LISTEN: { def: '0' },
};

function read(file) {
  const out = {};
  let text = '';
  try { text = fs.readFileSync(file, 'utf8'); } catch { /* أول تشغيل */ }
  for (const line of text.split(/\r?\n/)) {
    const m = /^\s*([A-Z_]+)\s*=\s*(.*?)\s*$/.exec(line);
    if (m) out[m[1]] = m[2].replace(/^"(.*)"$/, '$1');
  }
  for (const [k, f] of Object.entries(FIELDS)) if (!(k in out) && f.def) out[k] = f.def;
  return out;
}

const clean = (v) => String(v ?? '').replace(/[\r\n"\\]/g, '').trim().slice(0, 300);

function voiceId(v) { // يقبل رابط صفحة الصوت أو المعرّف وحده
  const m = /fish\.audio\/(?:[a-z-]+\/)?m\/([A-Za-z0-9_-]+)/.exec(v);
  return m ? m[1] : v;
}

function write(file, changes) {
  const env = read(file);
  for (const [k, f] of Object.entries(FIELDS)) {
    if (!(k in changes)) continue;
    let v = clean(changes[k]);
    if (k === 'FISH_VOICE_MODEL_ID') v = voiceId(v);
    if (f.secret && !v) continue; // خانة فارغة = أبقِ المفتاح المحفوظ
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

module.exports = { FIELDS, read, write, publicView };
