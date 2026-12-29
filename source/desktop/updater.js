// تحديث البرنامج من داخله: ينزّل الملفات المتغيرة فقط، ويتحقق من كل ملف، ويتراجع إن فشلت النسخة الجديدة.
//
// الترتيب: check ← download (إلى مجلد مؤقت) ← إعادة تشغيل ← applyPending في boot.js قبل تشغيل أي شيء.
// boot.js وهذا الملف لا يُحدَّثان من هنا، حتى يبقى طريق التراجع سليمًا دائمًا.
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');

const ROOTS = ['app/', 'server/', 'python/', 'models/'];
const PROTECTED = ['app/boot.js', 'app/updater.js', 'app/update-source.json'];
const HASH = /^[0-9a-f]{64}$/;

const sha256 = (buf) => crypto.createHash('sha256').update(buf).digest('hex');
const readJson = (file, fallback = null) => { try { return JSON.parse(fs.readFileSync(file, 'utf8')); } catch { return fallback; } };

function writeJson(file, value) { // كتابة ذرّية: لا يبقى ملف نصف مكتوب إن انقطع التيار
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(`${file}.tmp`, JSON.stringify(value));
  fs.renameSync(`${file}.tmp`, file);
}

function safePath(rel) {
  return typeof rel === 'string' && rel.length < 400 && /^[\w@+.,()\- /]+$/.test(rel) && ROOTS.some((r) => rel.startsWith(r))
    && !rel.split('/').some((p) => !p || p === '.' || p === '..');
}

function newer(a, b) {
  const x = String(a).split('.').map(Number), y = String(b).split('.').map(Number);
  for (let i = 0; i < 3; i++) if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) > (y[i] || 0);
  return false;
}

function validate(m) {
  if (!m || !/^\d+\.\d+\.\d+$/.test(m.version) || typeof m.files !== 'object' || !m.files) throw new Error('بيانات التحديث غير صالحة.');
  for (const [rel, f] of Object.entries(m.files)) {
    if (!safePath(rel) || !HASH.test(f?.sha256) || !Number.isSafeInteger(f.size) || f.size < 0) throw new Error('بيانات التحديث غير صالحة.');
  }
  return m;
}

class Updater {
  constructor({ resources, home, source, fetch }) {
    Object.assign(this, { resources, source, fetch });
    this.baselineFile = path.join(resources, 'installed.json');
    this.dir = path.join(home, 'update');
    this.stateFile = path.join(this.dir, 'state.json');
  }

  get installed() { return readJson(this.baselineFile, { version: '0.0.0', files: {} }); }
  file(rel) { return path.join(this.resources, ...rel.split('/')); }

  async get(url, ms, missing = 'لا توجد تحديثات منشورة بعد.') {
    let r;
    try { r = await this.fetch(url, { cache: 'no-store', signal: AbortSignal.timeout(ms) }); } catch { throw new Error('تعذر الاتصال بخادم التحديث. تحقق من الإنترنت.'); }
    if (r.status === 404) throw new Error(missing);
    if (!r.ok) throw new Error(`خادم التحديث لا يستجيب (${r.status}).`);
    return r;
  }

  async check() {
    if (!this.source) throw new Error('مكان التحديثات غير مضبوط.');
    const m = validate(await (await this.get(`${this.source}/manifest.json?t=${Date.now()}`, 15000)).json().catch(() => null));
    const now = this.installed;
    return { current: now.version, version: m.version, notes: String(m.notes || '').slice(0, 2000), available: newer(m.version, now.version), manifest: m };
  }

  plan(manifest) { // المتغير بين النسختين فقط؛ ما عدّله المستخدم ولم يتغير عندنا لا نلمسه
    const old = this.installed.files, write = [], remove = [];
    for (const [rel, f] of Object.entries(manifest.files)) {
      if (PROTECTED.includes(rel)) continue;
      if (old[rel]?.sha256 !== f.sha256) write.push({ rel, ...f });
    }
    for (const rel of Object.keys(old)) if (!manifest.files[rel] && safePath(rel) && !PROTECTED.includes(rel)) remove.push(rel);
    return { write, remove };
  }

