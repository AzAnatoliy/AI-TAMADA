# AI-TAMADA — Плавающие окна (Этап 13)

## Архитектура (Конституция §17)

```text
[ Sync-Service (Этап 21) ]
    │ WebSocket ws://localhost:7890
    ▼
[ Electron App (float-windows) ]
    │
    ├─ createWidgetWindow() — создаёт окно виджета
    ├─ updateWidget() — обновляет контент (state sync)
    ├─ closeWidget() — закрывает окно
    └─ handleSyncMessage() — обрабатывает команды
         │
         ├─ push_widget → создать окно
         ├─ push_deck → обновить слайд
         ├─ push_camera → показать камеру
         ├─ lock_group → заблокировать закрытие
         └─ unlock_group → разблокировать
```

## Режимы окон (Конституция §17)

| Режим | Поведение |
|---|---|
| **follow** | Окно следует за главным (state sync) |
| **free** | Пользователь может двигать и закрыть |
| **locked** | Без рамки, нельзя закрыть (для проектора) |

## Состав

| Файл | Назначение |
|---|---|
| `package.json` | Electron-приложение, зависимости, сборка |
| `main.js` | Main process: управление окнами, WebSocket к Sync-Service |
| `preload.js` | Безопасный мост (contextBridge) |
| `renderer/index.html` | UI виджета: слайды, камеры |

## Установка

```powershell
cd C:\AI-TAMADA\float-windows
npm install

# Запуск в режиме разработки
npm run dev

# Сборка для Windows
npm run build-win
# → dist/Tamada Float Windows Setup.exe
```

## Команды Sync-Service

Sync-Service (Этап 21) отправляет команды через WebSocket:

```json
{"type": "push_widget", "widget": {"id": "deck-1", "type": "deck", "mode": "follow"}}
{"type": "push_deck", "deck_id": "main", "slide": 5}
{"type": "push_camera", "camera": "cam_2", "mode": "locked"}
{"type": "lock_group", "group": "guests"}
{"type": "close_widget", "widget_id": "camera-1"}
```

## Проектор Epson L2

Проектор работает в режиме `locked` — показывает только контент, без интерфейса чата:
- `frame: true` (без рамки)
- `skipTaskbar: true`
- `resizable: false`
- `closable: false` (нельзя закрыть)

## Мульти-монитор

Electron поддерживает несколько мониторов:
```javascript
const displays = screen.getAllDisplays();
// displays[0] — основной
// displays[1] — проектор / второй экран
```

Команда `/push deck:12 @group:арена` отправит слайд 12 на все окна группы «арена».

## Зависимости

```
electron@^28
electron-store@^8
electron-builder@^24 (для сборки)
ws (WebSocket, встроен в Node.js)
```
