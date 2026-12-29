// نقطة البداية الثابتة: تطبّق التحديث المنتظر أو تتراجع عنه، ثم تشغّل البرنامج.
const { app, net } = require('electron');
const fs = require('fs');
const path = require('path');
const { Updater } = require('./updater');

if (process.env.JARVIS_USER_DATA) app.setPath('userData', process.env.JARVIS_USER_DATA);
if (!app.requestSingleInstanceLock()) app.quit();
else {
  let source = '';
  try { source = JSON.parse(fs.readFileSync(path.join(__dirname, 'update-source.json'), 'utf8')).url; } catch { /* نسخة تطوير */ }
  global.jarvisUpdater = new Updater({
    resources: path.dirname(__dirname), home: app.getPath('userData'),
    source: (process.env.JARVIS_UPDATE_URL || source).replace(/\/$/, ''), fetch: (url, o) => net.fetch(url, o),
  });
  try { global.jarvisUpdateResult = global.jarvisUpdater.applyPending(); } catch (e) { global.jarvisUpdateResult = { error: String(e) }; }
  try { require('./main'); } catch (e) {
    // النسخة الجديدة لا تبدأ أصلًا: نعيد التشغيل مرة، وعندها يتراجع applyPending
    if (global.jarvisUpdateResult?.updated) { app.relaunch(); app.exit(1); } else throw e;
  }
}
