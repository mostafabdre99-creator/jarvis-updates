const { contextBridge, ipcRenderer } = require('electron');

const call = (name) => (...args) => ipcRenderer.invoke(name, ...args);
contextBridge.exposeInMainWorld('jarvis', {
  get: call('settings:get'), defaults: call('settings:defaults'), save: call('settings:save'),
  voiceState: call('voice:state'), voice: call('voice:run'), forgetPhone: call('phone:forget'), speed: call('speed:run'),
  volume: call('volume'), stats: call('stats'), clearChat: call('chat:clear'), preview: call('voice:preview'), learned: call('learned'),
  version: call('update:info'), update: call('update:run'), popup: call('update:popup'), install: call('update:install'),
  onUpdate: (fn) => ipcRenderer.on('update:status', (_e, data) => fn(data)),
  win: call('win'),
});
