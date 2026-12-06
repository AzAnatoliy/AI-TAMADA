# AI-TAMADA — Управление окнами, повестка, конкурс (Этапы 23-25)

## Этап 23: Управление окнами из чата

Команды вводятся в чат Matrix (через Tamada-Bot):

| Команда | Действие |
|---|---|
| `/push deck:12 @group:арена` | Слайд 12 всем в группе «арена» |
| `/push camera:cam_2 @room:планёрка follow` | Камера 2 в комнату «планёрка» (режим follow) |
| `/push video:video_id 00:01:23 @group:all` | Видео на позиции 1:23 всем |
| `/lock @group:guests` | Заблокировать окна гостей |
| `/unlock @group:guests` | Разблокировать |
| `/close camera-1` | Закрыть виджет камеры |
| `/focus deck` | Перевести фокус на презентацию |

Файл: `collab/window_manager.py` — парсер команд + вызов Sync-Service.

## Этап 24: Повестка / Таймер / Протокол

Файл: `tools/meeting/agenda_manager.py`

- **AgendaManager**: управление повесткой встречи
- **Таймер**: обратный отсчёт с уведомлениями (5 мин, 1 мин, истекло)
- **Протокол**: живая транскрипция → LLM-суммаризация в конце
- Сохранение протокола в `memory/protocols/<meeting_id>.json`

### API
```python
mgr = AgendaManager()

# Начать встречу
protocol = mgr.start_meeting(
    meeting_id="meeting_001",
    title="Планёрка декабря",
    agenda=[
        {"title": "Отчёт", "duration_min": 5, "presenter": "Босс"},
        {"title": "План", "duration_min": 10, "presenter": "Царь"},
    ],
)

# Перейти к следующему пункту
item = mgr.start_next_item()

# Таймер
status = mgr.get_timer_status()
# {"active": True, "item": "Отчёт", "remaining": "04:59", ...}

# Добавить запись в протокол
mgr.add_protocol_entry(«Отчёт готов», «Босс»)

# Завершить встречу (с LLM-суммаризацией)
result = await mgr.end_meeting(llm_summarize=True)
```

## Этап 25: Конкурсный режим

Скил: `skills/contest_mode/skill.yaml`

Полный сценарий конкурса (6 шагов):
1. **Свет:** полная яркость на сцену, приглушить зал
2. **Голос:** объявление Левитаном через Dante
3. **Слайды:** конкурсный слайд на все экраны
4. **Камера:** cam_2 (сцена) в режиме locked
5. **Блокировка:** окна гостей заблокированы
6. **Таймер:** обратный отсчёт конкурса

### Пост-действия (после конкурса)
- Разблокировка окон гостей
- Благодарность голосом Левитана

### Жванецкий (sidekick)
- Каждые 5 минут: ироничный комментарий через Dante канал `conference`
- Не мешает основному голосу (разные каналы)

## Инструменты

| Файл | Назначение |
|---|---|
| `collab/window_manager.py` | Парсер /push /lock /unlock /close команд |
| `tools/meeting/agenda_manager.py` | Повестка + таймер + протокол (LLM) |
| `tools/meeting/agenda_start_timer.yaml` | Схема: запустить таймер |
| `tools/collab/sync_lock.yaml` | Схема: заблокировать группу |
| `tools/collab/sync_unlock.yaml` | Схема: разблокировать группу |
| `skills/contest_mode/skill.yaml` | Полный сценарий конкурса |
