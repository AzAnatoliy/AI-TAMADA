# AI-TAMADA — Ролевая модель (Этап 14)

## Роли (Конституция §15)

| Роль | Уровень | Права |
|---|---|---|
| **Гость** | 0 | Чат (чтение), камеры (просмотр), профиль, запись голоса |
| **Босс** | 1 | + Устройства, проектор, звук, свет, встречи, презентации |
| **Создатель** | 2 | + Полный доступ, создание агентов (Царь Батюшка) |
| **Админ** | 3 | + Управление пользователями, конфигурация, рестарт |

## Матрица прав

| Действие | Минимальная роль |
|---|---|
| chat.read | guest |
| chat.write | boss |
| camera.view | guest |
| device.control | boss |
| projector.control | boss |
| agent.create | creator |
| system.config | admin |
| user.manage | admin |

## Критические действия (двойное подтверждение)

| Действие | Минимальная роль |
|---|---|
| door.open | creator |
| door.close | creator |
| power.projector_cutoff | creator |
| system.shutdown | admin |

## Группы (Spaces)

| Тип | Описание | TTL |
|---|---|---|
| organizational | Постоянные (арена, отдел) | ∞ |
| event | Мероприятия (конкурс-2026) | ∞ |
| temporary | Временные | 24ч |

## Состав

| Файл | Назначение |
|---|---|
| `auth_manager.py` | AuthManager: пользователи, сессии, права, группы |
| `permissions.yaml` | Матрица прав, роли, группы по умолчанию |

## API

```python
from tools.auth.auth_manager import AuthManager

auth = AuthManager()

# Создать пользователя
auth.create_user("tsar_batyushka", "creator", «Царь Батюшка»)

# Проверить права
auth.check_permission("tsar_batyushka", "agent.create")  # True
auth.check_permission("guest_1", "device.control")       # False

# Сессия
token = auth.create_session("tsar_batyushka", ttl_hours=24)
user = auth.verify_session(token)
```
