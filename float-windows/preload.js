// AI-TAMADA — Preload script для виджетов
// Безопасный мост между рендерером и main process

const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('tamada', {
    // Получить параметры виджета из URL
    getWidgetConfig: () => {
        const params = new URLSearchParams(window.location.search);
        return {
            id: params.get('widget_id'),
            type: params.get('widget_type'),
            mode: params.get('widget_mode'),
        };
    },

    // Получить список мониторов
    getDisplays: () => ipcRenderer.invoke('get-displays'),

    // Уведомить main о готовности
    ready: (widgetId) => ipcRenderer.invoke('widget-ready', widgetId),

    // Уведомить о закрытии (для free-режима)
    closed: (widgetId) => ipcRenderer.invoke('widget-closed', widgetId),

    // Слушать обновления от Sync-Service
    onUpdate: (callback) => ipcRenderer.on('widget-update', (e, config) => callback(config)),
});
