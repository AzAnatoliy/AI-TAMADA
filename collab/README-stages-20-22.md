# AI-TAMADA — Конференции и Презентации (Этапы 20-22)

## Архитектура (Конституция §16-17)

```text
[ Тамада / n8n ]
    │
    ├─ LiveKit (конференции, до 30 участников)
    │   ├─ WebRTC SFU (порт 7880/7881)
    │   ├─ Запись через Egress → авто-протокол (LLM)
    │   └─ Аудио → Dante канал 3-4 (Этап 5)
    │
    └─ Sync-Service (state sync для презентаций)
        ├─ WebSocket ws://localhost:7890
        ├─ HTTP API http://localhost:7891/push
        │
        ├─ push_deck(deck_id, slide, target)
        ├─ push_camera(camera, mode, target)
        ├─ push_video(video_id, position)
        ├─ lock_group(group)
        └─ close_widget(widget_id)
            │
            ▼
        [ Electron Float Windows (Этап 13) ]
        [ PWA (Этап 15) ]
        [ Проектор Epson L2 (locked mode) ]
```

## Состав

### Этап 20 — LiveKit
| Файл | Назначение |
|---|---|
| `livekit/config.yaml` | Конфиг LiveKit SFU (до 30 участников) |
| `livekit/docker-compose.livekit.yml` | LiveKit + Redis + Egress |

### Этап 21 — Sync-Service
| Файл | Назначение |
|---|---|
| `sync-service/server.py` | WebSocket + HTTP сервер state sync |
| `sync-service/push.py` | CLI-клиент для push-команд |
| `sync-service/Dockerfile` | Docker-образ |

### Этап 22 — Виджеты
| Файл | Назначение |
|---|---|
| `widgets/widgets.yaml` | Типы виджетов, режимы, push-команды |

## Принцип State Sync (Конституция §17)

Мы синхронизируем **состояние** (номер слайда, позиция видео),
а не стримим экран. Это даёт:
- Чёткую картинку при трафике <5 Кбит/с
- Низкую задержку (<100ms)
- Минимальную нагрузку на сеть

## Push-команды из чата

Команды вводятся в чат Matrix (через Tamada-Bot, Этап 19):

| Команда | Действие |
|---|---|
| `/push deck:12 @group:арена` | Слайд 12 у группы «арена» |
| `/push camera:1 @room:планёрка` | Камера 1 в комнату «планёрка» |
| `/lock @group:guests` | Заблокировать окна гостей |
| `/unlock @group:guests` | Разблокировать |
| `/close camera-1` | Закрыть виджет камеры |

## Режимы окон

| Режим | Описание |
|---|---|
| **follow** | Окно следует за state sync |
| **free** | Пользователь может двигать и закрыть |
| **locked** | Без рамки, нельзя закрыть (проектор) |

## Проектор Epson L2

Проектор работает в режиме `locked`:
- Без рамки (frameless)
- Нельзя закрыть (closable: false)
- Нельзя изменить размер (resizable: false)
- Показывает только контент (слайды), без интерфейса чата

## LiveKit: Конференции

- **SFU** (Selective Forwarding Unit) — до 30 участников
- **Запись** через Egress → авто-протокол (LLM-транскрипция)
- **Аудио** в Dante канал 3-4 (независимо от голоса Тамады 1-2)
- **WebRTC** — низкая задержка (<200ms)

## Порты

| Порт | Сервис |
|---|---|
| 7880 | LiveKit HTTP API |
| 7881/udp | LiveKit WebRTC |
| 7882 | LiveKit WebRTC TCP |
| 7890 | Sync-Service WebSocket |
| 7891 | Sync-Service HTTP |
| 6379 | Redis (для Egress) |
