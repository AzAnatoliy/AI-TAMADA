# 👑 AI-TAMADA

> **Конституция проекта «Тамада»** — автономная нервная система, дворецкий, прораб и ведущий в одном лице.
> Работает локально, управляет физическим миром (проектор, звук, свет, камеры), пишет и чинит свой код, проводит конференции и развлекает гостей виртуальными персонажами.

---

## 📋 О проекте

| | |
|---|---|
| **Версия** | 3.0 (Финальная, полная) |
| **Дата** | 6 декабря 2026 |
| **Заказчик** | Царь Батюшка |
| **Исполнитель** | Qwen (Прораб-Архитектор) |
| **Статус** | Готов к поэтапной реализации |

Полная архитектура описана в **[CONSTITUTION_v3.0.md](CONSTITUTION_v3.0.md)** — это библия, ТЗ и инструкция для ИИ-строителя.

---

## 🔧 Аппаратная база

| Компонент | Характеристики |
|---|---|
| **CPU** | Intel Xeon E5-2690 v3 (12C/24T) |
| **RAM** | 32 GB DDR4 |
| **GPU** | NVIDIA RTX 3080 (10 GB VRAM) |
| **Storage** | NVMe SSD |
| **Аудио ввод** | Behringer (XLR/USB) + ASIO |
| **Аудио вывод** | Dante Virtual Soundcard → сетевой микшер |
| **Проектор** | Epson Euphoria L2 (PJLink / ESC/VP21) |
| **ОС** | Windows 10 Pro + WSL2 + Docker |

---

## 🧠 Стек технологий

- **Ядро:** Ollama, Python 3.11, Node.js, Git, Docker Desktop + WSL2
- **ИИ:** Qwen2.5-Coder 7B, Qwen2.5-VL 7B, faster-whisper, XTTS v2, RVC, nomic-embed-text
- **Коллаборация:** Matrix Synapse, Element Web, LiveKit SFU, LiveKit Egress
- **Аудио/Видео:** Dante Virtual Soundcard, Agent DVR, YOLOv8s, OBS
- **Интерфейс:** Open WebUI, Electron, PWA (React/Vue)

---

## 🏗️ Структура проекта

```text
AI-TAMADA/
├── CONSTITUTION_v3.0.md   # Полная архитектура (библия проекта)
├── apps/                  # web-ui, voice, vision, projector, audio
├── orchestrator/          # n8n-workflows, routing-rules.yaml
├── infra/                 # docker-compose.yml, configs, backups
├── memory/                # knowledge-base, episodes.db, vectors (Qdrant)
├── procedures/            # how_to_*.md, patterns/*.yaml
├── tools/                 # projector/, audio/, camera/, chat/ (yaml + py)
├── skills/                # presentation_start/, contest_announce/
├── agents/                # levitan/, zhvanetsky/, anna/ (configs + voices)
├── collab/                # synapse, livekit, element, widgets, sync-service
├── users/                 # {username}/profile.json, avatar.jpg, voice_sample.wav
├── float-windows/         # Electron-приложение для плавающих окон
├── pwa/                   # Исходный код мобильного PWA
└── logs/ & cache/         # Логи, аудит, кэш внешних API
```

---

## ⚡ 5 Железных правил

1. **Сначала локально.** 80% задач решаются на своём железе. Облако — крайняя мера.
2. **Один раз решил — запомнил.** Повторных тупостей не бывает (4 уровня памяти).
3. **Токены — это кровь.** Вода, переписывание файлов и болтовня запрещены.
4. **Безопасность превыше удобства.** Физический мир — только через подтверждение.
5. **Откат всегда возможен.** Git — наша машина времени.

---

## 🚀 План внедрения

26 этапов, ~69 дней. Подробности — в [CONSTITUTION_v3.0.md, Часть IX, §22](CONSTITUTION_v3.0.md).

---

## 📜 Лицензия

MIT — см. [LICENSE](LICENSE).
