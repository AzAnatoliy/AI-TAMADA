# AI-TAMADA — Самопочинка (Этап 12)

## Архитектура (Конституция §9)

```text
[ Uptime Kuma ]  — мониторинг (http://localhost:3001)
    │
    ▼ (сервис упал)
[ SelfHealer ]
    │
    ├─ 1. Чтение логов контейнера
    │     docker logs --tail 50 tamada-ollama
    │
    ├─ 2. LLM-анализ логов (tamada)
    │     «Проанализируй логи, определи причину, предложи действие»
    │
    ├─ 3. Перезапуск контейнера
    │     docker restart tamada-ollama
    │
    ├─ 4. Проверка VRAM (для GPU-сервисов)
    │     nvidia-smi --query-gpu=memory.used
    │
    ├─ 5. Повторная проверка здоровья
    │
    └─ Если не починено за 3 попытки
         → ОТЧЁТ ОБ ОШИБКЕ Царю Батюшке
```

## Состав

| Файл | Назначение |
|---|---|
| `self_heal.py` | SelfHealer: мониторинг, перезапуск, LLM-анализ, отчёты |

## Быстрый старт

```powershell
cd C:\AI-TAMADA\tools\system

# Отчёт о здоровье
python self_heal.py

# Вывод:
# Сервисов: 4/5 здоровы
# VRAM: {'total_mb': 10240, 'used_mb': 5200, 'free_mb': 5040}
# ✅ tamada-ollama: 23ms
# ❌ tamada-n8n: Connection refused
# Починка tamada-n8n...
# Результат: {'success': True, 'attempts': 1}
```

## Uptime Kuma

1. Открыть http://localhost:3001
2. Добавить мониторы (см. Этап 3, `docs/SETUP-STAGES-1-3.md`)
3. Настроить уведомления (Telegram, email)

## Логика работы

1. **Проверка:** `check_all()` опрашивает все сервисы по HTTP
2. **Сбой:** если сервис нездоров → `repair_service()`
3. **Цикл починки (до 3 раз):**
   - Чтение логов (docker logs)
   - LLM-анализ (Ollama tamada)
   - Перезапуск контейнера (docker restart)
   - Проверка VRAM (nvidia-smi)
   - Повторная проверка
4. **Провал:** если 3 попытки не помогли → `report_to_creator: True`

## Интеграция с n8n

n8n workflow может вызывать `self_heal.py` по расписанию (каждые 5 минут):
```yaml
# n8n cron workflow
trigger: every 5 minutes
action: python tools/system/self_heal.py --check-only
if unhealthy:
  action: python tools/system/self_heal.py --repair <service>
```

## Зависимости

```
requests>=2.31
docker (CLI)
nvidia-smi (CLI)
```
