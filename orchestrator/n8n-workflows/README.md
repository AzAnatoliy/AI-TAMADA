# AI-TAMADA — n8n Workflows (Дирижёр)

## Принцип

n8n — это **Дирижёр** (Этап 3). Он принимает входящие запросы (из Open WebUI, Matrix, PWA) и маршрутизует их по правилам из `routing-rules.yaml`.

## Архитектура

```text
[ Запрос ]
    │
    ▼
[ Webhook n8n ]  ← POST /webhook/tamada
    │
    ▼
[ Классификатор (tamada) ]  ← classifier-prompt.txt
    │
    ▼
[ Маршрут определён ]
    │
    ├─ simple  → Ollama: tamada
    ├─ code    → Ollama: tamada-coder
    ├─ vision  → Ollama: qwen-vl (preload: выгрузить coder)
    ├─ math    → OpenAI: o1-preview
    ├─ complex → Anthropic: claude-sonnet
    ├─ medium  → Ollama: qwen-14b (preload: выгрузить все)
    ├─ physical→ Ollama: tamada + requires_confirmation
    └─ default → Ollama: tamada
    │
    ▼
[ Ответ ]
    │
    ├─ Сохранить в эпизодическую память (SQLite)
    ├─ Сохранить эмбеддинг в семантическую (Qdrant)
    └─ Вернуть пользователю
```

## Настройка n8n

1. Открой n8n: **http://localhost:5678**
2. Создай первого пользователя (при первом запуске)
3. Импортируй workflow из `tamada-router.json`
4. Настрой переменные окружения в n8n:
   - `OLLAMA_HOST` = `http://ollama:11434` (уже передан в docker-compose)
   - `QDRANT_HOST` = `http://qdrant:6333`
5. Активируй workflow

## Webhook

n8n слушает на:
```
POST http://localhost:5678/webhook/tamada
Content-Type: application/json

{
  "message": "Тамада, включи проектор",
  "user": "tsar_batyushka",
  "role": "creator",
  "context": {}
}
```

## Файлы

| Файл | Назначение |
|---|---|
| `routing-rules.yaml` | Правила маршрутизации и конфиг моделей |
| `classifier-prompt.txt` | Системный промпт для классификатора |
| `tamada-router.json` | Готовый n8n workflow (импортировать через UI) |

## Связь с Ollama

n8n обращается к Ollama через HTTP API:
```bash
POST http://ollama:11434/api/generate
{
  "model": "tamada",
  "prompt": "...",
  "stream": false
}
```

Для классификации используется та же модель `tamada` с коротким промптом из `classifier-prompt.txt`.
