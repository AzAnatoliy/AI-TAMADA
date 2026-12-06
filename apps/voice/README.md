# AI-TAMADA — Голосовой тракт (Этап 6)

## Архитектура (Конституция §5)

```text
[ Микрофон Behringer (ASIO) ]
    │  <10ms
    ▼
[ Silero VAD ]  — детекция речи
    │  ~50ms
    ▼
[ faster-whisper medium ]  — STT: речь → текст
    │  ~300ms (GPU) / ~800ms (CPU)
    ▼
[ LLM: tamada (Ollama) ]  — генерация ответа
    │  ~500ms
    ▼
[ XTTS v2 ]  — TTS: текст → речь (клонирование голоса)
    │  ~300ms
    ▼
[ RVC ]  — преобразование в голос Левитана/другого
    │  ~200ms
    ▼
[ Dante Virtual Soundcard ]  — вывод в микшер
    │  ~50ms
    ▼
[ Сетевой микшер (X32) → Акустика ]
```

**Итоговая задержка: 1-2 секунды**

## Состав

| Файл | Назначение |
|---|---|
| `voice_pipeline.py` | Полный конвейер: 7 этапов от ASIO до Dante |
| `config.yaml` | Параметры всех компонентов + агенты |

## Быстрый старт

```powershell
cd C:\AI-TAMADA\apps\voice

# Установка зависимостей
pip install sounddevice numpy torch torchaudio faster-whisper TTS rvc-python aiohttp

# Тест (5 секунд записи → ответ → вывод в Dante)
python voice_pipeline.py
```

## Компоненты

### 1. ASIO Ввод
- Устройство: Behringer (XLR/USB)
- Драйвер: ASIO (низкая задержка <10ms)
- Частота: 48 kHz, моно

### 2. Silero VAD
- Модель: silero_vad
- Порог: 0.5
- Минимум речи: 250ms
- Максимум тишины: 1500ms (конец фразы)

### 3. faster-whisper (STT)
- Модель: medium (баланс)
- Язык: ru
- Устройство: GPU (если доступен) или CPU
- Compute: int8 (быстро, мало памяти)

### 4. LLM (Ollama)
- Модель: tamada
- Температура: 0.3 (дворецкий — стабилен)
- Контекст: 8K

### 5. XTTS v2 (TTS)
- Модель: Coqui XTTS v2 (мультиязычный, клонирование)
- Speaker WAV: голосовой сэмпл агента
- Язык: ru

### 6. RVC (Клонирование голоса)
- Модель: RVC-модель агента (Левитан, Жванецкий, Анна)
- Метод: crepe (лучший для речи)
- Сдвиг тона: зависит от агента

### 7. Dante Вывод
- Устройство: Dante Virtual Soundcard
- Каналы: 1-2 (голос Тамады)
- См. Этап 5 (`tools/audio/`)

## Агенты (голоса)

| Агент | Speaker WAV | RVC-модель | f0_up_key |
|---|---|---|---|
| Левитан | `agents/levitan/voice_sample.wav` | `agents/levitan/rvc_model.pth` | -2 |
| Жванецкий | `agents/zhvanetsky/voice_sample.wav` | `agents/zhvanetsky/rvc_model.pth` | 0 |
| Анна | `agents/anna/voice_sample.wav` | `agents/anna/rvc_model.pth` | +4 |

## Целевые тайминги

| Этап | Цель (ms) | Максимум (ms) |
|---|---|---|
| ASIO захват | 200 | 300 |
| VAD | 50 | 100 |
| Whisper | 300 | 800 |
| LLM | 500 | 1000 |
| TTS | 300 | 500 |
| RVC | 200 | 400 |
| Dante вывод | 50 | 100 |
| **Итого** | **1600** | **3200** |

## Зависимости

```
sounddevice>=0.4.6
numpy>=1.24
torch>=2.0
torchaudio>=2.0
faster-whisper>=1.0
TTS>=0.22  # Coqui XTTS v2
rvc-python>=1.0
aiohttp>=3.9
```

## Интеграция

- **Вход:** Behringer ASIO → `voice_pipeline.py`
- **LLM:** Ollama API (`http://localhost:11434`) — Этап 1
- **Выход:** Dante Virtual Soundcard → Этап 5 (`tools/audio/`)
- **Агенты:** Этап 26 (`agents/`)
