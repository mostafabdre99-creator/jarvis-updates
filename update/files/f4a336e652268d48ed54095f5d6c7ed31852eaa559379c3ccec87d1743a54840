// برنامج سطح المكتب: يشغّل خادم المساعد في الخلفية ويعرض واجهته في نافذة مستقلة.
const { app, BrowserWindow, Menu, Tray, dialog, globalShortcut, ipcMain, nativeTheme, net: web, screen, session, shell } = require('electron');
const { spawn } = require('child_process');
const fs = require('fs');
const net = require('net');
const path = require('path');
const env = require('./env');

const updater = global.jarvisUpdater; // من boot.js
const HOME = app.getPath('userData');
const ENV_FILE = path.join(HOME, '.env');
const LOG_FILE = path.join(HOME, 'jarvis.log');
const SERVER = process.env.JARVIS_SERVER || path.join(process.resourcesPath, 'server');
const PYTHON = process.env.JARVIS_PYTHON || path.join(process.resourcesPath, 'python', 'python.exe');
const ICON = path.join(__dirname, 'icon.png');
const SHORTCUT = 'Control+Alt+J';

// نسخة حُدِّثت للتو ولم تعمل: إعادة التشغيل تجعل boot.js يتراجع عنها
let confirmed = false;
function revertTrial() {
  if (confirmed || quitting || !global.jarvisUpdateResult?.updated) return false;
  quitting = true;
  app.relaunch();
  app.quit();
  return true;
}

let win, float, settings, tray, server, port, quitting = false, crashes = 0;
const origin = () => `http://127.0.0.1:${port}`;

const freePort = () => new Promise((ok, fail) => {
  const s = net.createServer();
  s.once('error', fail);
  s.listen(0, '127.0.0.1', () => { const p = s.address().port; s.close(() => ok(p)); });
});

function startServer() {
  const vars = { ...process.env, JARVIS_HOME: HOME, HOST: '127.0.0.1', PORT: String(port), PYTHONUTF8: '1', PYTHONDONTWRITEBYTECODE: '1' };
  // ما كتبه المستخدم في الإعدادات هو المرجع، لا متغيرات قديمة على الجهاز
  for (const k of [...Object.keys(env.FIELDS), 'GROQ_LLM_MODEL', 'GROQ_STT_MODEL', 'PYTHONHOME', 'PYTHONPATH']) delete vars[k];
  const log = fs.createWriteStream(LOG_FILE, { flags: crashes ? 'a' : 'w' });
  log.on('error', () => {});
  const child = spawn(PYTHON, ['run.py', '--desktop'], { cwd: SERVER, env: vars, stdio: ['ignore', 'pipe', 'pipe'], windowsHide: true });
  child.stdout.pipe(log, { end: false }); child.stderr.pipe(log, { end: false });
  child.on('close', () => log.end());
  server = child;
  child.on('error', () => {});
  child.on('exit', () => {
    if (server !== child || quitting) return;
    server = null;
    if (++crashes <= 3) setTimeout(startServer, 600 * crashes);
    else if (!revertTrial()) dialog.showErrorBox('Jarvis', `توقف محرك المساعد أكثر من مرة. التفاصيل في:\n${LOG_FILE}`);
  });
}

function stopServer() {
  const child = server;
  server = null;
  if (!child || child.exitCode !== null) return Promise.resolve();
  return new Promise((ok) => { child.once('exit', ok); child.kill(); setTimeout(ok, 3000); });
}

async function serverReady() {
  for (let i = 0; i < 240 && !quitting; i++) {
    try { if ((await web.fetch(origin(), { signal: AbortSignal.timeout(1500) })).ok) return true; } catch { /* لم يبدأ بعد */ }
    await new Promise((r) => setTimeout(r, 250));
  }
  return false;
}

