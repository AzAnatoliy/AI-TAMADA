# AI-TAMADA — Зрение (Этап 7)

## Архитектура (Конституция §6)

```text
[ Камеры (RTSP/USB/ONVIF) ]
    │
    ▼
[ Agent DVR ]  — запись, детекция движения
    │
    ▼
[ YOLOv8s ]  — детекция объектов/событий (2 GB VRAM)
    │
    ├─ Не важное → пропустить
    └─ Важное (человек, животное) → Снимок
         │
         ▼
    [ Qwen2.5-VL 7B ]  — анализ сцены (5 GB VRAM)
         │
         ▼
    [ Тамада ]  — решение: объявить, предупредить, игнорировать
```

## Состав

| Файл | Назначение |
|---|---|
| `apps/vision/camera_pipeline.py` | Полный конвейер: захват → YOLO → VLM |
| `tools/camera/camera_snapshot.py` | Инструмент: снимок с камеры |
| `tools/camera/yolo_detect.py` | Инструмент: детекция объектов |
| `tools/camera/*.yaml` | JSON-схемы инструментов |

## Камеры по умолчанию

| ID | Название | URL |
|---|---|---|
| cam_1 | Главный зал | rtsp://192.168.1.50/stream1 |
| cam_2 | Сцена | rtsp://192.168.1.51/stream1 |
| cam_3 | Вход | rtsp://192.168.1.52/stream1 |

## Важные классы YOLO

- 0: person (человек) — главное событие
- 15: cat (кот)
- 16: dog (собака)
- Остальные классы — логируются, но не вызывают VLM

## Быстрый старт

```powershell
cd C:\AI-TAMADA
pip install opencv-python ultralytics requests

# Снимок с камеры 1
python tools/camera/camera_snapshot.py --camera cam_1

# Детекция объектов на снимке
python tools/camera/yolo_detect.py --image cache/snapshots/cam_1_xxx.jpg

# Полный цикл (захват → YOLO → VLM)
python apps/vision/camera_pipeline.py
```

## Agent DVR

Внешний сервис для записи камер. Настроить отдельно:
1. Скачать Agent DVR с [ispyconnect.com](https://www.ispyconnect.com)
2. Установить, добавить камеры (RTSP URLs)
3. Включить детекцию движения
4. API: `http://localhost:8090`

## Зависимости

```
opencv-python>=4.8
ultralytics>=8.1  # YOLOv8
requests>=2.31
torch>=2.0  # для YOLO
```
