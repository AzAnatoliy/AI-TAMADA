"""AI-TAMADA — Управление окнами из чата (Этап 23).

Конституция §17: Push-команды из чата Matrix для управления окнами.
Команды: /push, /lock, /unlock, /close

Tamada-Bot парсит команды из сообщений Matrix и вызывает
Sync-Service (Этап 21) для push-команд окнам.
"""

from __future__ import annotations

import logging
import re
import json
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger("tamada.window_cmd")


# Регулярные выражения для push-команд (Конституция §17)
COMMAND_PATTERNS = {
    # /push deck:12 @group:арена
    "push_deck": re.compile(
        r'/push\s+deck:(\d+)\s+(@group:\S+|@room:\S+|@user:\S+)',
        re.IGNORECASE
    ),
    # /push camera:1 @room:планёрка
    "push_camera": re.compile(
        r'/push\s+camera:(\w+)\s+(@group:\S+|@room:\S+|@user:\S+)(?:\s+(follow|free|locked))?',
        re.IGNORECASE
    ),
    # /push video:video_id 00:01:23 @group:all
    "push_video": re.compile(
        r'/push\s+video:(\S+)\s+(\d{2}:\d{2}:\d{2})\s+(@group:\S+|@room:\S+|@user:\S+)',
        re.IGNORECASE
    ),
    # /lock @group:guests
    "lock": re.compile(
        r'/lock\s+(@group:\S+|@room:\S+|@user:\S+)',
        re.IGNORECASE
    ),
    # /unlock @group:guests
    "unlock": re.compile(
        r'/unlock\s+(@group:\S+|@room:\S+|@user:\S+)',
        re.IGNORECASE
    ),
    # /close camera-1
    "close_widget": re.compile(
        r'/close\s+(\S+)',
        re.IGNORECASE
    ),
    # /focus deck (перевести фокус на презентацию)
    "focus": re.compile(
        r'/focus\s+(deck|camera|video|timer|protocol)',
        re.IGNORECASE
    ),
}


@dataclass
class WindowCommand:
    """Распарсенная команда управления окнами."""
    command: str          # push_deck, push_camera, lock, unlock, close_widget, focus
    params: dict          # Параметры команды
    target: Optional[str] = None  # @group:all, @room:планёрка, @user:имя


class CommandParser:
    """Парсер команд управления окнами из текста чата."""

    def parse(self, text: str) -> Optional[WindowCommand]:
        """Распарсить команду из текста.

        Returns:
            WindowCommand если найдена команда, иначе None
        """
        text = text.strip()
        if not text.startswith("/"):
            return None

        for cmd_name, pattern in COMMAND_PATTERNS.items():
            match = pattern.search(text)
            if match:
                return self._build_command(cmd_name, match)

        return None

    def _build_command(self, cmd_name: str, match: re.Match) -> WindowCommand:
        """Построить команду из match."""
        groups = match.groups()

        if cmd_name == "push_deck":
            return WindowCommand(
                command="push_deck",
                params={"slide": int(groups[0]), "deck_id": "main"},
                target=groups[1],
            )
        elif cmd_name == "push_camera":
            return WindowCommand(
                command="push_camera",
                params={
                    "camera": groups[0],
                    "mode": groups[2] or "follow",
                },
                target=groups[1],
            )
        elif cmd_name == "push_video":
            return WindowCommand(
                command="push_video",
                params={
                    "video_id": groups[0],
                    "position": self._parse_timecode(groups[1]),
                },
                target=groups[2],
            )
        elif cmd_name == "lock":
            return WindowCommand(
                command="lock",
                params={},
                target=groups[0],
            )
        elif cmd_name == "unlock":
            return WindowCommand(
                command="unlock",
                params={},
                target=groups[0],
            )
        elif cmd_name == "close_widget":
            return WindowCommand(
                command="close_widget",
                params={"widget_id": groups[0]},
                target=None,
            )
        elif cmd_name == "focus":
            return WindowCommand(
                command="focus",
                params={"widget_type": groups[0]},
                target=None,
            )

        return None

    def _parse_timecode(self, tc: str) -> float:
        """00:01:23 → 83.0 секунд."""
        parts = tc.split(":")
        if len(parts) == 3:
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
        elif len(parts) == 2:
            return int(parts[0]) * 60 + int(parts[1])
        return 0.0


class WindowManager:
    """Менеджер окон: парсит команды и вызывает Sync-Service."""

    SYNC_SERVICE_URL = "http://localhost:7891/push"

    def __init__(self):
        self.parser = CommandParser()

    def process_message(self, text: str, sender: str, room_id: str) -> Optional[str]:
        """Обработать сообщение из чата.

        Если это команда /push, /lock, /unlock, /close — выполнить её.
        Иначе вернуть None (не команда).

        Returns:
            Ответное сообщение (результат выполнения) или None
        """
        cmd = self.parser.parse(text)
        if not cmd:
            return None

        logger.info(f"Команда от {sender}: {cmd.command} {cmd.params} → {cmd.target}")

        # Выполнение через Sync-Service
        import requests

        payload = {
            "type": cmd.command,
            "target": cmd.target or "@group:all",
            **cmd.params,
        }

        try:
            resp = requests.post(
                self.SYNC_SERVICE_URL, json=payload, timeout=5
            )
            result = resp.json()

            if result.get("success"):
                return self._format_success(cmd)
            else:
                return f"❌ Ошибка: {result.get('error', 'неизвестно')}"

        except Exception as e:
            logger.error(f"Sync-Service недоступен: {e}")
            return f"❌ Sync-Service недоступен: {e}"

    def _format_success(self, cmd: WindowCommand) -> str:
        """Форматировать ответ об успехе."""
        if cmd.command == "push_deck":
            return f"📊 Слайд {cmd.params['slide']} отправлен на {cmd.target}"
        elif cmd.command == "push_camera":
            return f"📷 Камера {cmd.params['camera']} → {cmd.target} (режим: {cmd.params['mode']})"
        elif cmd.command == "push_video":
            return f"🎥 Видео {cmd.params['video_id']} → {cmd.target}"
        elif cmd.command == "lock":
            return f"🔒 Окна {cmd.target} заблокированы"
        elif cmd.command == "unlock":
            return f"🔓 Окна {cmd.target} разблокированы"
        elif cmd.command == "close_widget":
            return f"✕ Виджет {cmd.params['widget_id']} закрыт"
        elif cmd.command == "focus":
            return f"🎯 Фокус переведён на {cmd.params['widget_type']}"
        return "✅ Готово"


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")

    mgr = WindowManager()

    # Тест парсинга
    tests = [
        "/push deck:12 @group:арена",
        "/push camera:cam_2 @room:планёрка follow",
        "/lock @group:guests",
        "/close camera-1",
        "Привет, Тамада!",  # Не команда
    ]

    for test in tests:
        print(f"\nТекст: {test}")
        cmd = mgr.parser.parse(test)
        if cmd:
            print(f"  Команда: {cmd.command} {cmd.params} → {cmd.target}")
        else:
            print("  Не команда")