function harden(w) { // لا تنقّل خارج واجهتنا ولا نوافذ جديدة
  w.webContents.setWindowOpenHandler(({ url }) => {
    if (/^https:\/\/(console\.groq\.com|fish\.audio|aistudio\.google\.com|build\.nvidia\.com|myaccount\.google\.com|calendar\.google\.com|t\.me)\//.test(url)) shell.openExternal(url);
    return { action: 'deny' };
  });
  w.webContents.on('will-navigate', (e) => e.preventDefault());
}

async function loadMain() {
  if (!(await serverReady())) {
    if (quitting || revertTrial()) return false;
    dialog.showErrorBox('Jarvis', `لم يبدأ محرك المساعد. التفاصيل في:\n${LOG_FILE}`);
    return false;
  }
  const listen = env.read(ENV_FILE).AUTO_LISTEN === '1' ? '&listen=1' : '';
  await win?.loadURL(`${origin()}/?app=1${listen}`);
  return true;
}

function createWindow() {
  const area = screen.getPrimaryDisplay().workAreaSize;
  const width = Math.round(Math.min(1344, area.width * 0.9, (area.height * 0.9 * 2752) / 1536));
  win = new BrowserWindow({
    width, height: Math.round((width * 1536) / 2752), useContentSize: true, minWidth: 640, minHeight: 400,
    title: 'Jarvis', icon: ICON, backgroundColor: '#0b0f18', autoHideMenuBar: true, show: false,
    webPreferences: { spellcheck: false, sandbox: true, contextIsolation: true, nodeIntegration: false, autoplayPolicy: 'no-user-gesture-required', backgroundThrottling: false },
  });
  harden(win);
  win.once('ready-to-show', () => win?.show());
  win.loadURL('about:blank'); // نافذة داكنة فورًا، ثم الواجهة عند جاهزية المحرك
  win.webContents.on('context-menu', (_e, p) => { if (!p.isEditable) menu().popup({ window: win }); });
  win.on('closed', () => { win = null; app.quit(); });
  win.on('page-title-updated', (e, title) => { // الواجهة تضع حالتها في العنوان
    e.preventDefault();
    const s = /^J\.A\.R\.V\.I\.S\. (idle|listening|thinking|speaking|error)$/.exec(title)?.[1];
    if (s) float?.webContents.executeJavaScript(`window.setState?.('${s}')`).catch(() => {});
  });
  win.on('minimize', showFloat);
  win.on('restore', hideFloat); win.on('show', hideFloat); win.on('focus', hideFloat);
}

// ---------- الأيقونة العائمة: تظهر فقط حين تُصغَّر النافذة ----------
const PLACE_FILE = path.join(HOME, 'float.json');
function floatPlace(size) {
  let at;
  try { at = JSON.parse(fs.readFileSync(PLACE_FILE, 'utf8')); } catch { /* أول مرة */ }
  const area = (at ? screen.getDisplayNearestPoint(at) : screen.getPrimaryDisplay()).workArea;
  at ||= { x: area.x + area.width - size - 24, y: area.y + area.height - size - 24 };
  return { x: Math.min(Math.max(at.x, area.x), area.x + area.width - size), y: Math.min(Math.max(at.y, area.y), area.y + area.height - size) };
}

function showFloat() {
  if (float || quitting || env.read(ENV_FILE).FLOATING !== '1') return;
  const size = 84;
  float = new BrowserWindow({
    width: size, height: size, ...floatPlace(size), frame: false, transparent: true, resizable: false, maximizable: false, minimizable: false, fullscreenable: false,
    alwaysOnTop: true, skipTaskbar: true, focusable: false, hasShadow: false, show: false, title: 'Jarvis',
    webPreferences: { sandbox: true, contextIsolation: true, nodeIntegration: false, backgroundThrottling: false },
  });
  const mine = float;
  mine.setAlwaysOnTop(true, 'floating');
  harden(mine);
  mine.webContents.on('did-navigate-in-page', (_e, url) => {
    if (url.includes('#activate')) win?.webContents.executeJavaScript('window.jarvisActivate?.()', true).catch(() => {});
  });
  mine.webContents.on('context-menu', () => Menu.buildFromTemplate([
    { label: 'افتح جارفيس', click: () => { win?.restore(); win?.focus(); } },
    { label: 'أخفِ الأيقونة', click: hideFloat },
    { label: 'خروج', click: () => app.quit() }]).popup({ window: mine }));
  mine.on('moved', () => { const [x, y] = mine.getPosition(); fs.writeFile(PLACE_FILE, JSON.stringify({ x, y }), () => {}); });
  mine.on('closed', () => { if (float === mine) float = null; });
  mine.loadURL(`${origin()}/float.html`).then(() => { if (!mine.isDestroyed()) mine.showInactive(); }).catch(() => hideFloat());
}

function hideFloat() { const f = float; float = null; if (f && !f.isDestroyed()) f.destroy(); }

function openSettings() {
  if (settings) { settings.focus(); return; }
  settings = new BrowserWindow({
    width: 620, height: 740, useContentSize: true, resizable: false, minimizable: false, maximizable: false,
    title: 'إعدادات Jarvis', icon: ICON, backgroundColor: '#12151e', autoHideMenuBar: true, parent: win || undefined,
    webPreferences: { spellcheck: false, sandbox: true, contextIsolation: true, nodeIntegration: false, preload: path.join(__dirname, 'preload.js') },
  });
  settings.removeMenu();
  harden(settings);
  settings.loadFile(path.join(__dirname, 'settings.html'));
  settings.on('closed', () => { settings = null; });
}

function activate() {
  if (!win) return;
  if (win.isMinimized()) win.restore();
  win.show(); win.focus();
  win.webContents.executeJavaScript('window.jarvisActivate?.()', true).catch(() => {});
}

// ---------- التحديث ----------
let updating = false;
const tell = (data) => settings?.webContents.send('update:status', data);

async function installUpdate(found) {
  if (updating) return;
  updating = true;
  try {
    await updater.download(found.manifest, (p) => { win?.setProgressBar(p); tell({ progress: p }); });
    tell({ text: 'اكتمل التنزيل. جارٍ إعادة التشغيل…' });
    await stopServer();
    app.relaunch();
    app.quit();
  } catch (e) {
    updating = false;
    win?.setProgressBar(-1);
    tell({ error: e.message });
    if (!settings) dialog.showErrorBox('Jarvis', e.message);
  }
}

async function offerUpdate() { // فحص هادئ عند التشغيل: لا رسالة إن لم يوجد جديد أو انقطع الإنترنت
  let found;
  try { found = await updater.check(); } catch { return; }
  if (!found.available || !win) return;
  const { response } = await dialog.showMessageBox(win, {
    type: 'info', title: 'Jarvis', message: `تحديث جديد متاح: ${found.version}`, detail: found.notes,
    buttons: ['حدّث الآن', 'لاحقًا'], defaultId: 0, cancelId: 1, noLink: true,
  });
  if (response === 0) installUpdate(found);
}

function updateResult() {
  const r = global.jarvisUpdateResult;
  if (r?.updated) dialog.showMessageBox(win, { type: 'info', title: 'Jarvis', message: `تم التحديث إلى ${r.updated}`, buttons: ['حسنًا'] });
  else if (r?.rolledBack) dialog.showMessageBox(win, { type: 'warning', title: 'Jarvis', message: `لم تعمل النسخة ${r.rolledBack}، فرجعت إلى النسخة السابقة.`, buttons: ['حسنًا'] });
  return Boolean(r?.updated || r?.rolledBack);
}

const menu = () => Menu.buildFromTemplate([
  { label: 'استمع الآن', accelerator: SHORTCUT, registerAccelerator: false, click: activate },
  { label: 'ملء الشاشة', accelerator: 'F11', registerAccelerator: false, click: () => win?.setFullScreen(!win.isFullScreen()) },
  { type: 'separator' },
  { label: 'الإعدادات والمفاتيح…', accelerator: 'Control+,', registerAccelerator: false, click: openSettings },
  { label: 'تحديث البرنامج…', click: () => openSettings() },
  { label: 'معايرة مواضع الصورة', click: () => win?.loadURL(`${origin()}/?calibrate=1`) },
  { label: 'إعادة تحميل الواجهة', click: loadMain },
  { label: 'فتح ملف السجل', click: () => shell.openPath(LOG_FILE) },
  { type: 'separator' },
  { label: 'خروج', click: () => app.quit() },
]);

function fromSettings(e) { return settings && e.sender === settings.webContents; }
ipcMain.handle('settings:get', (e) => (fromSettings(e) ? env.publicView(ENV_FILE) : null));
ipcMain.handle('settings:save', async (e, values) => {
  if (!fromSettings(e) || !values || typeof values !== 'object') return false;
  env.write(ENV_FILE, values);
  await stopServer();
  crashes = 0;
  startServer();
  settings?.close();
  await loadMain();
  return true;
});

const PRINT_FILE = path.join(HOME, 'data', 'voiceprint.npy');
ipcMain.handle('voice:state', (e) => (fromSettings(e) ? fs.existsSync(PRINT_FILE) : null));
ipcMain.handle('voice:run', async (e, action) => {
  if (!fromSettings(e) || !win || !['enroll', 'forget'].includes(action)) return false;
  await win.webContents.executeJavaScript(`window.jarvisVoice?.('${action}')`, true).catch(() => {});
  if (action === 'enroll') { settings?.close(); win?.focus(); }
  return true;
});

ipcMain.handle('phone:forget', async (e) => {
  if (!fromSettings(e) || !win) return false;
  await win.webContents.executeJavaScript('window.jarvisForgetPhone?.()', true).catch(() => {});
  return true;
});

ipcMain.handle('speed:run', async (e) => {
  if (!fromSettings(e) || !win) return false;
  settings?.close(); win.focus();
  await win.webContents.executeJavaScript('window.jarvisSpeed?.()', true).catch(() => {});
  return true;
});

ipcMain.handle('update:info', (e) => (fromSettings(e) ? updater.installed.version : null));
ipcMain.handle('update:run', async (e) => {
  if (!fromSettings(e) || updating) return null;
  try {
    const found = await updater.check();
    if (!found.available) return { text: `عندك أحدث نسخة (${found.current}).` };
    installUpdate(found);
    return { text: `جارٍ تنزيل النسخة ${found.version}…` };
  } catch (err) { return { error: err.message }; }
});

{
  app.on('second-instance', () => { if (win) { if (win.isMinimized()) win.restore(); win.show(); win.focus(); } });
  app.on('window-all-closed', () => app.quit());
  app.on('before-quit', () => { quitting = true; globalShortcut.unregisterAll(); server?.kill(); });

  app.whenReady().then(async () => {
    nativeTheme.themeSource = 'dark';
    app.setAppUserModelId('local.jarvis.assistant');
    fs.mkdirSync(HOME, { recursive: true });
    env.migrate(ENV_FILE);
    port = await freePort();
    // الميكروفون والكاميرا، ولواجهتنا فقط. الكاميرا لا تُفتح إلا حين يطلبها المستخدم
    const ours = (url) => { try { return new URL(url).origin === origin(); } catch { return false; } };
    session.defaultSession.setPermissionRequestHandler((_wc, perm, done, d) =>
      done(perm === 'media' && ours(d.requestingUrl)));
    session.defaultSession.setPermissionCheckHandler((_wc, perm, from) => perm === 'media' && ours(from));

    startServer();
    createWindow();
    Menu.setApplicationMenu(Menu.buildFromTemplate([
      { label: 'Jarvis', submenu: [
        { label: 'الإعدادات والمفاتيح…', accelerator: 'Control+,', click: openSettings },
        { label: 'ملء الشاشة', accelerator: 'F11', click: () => win?.setFullScreen(!win.isFullScreen()) },
        { role: 'quit', label: 'خروج' }] },
      { role: 'editMenu', label: 'تحرير' }]));
    try {
      tray = new Tray(ICON.replace('.png', '-tray.png'));
      tray.setToolTip('Jarvis'); tray.setContextMenu(menu());
      tray.on('click', () => { win?.show(); win?.focus(); });
    } catch { /* لا توجد منطقة إشعارات */ }
    globalShortcut.register(SHORTCUT, activate);

    if (await loadMain()) { confirmed = true; updater.confirm(); } // وصلت الواجهة والمحرك: النسخة سليمة
    const notified = updateResult();
    const v = env.publicView(ENV_FILE);
    if (!v.GROQ_API_KEY || !v.FISH_API_KEY || !v.FISH_VOICE_MODEL_ID) openSettings();
    else if (!notified) offerUpdate();
  });
}
