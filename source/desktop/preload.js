const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('jarvis', {
  get: () => ipcRenderer.invoke('settings:get'),
  version: () => ipcRenderer.invoke('update:info'),
  update: () => ipcRenderer.invoke('update:run'),
  onUpdate: (fn) => ipcRenderer.on('update:status', (_e, data) => fn(data)),
  save: (values) => ipcRenderer.invoke('settings:save', values),
});
