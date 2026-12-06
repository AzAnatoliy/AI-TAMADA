# AI-TAMADA — Запись голоса и RVC-обучение (Этап 16)

## Архитектура (Конституция §18)

```text
[ Телефон (PWA) ]
    │ 30 сек записи
    ▼
[ POST /api/voice/upload ]
    │ webm → wav
    ▼
[ RVCTrainer ]
    │
    ├─ 1. Предобработка (нормализация, шумоподавление)
    ├─ 2. Извлечение pitch-признаков
    ├─ 3. Обучение RVC-модели (100 эпох)
    └─ 4. Регистрация модели для агента
         │
         ▼
[ users/<username>/rvc_model_<job_id>.pth ]
    │
    ▼
[ Голосовой тракт (Этап 6) может говорить голосом пользователя ]
```

## Состав

| Файл | Назначение |
|---|---|
| `tools/voice/rvc_trainer.py` | RVCTrainer: загрузка, обучение, регистрация |
| `pwa/app.js` → `uploadVoiceSample()` | Запись 30с, загрузка на сервер |

## Параметры обучения

| Параметр | Значение |
|---|---|
| Частота дискретизации | 48 kHz |
| Минимальная длительность | 10 сек |
| Максимальная длительность | 30 сек (Конституция §18) |
| Эпохи | 100 (быстрое обучение) |
| Batch size | 4 |
| Learning rate | 0.0001 |
| f0 метод | crepe (лучший для речи) |

## API

### Загрузка сэмпла
```python
trainer = RVCTrainer()
job = trainer.upload_sample(
    username="tsar_batyushka",
    audio_data=webm_bytes,
    filename="voice_sample.webm",
)
# → VoiceTrainingJob(id="abc123", status="pending")
```

### Обучение
```python
result = trainer.train(job.id)
# → VoiceTrainingJob(status="completed", model_path="users/tsar_batyushka/rvc_model_abc123.pth")
```

### Статус
```python
status = trainer.get_job_status(job.id)
# → {"id": "abc123", "status": "processing", "progress": 50}
```

## Интеграция

- **Вход:** PWA `pwa/app.js` → `uploadVoiceSample()` → POST `/api/voice/upload`
- **Обучение:** `rvc_trainer.py` → RVC-модель в `users/<username>/`
- **Использование:** Голосовой тракт (Этап 6) загружает модель для агента

## Зависимости

```
rvc-python>=1.0
ffmpeg (CLI, для конвертации webm → wav)
librosa>=0.10
scipy>=1.11
```
