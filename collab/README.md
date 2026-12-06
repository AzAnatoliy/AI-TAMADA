# AI-TAMADA — Коллаборация (Этапы 17-19)

## Архитектура (Конституция §16)

```text
[ Пользователь (Element Web / PWA) ]
    │
    ▼
[ Matrix Synapse (http://localhost:8008) ]
    │
    ├─ Комнаты (m.room)
    ├─ Spaces / Группы (m.space)
    └─ Application Services
         │
         ▼
    [ Tamada-Bot (AS) ]
         │
         ├─ Читает m.room.message
         ├─ Маршрутизирует в n8n
         ├─ Виртуальные агенты (@levitan, @zhvanetsky, @anna)
         └─ Отправляет ответы в Matrix
```

## Состав

### Этап 17 — Matrix Synapse
| Файл | Назначение |
|---|---|
| `synapse/homeserver.yaml` | Конфигурация Synapse (без федерации) |
| `synapse/tamada-bot-registration.yaml` | Регистрация Tamada-Bot как AS |
| `docker-compose.collab.yml` | Synapse + PostgreSQL + Element + Bot |
| `element/config.json` | Конфигурация Element Web |

### Этап 18 — Группы/Spaces
| Файл | Назначение |
|---|---|
| `synapse/space_manager.py` | SpaceManager: создание Spaces, комнат, приглашения |

### Этап 19 — Tamada-Bot
| Файл | Назначение |
|---|---|
| `tamada-bot/bot.py` | TamadaBot: AS для Matrix, маршрутизация в n8n |
| `tamada-bot/Dockerfile` | Docker-образ бота |
| `tamada-bot/requirements.txt` | Python-зависимости |

## Установка

### 1. Переменные окружения
Добавить в `.env`:
```env
# Synapse
SYNAPSE_DB_PASSWORD=replace_with_strong_password
SYNAPSE_REGISTRATION_SECRET=replace_with_secret

# Tamada-Bot
TAMADA_BOT_AS_TOKEN=replace_with_as_token
TAMADA_BOT_HS_TOKEN=replace_with_hs_token
```

### 2. Запуск
```powershell
cd C:\AI-TAMADA

# Объединить с основным docker-compose
docker compose -f infra/docker-compose.yml -f collab/docker-compose.collab.yml up -d

# Проверка
docker compose ps
# → tamada-synapse, tamada-postgres, tamada-element, tamada-bot
```

### 3. Инициализация Spaces
```powershell
# Создать группы по умолчанию
docker exec tamada-bot python /workspace/collab/synapse/space_manager.py
```

### 4. Element Web
Открыть http://localhost:8090 → войти как @tsar_batyushka:tamada.local

## Группы по умолчанию (Spaces)

| ID | Название | Тип | Описание |
|---|---|---|---|
| arena | Арена | organizational | Главная площадка, все участники |
| planerka | Планёрка | organizational | Рабочие встречи |
| contest-2026 | Конкурс 2026 | event | Временная группа для конкурса |

## Виртуальные агенты (Этап 19)

| Агент | User ID | Роль |
|---|---|---|
| @tamada | @tamada:tamada.local | Главный бот |
| @levitan | @levitan:tamada.local | Торжественный ведущий |
| @zhvanetsky | @zhvanetsky:tamada.local | Ироничный комментатор |
| @anna | @anna:tamada.local | Секретарь (тайминг, протокол) |

## Безопасность

- Федерация **отключена** (только локальный сервер)
- Регистрация отключена (через админ-API)
- Все комнаты приватные (invite-only)
- Spaces: invite-only (role-based)

## Порты

| Порт | Сервис |
|---|---|
| 8008 | Synapse (HTTP) |
| 8448 | Synapse (Federation — отключено) |
| 8090 | Element Web |
| 8091 | Tamada-Bot (AS endpoint) |