  async download(manifest, onProgress = () => {}) {
    const { write, remove } = this.plan(validate(manifest));
    const stage = path.join(this.dir, 'stage');
    fs.mkdirSync(stage, { recursive: true });
    const wanted = new Map(write.map((f) => [f.sha256, f.size]));
    const total = [...wanted.values()].reduce((a, b) => a + b, 0) || 1;
    let done = 0;
    const queue = [...wanted];
    const worker = async () => {
      for (let item; (item = queue.shift());) {
        const [hash, size] = item, target = path.join(stage, hash);
        // تنزيل سابق مكتمل يُعاد استخدامه بعد التحقق منه
        if (!(fs.existsSync(target) && sha256(fs.readFileSync(target)) === hash)) {
          let ok = false;
          for (let attempt = 0; attempt < 3 && !ok; attempt++) {
            try {
              const buf = Buffer.from(await (await this.get(`${this.source}/files/${hash}`, 600000, 'التحديث لم يكتمل رفعه بعد. أعد المحاولة بعد دقائق.')).arrayBuffer());
              if (buf.length === size && sha256(buf) === hash) { fs.writeFileSync(target, buf); ok = true; }
            } catch (e) { if (attempt === 2) throw e; }
          }
          if (!ok) throw new Error('وصل ملف تالف. أعد المحاولة بعد دقائق.');
        }
        done += size;
        onProgress(done / total);
      }
    };
    await Promise.all(Array.from({ length: 4 }, worker));
    writeJson(this.stateFile, { phase: 'ready', manifest, write: write.map(({ rel, sha256: h }) => ({ rel, sha256: h })), remove });
  }

  // ---------- ما يلي يعمل في boot.js، قبل تشغيل المحرك والنافذة ----------
  applyPending() {
    const st = readJson(this.stateFile);
    if (!st) return null;
    if (st.phase === 'trial') { // بدأت النسخة الجديدة من قبل ولم تصل إلى العمل
      this.rollback(st);
      return { rolledBack: st.manifest.version };
    }
    if (st.phase === 'applying') { this.rollback(st); return { rolledBack: st.manifest.version }; }
    if (st.phase !== 'ready') return null;

    const backup = path.join(this.dir, 'backup');
    fs.rmSync(backup, { recursive: true, force: true });
    fs.mkdirSync(backup, { recursive: true });
    const old = this.installed;
    const touched = [...new Set([...st.write.map((f) => f.rel), ...st.remove])].filter((r) => safePath(r) && !PROTECTED.includes(r));
    const saved = touched.filter((rel) => fs.existsSync(this.file(rel)));
    saved.forEach((rel, i) => fs.copyFileSync(this.file(rel), path.join(backup, String(i))));
    const next = { ...st, phase: 'applying', saved, added: touched.filter((r) => !saved.includes(r)), previous: old };
    writeJson(this.stateFile, next);
    try {
      for (const f of st.write) {
        if (!touched.includes(f.rel)) continue;
        const buf = fs.readFileSync(path.join(this.dir, 'stage', f.sha256));
        if (sha256(buf) !== f.sha256) throw new Error('stage');
        const target = this.file(f.rel);
        // ملف عدّله المستخدم وتغيّر عندنا أيضًا: نحفظ نسخته بجانبه
        if (saved.includes(f.rel) && old.files[f.rel] && /^server\/(config|tools|prompts|frontend\/layout)/.test(f.rel)
          && sha256(fs.readFileSync(target)) !== old.files[f.rel].sha256) fs.copyFileSync(target, `${target}.mine`);
        this.put(target, buf);
      }
      for (const rel of st.remove) if (touched.includes(rel)) this.retry(() => fs.rmSync(this.file(rel), { force: true }));
      writeJson(this.baselineFile, st.manifest);
      writeJson(this.stateFile, { ...next, phase: 'trial' });
      return { updated: st.manifest.version };
    } catch {
      this.rollback(next);
      return { rolledBack: st.manifest.version };
    }
  }

  retry(fn) { // قد يبقى الملف مقفلًا لحظات بعد إغلاق النسخة السابقة
    for (let i = 0; ; i++) {
      try { return fn(); } catch (e) { if (i >= 20) throw e; Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 250); }
    }
  }

  put(target, buf) {
    fs.mkdirSync(path.dirname(target), { recursive: true });
    this.retry(() => { fs.writeFileSync(`${target}.new`, buf); fs.renameSync(`${target}.new`, target); });
  }

  rollback(st) {
    const backup = path.join(this.dir, 'backup');
    (st.saved || []).forEach((rel, i) => this.put(this.file(rel), fs.readFileSync(path.join(backup, String(i)))));
    for (const rel of st.added || []) this.retry(() => fs.rmSync(this.file(rel), { force: true }));
    if (st.previous) writeJson(this.baselineFile, st.previous);
    writeJson(this.stateFile, { phase: 'failed', version: st.manifest.version });
  }

  confirm() { // وصلت النسخة إلى العمل: ننظف
    const st = readJson(this.stateFile);
    if (st?.phase !== 'trial') return;
    fs.rmSync(this.stateFile, { force: true });
    for (const d of ['stage', 'backup']) fs.rmSync(path.join(this.dir, d), { recursive: true, force: true });
  }
}

module.exports = { Updater, safePath, newer, sha256 };
