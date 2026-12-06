# AI-TAMADA — Ollama (Мозг)

## Состав

| Файл | Назначение |
|---|---|
| `Modelfile.tamada` | Modelfile для **Тамада-Исполнителя** (Дворецкий). База: `qwen2.5:7b`. Содержит Протокол выживания + 5 Железных правил. |
| `Modelfile.tamada-coder` | Modelfile для **Тамада-Строителя** (Прораб). База: `qwen2.5-coder:7b`. SEARCH/REPLACE-режим. |
| `pull-models.sh` | Скрипт загрузки всех моделей и создания кастомных. |

## Запуск

```bash
# 1. Поднять Ollama через Docker
#    (из директории infra/)
docker compose up -d ollama

# 2. Загрузить модели
#    С хоста:
docker exec -it tamada-ollama bash /config/pull-models.sh

# 3. Проверить
ollama list
# Ожидаемый вывод:
#   NAME              SIZE     MODIFIED
#   tamada            5.0 GB   ...
#   tamada-coder      5.0 GB   ...
#   qwen2.5:7b        5.0 GB   ...
#   qwen2.5-coder:7b  5.0 GB   ...
#   qwen2.5vl:7b      5.0 GB   ...
#   nomic-embed-text  274 MB   ...
```

## Бюджет VRAM (RTX 3080, 10 GB)

| Модель | VRAM | Роль |
|---|---|---|
| `tamada` | 5.0 GB | Исполнитель — всегда в памяти |
| `tamada-coder` | 5.0 GB | Строитель — всегда в памяти |
| **Итого активных** | **10 GB** | **Максимум (2 модели)** |
| `qwen2.5vl:7b` | 5.0 GB | Vision — выгружает coder при запуске |
| `nomic-embed-text` | 274 MB | Эмбеддинги — всегда в памяти |

**Правило:** `OLLAMA_MAX_LOADED_MODELS=2` — одновременно не более 2 тяжёлых моделей.
Ollama выгружает/загружает за 2-4 секунды (см. Конституцию, §2).

## Тест

```bash
# Исполнитель
curl http://localhost:11434/api/generate -d '{
  "model": "tamada",
  "prompt": "Тамада, статус системы.",
  "stream": false
}'

# Строитель
curl http://localhost:11434/api/generate -d '{
  "model": "tamada-coder",
  "prompt": "Напиши функцию проверки PJLink-соединения.",
  "stream": false
}'
```
