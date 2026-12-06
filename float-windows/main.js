// AI-TAMADA — Плавающие окна (Этап 13)
// Electron main process
// Конституция §17: Плавающие окна на любом мониторе любого участника.
// Режимы: follow (следует), free (можно закрыть), locked (нельзя закрыть).

const { app, BrowserWindow, ipcMain, screen } = require('electron');
const path = require('path');
const Store = require('electron-store');

const store = new Store();
const windows = new Map(); // widget_id → BrowserWindow

// WebSocket-подключение к Sync-Service (Этап 21)
const SYNC_SERVICE_URL = 'ws://localhost:7890';
let ws = null;

function createWidgetWindow(widgetConfig) {
    const { id, type, target, mode, position, size } = widgetConfig;

    // Если окно уже существует — обновляем
    if (windows.has(id)) {
        updateWidget(id, widgetConfig);
        return;
    }

    // Выбор монитора
    const displays = screen.getAllDisplays();
    const display = displays[position?.display || 0] || displays[0];

    const win = new BrowserWindow({
        width: size?.width || 640,
        height: size?.height || 480,
        x: display.bounds.x + (position?.x || 100),
        y: display.bounds.y + (position?.y || 100),
        frame: mode === 'locked', // Без рамки для locked (только контент)
        alwaysOnTop: true,
        skipTaskbar: mode === 'locked',
        resizable: mode !== 'locked',
        minimizable: mode !== 'locked',
        maximizable: false,
        fullscreenable: false,
        webPreferences: {
            preload: path.join(__dirname, 'preload.js'),
            contextIsolation: true,
            nodeIntegration: false,
        },
        icon: path.join(__dirname, 'icon.png'),
    });

    // Загрузка рендерера
    win.loadFile(path.join(__dirname, 'renderer', 'index.html'), {
        query: {
            widget_id: id,
            widget_type: type,
            widget_mode: mode,
        }
    });

    // Режим locked: нельзя закрыть
    if (mode === 'locked') {
        win.on('close', (e) => {
            e.preventDefault();
            win.hide(); // Только скрыть
        });
    }

    // Режим follow: следует за главным окном
    if (mode === 'follow') {
        // Будет обновляться через Sync-Service
    }

    windows.set(id, win);
    console.log(`Виджет создан: ${id} (${type}, ${mode})`);
}

function updateWidget(id, config) {
    const win = windows.get(id);
    if (!win) return;

    // Обновить контент (state sync)
    win.webContents.send('widget-update', config);

    // Обновить позицию/размер
    if (config.position) {
        win.setPosition(config.position.x, config.position.y);
    }
    if (config.size) {
        win.setSize(config.size.width, config.size.height);
    }
}

function closeWidget(id) {
    const win = windows.get(id);
    if (win) {
        win.close();
        windows.delete(id);
        console.log(`Виджет закрыт: ${id}`);
    }
}

function closeAllWidgets() {
    for (const [id, win] of windows) {
        win.close();
    }
    windows.clear();
}

// WebSocket к Sync-Service
function connectSyncService() {
    const WebSocket = require('ws');
    ws = new WebSocket(SYNC_SERVICE_URL);

    ws.on('open', () => {
        console.log('Подключено к Sync-Service');
        ws.send(JSON.stringify({ type: 'register', role: 'electron-client' }));
    });

    ws.on('message', (data) => {
        const msg = JSON.parse(data);
        handleSyncMessage(msg);
    });

    ws.on('close', () => {
        console.log('Sync-Service отключён, переподключение через 5с');
        setTimeout(connectSyncService, 5000);
    });
}

function handleSyncMessage(msg) {
    switch (msg.type) {
        case 'push_widget':
            createWidgetWindow(msg.widget);
            break;
        case 'update_widget':
            updateWidget(msg.widget_id, msg.config);
            break;
        case 'close_widget':
            closeWidget(msg.widget_id);
            break;
        case 'push_deck':
            // Презентация: обновить слайд
            updateWidget('deck-main', {
                type: 'deck',
                slide: msg.slide,
                deck_id: msg.deck_id
            });
            break;
        case 'push_camera':
            // Камера: обновить поток
            createWidgetWindow({
                id: `camera-${msg.camera}`,
                type: 'camera',
                camera: msg.camera,
                mode: msg.mode || 'follow',
                target: msg.target,
                size: { width: 480, height: 360 }
            });
            break;
        case 'lock_group':
            // Заблокировать окна группы
            for (const [id, win] of windows) {
                win.setClosable(false);
            }
            break;
        case 'unlock_group':
            for (const [id, win] of windows) {
                win.setClosable(true);
            }
            break;
    }
}

// IPC-обработчики
ipcMain.handle('get-displays', () => {
    return screen.getAllDisplays().map(d => ({
        id: d.id,
        bounds: d.bounds,
        scaleFactor: d.scaleFactor,
    }));
});

ipcMain.handle('widget-ready', (event, widgetId) => {
    console.log(`Виджет готов: ${widgetId}`);
});

ipcMain.handle('widget-closed', (event, widgetId) => {
    // Если пользователь закрыл free-окно
    windows.delete(widgetId);
    if (ws) {
        ws.send(JSON.stringify({
            type: 'widget_closed',
            widget_id: widgetId
        }));
    }
});

// App lifecycle
app.whenReady().then(() => {
    console.log('AI-TAMADA Float Windows запущен');
    connectSyncService();

    // Восстановить сохранённые окна
    const savedWidgets = store.get('widgets', []);
    savedWidgets.forEach(w => createWidgetWindow(w));
});

app.on('window-all-closed', () => {
    // Не выходить, когда окна закрыты (работаем в фоне)
    if (process.platform !== 'darwin') {
        // На Windows/Linux — остаёмся в трее
    }
});

app.on('before-quit', () => {
    // Сохранить открытые окна
    const widgets = [];
    for (const [id, win] of windows) {
        const bounds = win.getBounds();
        widgets.push({ id, bounds });
    }
    store.set('widgets', widgets);

    closeAllWidgets();
    if (ws) ws.close();
});
