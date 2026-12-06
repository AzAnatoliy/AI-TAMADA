"""AI-TAMADA — Библиотека управления Dante audio routing.

Dante Virtual Soundcard (DVS) выводит звук по сети в микшерный пульт
(Behringer X32/M32 и т.д.) по протоколу AES67.

Конституция §8: голос Тамады и аудио конференции идут по РАЗНЫМ Dante-каналам,
чтобы микшер мог их независимо обрабатывать (AEC, компрессия).

Зависимости:
- Dante Virtual Soundcard (установлена на сервере)
- pydante (опционально, для расширенного управления)
- qjackctl / pactl (для маршрутизации на стороне Linux/WSL2)
"""

from __future__ import annotations

import subprocess
import json
from dataclasses import dataclass, field
from typing import Optional


# Dante-каналы (Конституция §8)
# Каналы 1-2: голос Тамады (стерео)
# Каналы 3-4: аудио конференций (стерео)
# Каналы 5-6: музыка/фон (стерео)
# Каналы 7-8: резерв
DANTE_CHANNELS = {
    "tamada_voice": {"tx": 0, "rx": 0, "label": "Tamada Voice", "stereo": True},
    "conference": {"tx": 2, "rx": 2, "label": "Conference Audio", "stereo": True},
    "music_bg": {"tx": 4, "rx": 4, "label": "Background Music", "stereo": True},
    "reserved": {"tx": 6, "rx": 6, "label": "Reserved", "stereo": True},
}

# Настройки Dante (Конституция §8)
DANTE_CONFIG = {
    "sample_rate": 48000,  # 48 kHz
    "bit_depth": 24,       # 24 bit
    "latency_ms": 1,       # 1 ms latency
    "encoding": "pcm24",
}


@dataclass
class DanteRoute:
    """Описание маршрута Dante."""
    name: str
    source_channel: str  # Ключ из DANTE_CHANNELS
    dest_device: str     # IP или имя устройства в Dante Controller
    dest_channel: int    # Канал на приёмной стороне
    enabled: bool = True


class DanteManager:
    """Управление Dante-маршрутами.

    В реальной системе использует Dante Controller CLI или Dante API.
    Здесь — абстракция для n8n и скилов.
    """

    def __init__(self, dvs_host: str = "localhost"):
        self.dvs_host = dvs_host
        self.routes: list[DanteRoute] = []

    def route_voice(self, target_mixer_channel: int = 1) -> bool:
        """Маршрутизировать голос Тамады на канал микшера.

        Args:
            target_mixer_channel: Канал на микшере (1-based)

        Returns:
            True при успехе
        """
        # В реальной системе: Dante Controller CLI или Dante API
        # Здесь заглушка, которая логирует действие
        print(
            f"[Dante] Голос Тамады → микшер канал {target_mixer_channel} "
            f"(DVS tx={DANTE_CHANNELS['tamada_voice']['tx']})"
        )
        return True

    def route_conference(self, target_mixer_channel: int = 3) -> bool:
        """Маршрутизировать аудио конференции на канал микшера."""
        print(
            f"[Dante] Аудио конференции → микшер канал {target_mixer_channel} "
            f"(DVS tx={DANTE_CHANNELS['conference']['tx']})"
        )
        return True

    def route_music(self, target_mixer_channel: int = 5) -> bool:
        """Маршрутизировать фоновую музыку на канал микшера."""
        print(
            f"[Dante] Фоновая музыка → микшер канал {target_mixer_channel} "
            f"(DVS tx={DANTE_CHANNELS['music_bg']['tx']})"
        )
        return True

    def get_status(self) -> dict:
        """Получить статус Dante Virtual Soundcard."""
        return {
            "dvs_host": self.dvs_host,
            "sample_rate": DANTE_CONFIG["sample_rate"],
            "bit_depth": DANTE_CONFIG["bit_depth"],
            "latency_ms": DANTE_CONFIG["latency_ms"],
            "channels": DANTE_CHANNELS,
            "routes": [
                {
                    "name": r.name,
                    "source": r.source_channel,
                    "dest": f"{r.dest_device}:{r.dest_channel}",
                    "enabled": r.enabled,
                }
                for r in self.routes
            ],
        }

    def check_dvs_running(self) -> bool:
        """Проверить, запущена ли Dante Virtual Soundcard.

        На Windows проверяет процесс через tasklist.
        """
        try:
            result = subprocess.run(
                ["tasklist", "/FI", "IMAGENAME eq DVS.exe"],
                capture_output=True, text=True, timeout=5
            )
            return "DVS.exe" in result.stdout
        except Exception:
            return False

    def get_mixer_levels(self, channel: str = "tamada_voice") -> dict:
        """Получить уровни сигнала на канале.

        В реальной системе: OSC-запрос к микшеру (X32/M32).
        """
        # Заглушка
        return {
            "channel": channel,
            "level_db": -18.0,
            "clip": False,
            "mute": False,
        }
