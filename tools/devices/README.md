# AI-TAMADA — Устройства (Этап 8)

## Архитектура

```text
[ Тамада ]
    │
    ▼
[ DeviceManager ]
    │
    ├─ HomeAssistantClient (REST API: http://homeassistant:8123)
    │   ├─ light.main_hall   (свет, диммируемый)
    │   ├─ light.stage       (свет сцены)
    │   ├─ light.ambient     (амбиент)
    │   ├─ switch.projector_power (питание проектора — critical)
    │   └─ lock.main_door    (замок — critical)
    │
    └─ MQTTClient (подписки на события)
        ├─ homeassistant/sensor/#
        └─ tamada/commands/#
```

## Состав

| Файл | Назначение |
|---|---|
| `homeassistant.py` | DeviceManager: HA REST + MQTT клиент, сценарии |
| `device_control.yaml` | JSON-схема инструмента + сценарии |

## Устройства

| Имя | Entity ID | Тип | Безопасность |
|---|---|---|---|
| light_main | light.main_hall | light (dim) | high |
| light_stage | light.stage | light (dim) | high |
| light_ambient | light.ambient | light (dim) | medium |
| socket_projector | switch.projector_power | switch | **critical** |
| door_main | lock.main_door | lock | **critical** |

## Настройка Home Assistant

1. Установить Home Assistant (HA OS на Raspberry Pi или HA Container)
2. Добавить интеграции:
   - MQTT (настроить брокер)
   - Hue/Zigbee (для умных ламп)
   - Shelly/Tuya (для розеток)
3. Создать Long-lived access token:
   - Профиль → Long-lived access tokens → Создать
   - Записать в `.env` как `HA_TOKEN`
4. Задать статические entity_id для всех устройств

## Сценарии

### Режим презентации
```python
mgr.presentation_mode()
# → light.main_hall: 20%
# → light.ambient: off
# → light.stage: 80%
```

### Конкурсный режим
```python
mgr.party_mode()
# → light.main_hall: 100%
# → light.stage: 100%
# → light.ambient: 50%
```

## Безопасность

- **Все устройства** — `affects_physical_world: true`, требуют подтверждения
- **door_main, socket_projector** — `security: critical` (двойное подтверждение)
- Гости не могут управлять устройствами (роль boss+)

## Зависимости

```
requests>=2.31
paho-mqtt>=1.6
```
