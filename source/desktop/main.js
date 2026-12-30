// برنامج سطح المكتب: يشغّل خادم المساعد في الخلفية ويعرض واجهته في نافذة مستقلة.
const { app, BrowserWindow, Menu, Notification, Tray, dialog, globalShortcut, ipcMain, nativeTheme, net: web, screen, session, shell } = require('electron');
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

let win, settings, tray, server, port, quitting = false, updating = false, crashes = 0;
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
    if (/^https:\/\/(console\.groq\.com|aistudio\.google\.com|build\.nvidia\.com|myaccount\.google\.com|calendar\.google\.com|t\.me)\//.test(url)) shell.openExternal(url);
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
  if (!pill) createPill(); else { pillReady = false; pill.loadURL(`${origin()}/pill.html`).catch(() => {}); }
  return true;
}

function createWindow() {
  const area = screen.getPrimaryDisplay().workAreaSize;
  const width = Math.round(Math.min(1344, area.width * 0.9, (area.height * 0.9 * 2752) / 1536));
  win = new BrowserWindow({
    width, height: Math.round((width * 1536) / 2752), useContentSize: true, minWidth: 640, minHeight: 400,
    title: 'Jarvis', icon: ICON, backgroundColor: '#0b0f18', autoHideMenuBar: true, show: false,
    webPreferences: { spellcheck: false, sandbox: true, contextIsolation: true, nodeIntegration: false, autoplayPolicy: 'no-user-gesture-required', backgroundThrottling: false, preload: path.join(__dirname, 'main-preload.js') },
  });
  harden(win);
  win.once('ready-to-show', () => win?.show());
  win.loadURL('about:blank'); // نافذة داكنة فورًا، ثم الواجهة عند جاهزية المحرك
  win.webContents.on('context-menu', (_e, p) => { if (!p.isEditable) menu().popup({ window: win }); });
  // زر الإغلاق يصغّر: جارفيس يبقى سامعًا. الخروج الكامل من القائمة أو أيقونته بجانب الساعة
  win.on('close', (e) => {
    if (quitting || updating) return;
    e.preventDefault();
    win.minimize();
    explainClose();
  });
  for (const ev of ['query-session-end', 'session-end']) win.on(ev, () => { quitting = true; }); // لا نعطل إيقاف Windows
  win.on('closed', () => { win = null; app.quit(); });
  win.on('page-title-updated', (e) => e.preventDefault());
  for (const ev of ['restore', 'show', 'focus']) win.on(ev, () => { if (!win.isMinimized()) hud({ type: 'close' }); });
}

const TOLD_FILE = path.join(HOME, 'told-close.txt');
function explainClose() { // مرة واحدة فقط
  if (fs.existsSync(TOLD_FILE)) return;
  fs.writeFile(TOLD_FILE, '1', () => {});
  if (Notification.isSupported()) new Notification({ title: 'جارفيس ما زال يسمعك', body: 'لإغلاقه تمامًا: انقر بالزر الأيمن على أيقونته بجانب الساعة، ثم خروج.', icon: ICON }).show();
}

// ---------- الحبّاية أعلى الشاشة: تظهر حين تناديه والنافذة مصغّرة ----------
let pill, pillReady = false, asked = false;
const HUD = { width: 640, height: 200 };
const hud = (data) => { if (pillReady && pill && !pill.isDestroyed()) pill.webContents.send('hud', data); };

function createPill() {
  pill = new BrowserWindow({
    ...HUD, frame: false, transparent: true, resizable: false, maximizable: false, minimizable: false, fullscreenable: false, movable: false,
    alwaysOnTop: true, skipTaskbar: true, focusable: false, hasShadow: false, show: false, title: 'Jarvis HUD',
    webPreferences: { sandbox: true, contextIsolation: true, nodeIntegration: false, backgroundThrottling: false, preload: path.join(__dirname, 'pill-preload.js') },
  });
  pill.setAlwaysOnTop(true, 'screen-saver');
  pill.setIgnoreMouseEvents(true);          // النقر يمر إلى ما تحتها
  pill.setContentProtection(true);          // لا تظهر في لقطة الشاشة التي ينظر إليها
  harden(pill);
  pill.on('page-title-updated', (e) => e.preventDefault());
  pill.on('closed', () => { pill = null; pillReady = false; });
  pill.loadURL(`${origin()}/pill.html`).catch(() => {});
}

ipcMain.on('hud:ready', (e) => { if (pill && e.sender === pill.webContents) pillReady = true; });
ipcMain.on('hud:gone', (e) => { if (pill && e.sender === pill.webContents) pill.hide(); });
ipcMain.on('hud:answer', (e, yes) => {
  if (!pill || e.sender !== pill.webContents || !asked) return;
  win?.webContents.executeJavaScript(`window.jarvisAnswer?.(${yes === true})`, true).catch(() => {});
});
let muted = false;
ipcMain.on('hud:data', (e, m) => {
  if (!win || e.sender !== win.webContents || !m || typeof m !== 'object') return;
  if (m.type === 'state') muted = m.quiet === true || env.read(ENV_FILE).PILL !== '1';
  if (m.type === 'ask' || m.type === 'answered') { asked = m.type === 'ask'; pill?.setIgnoreMouseEvents(!asked); }
  if (!pillReady || !win.isMinimized() || (muted && m.type !== 'ask')) return;
  if (!pill.isVisible() && ((m.type === 'state' && m.state !== 'idle') || m.type === 'ask')) {
    const a = screen.getDisplayNearestPoint(screen.getCursorScreenPoint()).workArea;
    pill.setBounds({ x: Math.round(a.x + (a.width - HUD.width) / 2), y: a.y, ...HUD });
    pill.showInactive();
  }
  if (pill.isVisible()) hud(m);
});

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
    if (!v.GEMINI_API_KEY && !v.GROQ_API_KEY) openSettings();
    else if (!notified) offerUpdate();
  });
}
