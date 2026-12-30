const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('hud', {
  on: (fn) => ipcRenderer.on('hud', (_e, data) => fn(data)),
  ready: () => ipcRenderer.send('hud:ready'),
  gone: () => ipcRenderer.send('hud:gone'),
  answer: (yes) => ipcRenderer.send('hud:answer', yes === true),
});
