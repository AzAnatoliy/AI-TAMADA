# AI-TAMADA — Инструкция запуска (Этапы 1–3)

> **Мозг → Строитель → Дирижёр**
> Полная инструкция по поднятию базовой инфраструктуры на Windows 10 Pro + WSL2 + Docker.
> Время: ~30 минут (из них ~15 на загрузку моделей).

---

## Предварительные требования

| Компонент | Требование | Проверка |
|---|---|---|
| **ОС** | Windows 10 Pro / 11 Pro | `winver` |
| **WSL2** | Установлен и работает | `wsl --status` |
| **Docker Desktop** | Установлен, работает, WSL2 backend | `docker --version` |
| **NVIDIA Driver** | Последний, с CUDA support | `nvidia-smi` (из WSL2) |
| **GPU** | RTX 3080 (10 GB VRAM) | `nvidia-smi` (память) |
| **VS Code** | Установлен | `code --version` |
| **Git** | Установлен, настроен | `git --version` |
| **RAM** | 32 GB DDR4 | `systeminfo` |
| **Storage** | 30+ GB свободного места (под модели) | — |

### Проверка GPU в WSL2

```powershell
wsl -- nvidia-smi
```

Должно показать RTX 3080 с ~10 GB памяти. Если не показывает — установи [NVIDIA CUDA WSL2 driver](https://developer.nvidia.com/cuda-wsl).

---

## Этап 1: МОЗГ — Ollama + Qdrant + Open WebUI

### 1.1. Клонирование репозитория

```powershell
cd C:\
git clone https://github.com/AzAnatoliy/AI-TAMADA.git
cd AI-TAMADA
```

### 1.2. Настройка окружения

```powershell
cd infra
cp .env.example .env
```

Открой `.env` в редакторе и заполни:
- `N8N_ENCRYPTION_KEY` — сгенерируй: `openssl rand -hex 32` (или `python -c "import secrets; print(secrets.token_hex(32))"`)
- `PROJECTOR_IP` — IP твоего Epson L2 (для Этапа 4)
- API-ключи (ANTHROPIC, OPENAI) — **пока закомментированы**, включай только когда понадобится облако (Этап 9)

### 1.3. Запуск Docker-стека

```powershell
docker compose up -d
```

Проверка:
```powershell
docker compose ps
```

Ожидаемый статус (всё `Up`):
```
NAME              STATUS        PORTS
tamada-ollama     Up            0.0.0.0:11434->11434/tcp
tamada-qdrant     Up            0.0.0.0:6333->6333/tcp, 0.0.0.0:6334->6334/tcp
tamada-webui      Up            0.0.0.0:3000->8080/tcp
tamada-n8n        Up            0.0.0.0:5678->5678/tcp
tamada-kuma       Up            0.0.0.0:3001->3001/tcp
```

### 1.4. Загрузка моделей Ollama

```powershell
docker exec -it tamada-ollama bash /config/pull-models.sh
```

Скрипт сделает всё:
1. Скачает `qwen2.5:7b`, `qwen2.5-coder:7b`, `qwen2.5vl:7b`, `nomic-embed-text` (~15 GB)
2. Создаст кастомные модели `tamada` и `tamada-coder` с Протоколом выживания
3. Покажет список установленных моделей

**Время:** ~10-15 минут (зависит от скорости интернета).

### 1.5. Проверка Мозга

```powershell
# Проверка API
curl http://localhost:11434/api/tags

# Тест Исполнителя
curl http://localhost:11434/api/generate -d '{
  "model": "tamada",
  "prompt": "Тамада, докладывай статус.",
  "stream": false
}'
```

Открой **Open WebUI**: http://localhost:3000
- Создай аккаунт (первый пользователь = админ)
- В списке моделей увидишь `tamada` и `tamada-coder`
- Начни диалог: «Тамада, привет!»

### ✅ Этап 1 завершён

- Ollama работает на GPU (RTX 3080)
- 2 кастомные модели с Протоколом выживания
- Qdrant — векторная БД готова (для Этапа 9)
- Open WebUI — фронтенд доступен
- Uptime Kuma — мониторинг на http://localhost:3001

---

## Этап 2: СТРОИТЕЛЬ — Roo Code (Прораб)

### 2.1. Установка расширений VS Code

```powershell
cd C:\AI-TAMADA
code .
```

VS Code предложит установить рекомендуемые расширения (из `.vscode/extensions.json`).
Согласись, или установи вручную:

| Расширение | ID | Назначение |
|---|---|---|
| **Roo Code** | `rooveterinaryinc.roo-cline` | Прораб — ИИ-кодер |
| Python | `ms-python.python` | Язык |
| Docker | `ms-azuretools.vscode-docker` | Управление контейнерами |
| YAML | `redhat.vscode-yaml` | Конфиги |
| GitLens | `eamodio.gitlens` | Git |
| WSL | `ms-vscode-remote.remote-wsl` | Работа в WSL2 |

### 2.2. Проверка Roo Code

1. Открой панель **Roo Code** (иконка в боковой панели)
2. Проверь настройки (подхватятся из `.vscode/settings.json`):
   - **Провайдер:** Ollama
   - **Модель:** `tamada-coder`
   - **Base URL:** `http://localhost:11434`
3. Нажми **New Task**
4. Дай задачу:
   > «Напиши функцию проверки PJLink-соединения с проектором Epson L2.
   > Принимает IP (str), возвращает bool. Используй TCP порт 4352.
   > Команда проверки: '%1POWR ?'»

Строитель должен:
- Найти §7 в `CONSTITUTION_v3.0.md` (через `search_files`)
- Написать `tools/projector/pjlink_check.py`
- Предложить Git-коммит

### 2.3. Безопасность

Настройки уже выставлены в `.vscode/settings.json`:
- **Read-only** (чтение, поиск) — без подтверждения ✅
- **Write** (запись файлов) — требует подтверждения 🔒
- **Execute** (shell-команды) — требует подтверждения ВСЕГДА 🔒
- **Browser** — запрещён 🚫

### ✅ Этап 2 завершён

- Roo Code подключён к локальному Ollama
- Строитель работает на модели `tamada-coder`
- Безопасность: write/execute через подтверждение

---

## Этап 3: ДИРИЖЁР — n8n + маршрутизация

### 3.1. Настройка n8n

1. Открой **n8n**: http://localhost:5678
2. При первом запуске — создай аккаунт владельца
3. Нажми **Workflows** → **Import from File**
4. Выбери файл: `orchestrator/n8n-workflows/tamada-router.json`
5. Workflow появится на холсте

### 3.2. Проверка Ollama-нод

n8n внутри Docker обращается к Ollama по имени контейнера `ollama`:
- URL: `http://ollama:11434` (передан через `OLLAMA_HOST` в docker-compose)

В каждой Ollama-ноде workflow:
- **Classify (tamada)** — классификация задачи (маршрут)
- **Execute (tamada)** — простые задачи
- **Build (tamada-coder)** — код
- **Analyze (qwen-vl)** — зрение

### 3.3. Активация workflow

1. Нажми переключатель **Active** (правый верхний угол)
2. Workflow теперь слушает на: `POST http://localhost:5678/webhook/tamada`

### 3.4. Тест маршрутизации

```powershell
# Простая задача → tamada
curl -X POST http://localhost:5678/webhook/tamada -H "Content-Type: application/json" -d '{
  "message": "Тамада, привет!",
  "user": "tsar_batyushka",
  "role": "creator"
}'

# Задача кода → tamada-coder
curl -X POST http://localhost:5678/webhook/tamada -H "Content-Type: application/json" -d '{
  "message": "Напиши функцию приветствия на Python",
  "user": "tsar_batyushka",
  "role": "creator"
}'

# Физический мир → requires_confirmation
curl -X POST http://localhost:5678/webhook/tamada -H "Content-Type: application/json" -d '{
  "message": "Тамада, включи проектор",
  "user": "tsar_batyushka",
  "role": "creator"
}'
```

### 3.5. Настройка Uptime Kuma

1. Открой **http://localhost:3001**
2. Создай админ-аккаунт
3. Добавь мониторы (Dashboard → Add New Monitor):

| Имя | Тип | URL | Интервал |
|---|---|---|---|
| Ollama | HTTP(s) | `http://localhost:11434` | 60s |
| Open WebUI | HTTP(s) | `http://localhost:3000` | 60s |
| n8n | HTTP(s) | `http://localhost:5678` | 60s |
| Qdrant | HTTP(s) | `http://localhost:6333` | 60s |

Теперь Kuma следит за всеми сервисами (Конституция, §9 — самопочинка).

### ✅ Этап 3 завершён

- n8n маршрутизирует задачи по 8 маршрутам
- Классификатор на модели `tamada` определяет категорию
- Uptime Kuma мониторит все сервисы
- Webhook: `POST http://localhost:5678/webhook/tamada`

---

## Архитектура после Этапов 1–3

```text
[ Пользователь ]
    │
    ├─ Open WebUI (http://localhost:3000)     ← прямой чат с тамada
    ├─ Roo Code (VS Code)                     ← Прораб для кода
    └─ n8n webhook (http://localhost:5678)    ← маршрутизация
         │
         ▼
    [ Классификатор (tamada) ]
         │
         ├─ simple   → tamada
         ├─ code     → tamada-coder
         ├─ vision   → qwen-vl
         ├─ math     → o1-preview (облако, резерв)
         ├─ complex  → claude-sonnet (облако, резерв)
         ├─ medium   → qwen-14b
         ├─ physical → tamada + подтверждение
         └─ default  → tamada
              │
              ▼
    [ Ollama (RTX 3080, GPU) ]
         │
         ├─ tamada (5 GB)         ← всегда в VRAM
         ├─ tamada-coder (5 GB)   ← всегда в VRAM
         ├─ qwen-vl (5 GB)        ← выгружает coder
         ├─ qwen-14b (9 GB)       ← выгружает все
         └─ nomic-embed (0.3 GB)  ← всегда
              │
              ▼
    [ Qdrant ] ← семантическая память (готова для Этапа 9)
    [ Uptime Kuma ] ← мониторинг (готов для Этапа 12)
```

---

## Порты (шпаргалка)

| Порт | Сервис | URL |
|---|---|---|
| 11434 | Ollama API | http://localhost:11434 |
| 3000 | Open WebUI | http://localhost:3000 |
| 3001 | Uptime Kuma | http://localhost:3001 |
| 5678 | n8n | http://localhost:5678 |
| 6333 | Qdrant HTTP | http://localhost:6333 |
| 6334 | Qdrant gRPC | http://localhost:6334 |

---

## Частые проблемы

### Ollama не видит GPU
```powershell
docker exec tamada-ollama nvidia-smi
```
Если не работает — проверь:
1. NVIDIA driver для WSL2 установлен
2. Docker Desktop → Settings → Resources → GPU support включён

### Модели не загружаются
```powershell
# Проверь место на диске
docker system df

# Проверь логи Ollama
docker logs tamada-ollama
```

### n8n не подключается к Ollama
n8n внутри Docker использует имя `ollama`, не `localhost`.
В n8n Ollama-ноде URL должен быть: `http://ollama:11434` (не `localhost:11434`).

### Roo Code не подключается к Ollama
Roo Code работает на хосте, поэтому использует `localhost`:
- Base URL: `http://localhost:11434` (НЕ имя контейнера)

---

## Следующие этапы

| Этап | Что | Файлы |
|---|---|---|
| **4** | Проектор Epson L2 (PJLink) | `tools/projector/` |
| **5** | Звук через Dante в микшер | `tools/audio/`, `apps/audio/` |
| **6** | Голосовой тракт (ASIO+Whisper+XTTS+RVC) | `apps/voice/` |
| **7** | Камеры (Agent DVR+YOLO+Vision) | `apps/vision/`, `tools/camera/` |
| **8** | Устройства (Home Assistant+MQTT) | `tools/` |
| **9** | Память (Chroma/Qdrant) + Инструменты и Скилы | `memory/`, `tools/`, `skills/` |

Скажи **«Этап 4»** — и начну писать PJLink-инструменты для Epson L2.
