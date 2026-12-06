# AI-TAMADA — Инструменты и Скилы (Этап 10)

## Принцип (Конституция §13)

```text
┌───────────────────────────────────────────────┐
│ ИНСТРУМЕНТ (Tool)                            │
│ Атомарное действие                           │
│ pjlink_on.py (логика) + pjlink_on.yaml (схема) │
│ ~100 токенов на вызов                        │
└───────────────────┬───────────────────────────┘
                    │
┌───────────────────▼───────────────────────────┐
│ СКИЛ (Skill)                                 │
│ Сценарий = последовательность инструментов   │
│ presentation_start/skill.yaml                │
│ Триггер → Шаги → Результат                  │
│ ~300 токенов на вызов                        │
└───────────────────────────────────────────────┘
```

**Экономия:** генерация кода = ~1800 токенов → вызов скила = ~300 токенов (**83% экономии**).

## Фреймворк

| Файл | Назначение |
|---|---|
| `tools/tool_framework.py` | ToolRegistry + SkillExecutor |

### ToolRegistry
- Сканирует `tools/` на `.yaml`-схемы
- Регистрирует все инструменты
- `execute(name, **params)` → запускает команду

### SkillExecutor
- Сканирует `skills/` на `skill.yaml`
- `execute(name, **context)` → проходит шаги
- Каждый шаг = вызов инструмента
- `on_failure: abort` — прервать при ошибке

## Состав

### Инструменты (tools/)

| Категория | Инструменты |
|---|---|
| projector | pjlink_on, pjlink_off, pjlink_check, pjlink_switch_input |
| audio | dante_route, dante_check |
| camera | camera_snapshot, yolo_detect |
| devices | device_control |
| voice | tts_speak |
| collab | sync_push_deck, sync_push_camera |
| external | api_cache (Claude, OpenAI) |

### Скилы (skills/)

| Скил | Шаги |
|---|---|
| presentation_start | pjlink_on → pjlink_switch_input → device_control(dim) → sync_push_deck → tts_speak |
| contest_announce | device_control → tts_speak → sync_push_deck → sync_push_camera |

## Быстрый старт

```powershell
cd C:\AI-TAMADA
pip install pyyaml

# Тест фреймворка
python tools/tool_framework.py
# Выведет список инструментов и скилов

# Выполнить скил презентации
python -c "
from tools.tool_framework import SkillExecutor
executor = SkillExecutor()
result = executor.execute('presentation_start', projector_ip='192.168.1.100')
print(result)
"
```

## Создание нового инструмента

1. Создай `tools/<category>/<name>.py` с логикой
2. Создай `tools/<category>/<name>.yaml` со схемой:
   ```yaml
   name: <name>
   description: «Что делает»
   triggers: ["фраза 1", "фраза 2"]
   parameters:
     - name: param1
       type: string
       required: true
   security:
     affects_physical_world: false
     requires_confirmation: false
   execute:
     command: "python <name>.py --param1 {param1}"
   ```

## Создание нового скила

1. Создай `skills/<name>/skill.yaml`:
   ```yaml
   name: <name>
   triggers: ["фраза"]
   parameters:
     - name: param1
       type: string
   steps:
     - name: «Шаг 1»
       tool: <tool_name>
       params:
         param1: "{param1}"
       on_failure: abort
   ```

## Безопасность

- Все инструменты с `affects_physical_world: true` требуют подтверждения
- Скилы наследуют безопасность от своих шагов
- Физический мир (проектор, свет, замки) = role boss+
