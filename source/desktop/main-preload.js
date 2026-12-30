// الواجهة الرئيسية لا تملك إلا إخبار الحبّاية بما يحدث
const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('jarvisShell', { hud: (data) => ipcRenderer.send('hud:data', data) });
