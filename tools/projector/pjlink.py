"""AI-TAMADA — Базовая библиотека PJLink.

Реализация протокола PJLink (Class 1) для управления проекторами по LAN.
Порт: 4352 (TCP).

Совместимость: Epson Euphoria L2, все PJLink-совместимые проекторы.

Ссылки:
- PJLink Class 1 Specification
- Конституция §7 (Управление проектором)
"""

from __future__ import annotations

import socket
import hashlib
from typing import Optional


# PJLink-команды (см. Конституцию §7)
COMMANDS = {
    "power_on": "%1POWR 1",
    "power_off": "%1POWR 0",
    "power_query": "%1POWR ?",
    "input_switch": "%1INPT",  # + номер входа
    "input_query": "%1INPT ?",
    "mute_on": "%1AVMT 31",
    "mute_off": "%1AVMT 30",
    "mute_query": "%1AVMT ?",
    "error_query": "%1ERST ?",
    "lamp_query": "%1LAMP ?",
    "name_query": "%1NAME ?",
    "manufacturer_query": "%1INF1 ?",
    "model_query": "%1INF2 ?",
    "info_query": "%1INFO ?",
}

# Входы Epson L2 (типичные)
INPUTS = {
    "RGB1": 11,
    "RGB2": 12,
    "VIDEO": 21,
    "SVIDEO": 22,
    "DIGITAL": 31,  # HDMI
    "LAN": 32,      # Сетевой вход (используется в сценарии презентации)
    "USB": 33,
}

DEFAULT_PORT = 4352
TIMEOUT_SEC = 5


class PJLinkError(Exception):
    """Ошибка PJLink-соединения."""
    pass


class PJLinkClient:
    """Клиент PJLink для одного проектора.

    Args:
        host: IP-адрес проектора (например, 192.168.1.100)
        port: TCP-порт (по умолчанию 4352)
        password: PJLink-пароль (если задан в проекторе)
        timeout: Таймаут соединения, секунды
    """

    def __init__(
        self,
        host: str,
        port: int = DEFAULT_PORT,
        password: Optional[str] = None,
        timeout: float = TIMEOUT_SEC,
    ):
        self.host = host
        self.port = port
        self.password = password
        self.timeout = timeout

    def _send_command(self, command: str) -> str:
        """Отправить PJLink-команду и вернуть ответ.

        Args:
            command: PJLink-команда (например, '%1POWR 1')

        Returns:
            Ответ проектора (например, 'OK', 'ERR1', 'ERR2', 'ERR3', 'ERR4')

        Raises:
            PJLinkError: При ошибке соединения или ответа
        """
        try:
            with socket.create_connection(
                (self.host, self.port), timeout=self.timeout
            ) as sock:
                sock.settimeout(self.timeout)
                # Читаем приветствие: 'PJLINK 0' или 'PJLINK 1 <digest>'
                greeting = sock.recv(1024).decode("ascii", errors="ignore").strip()

                if not greeting.startswith("PJLINK"):
                    raise PJLinkError(f"Неверное приветствие: {greeting}")

                parts = greeting.split()
                auth_mode = parts[1] if len(parts) > 1 else "0"

                # Аутентификация (если проектор требует пароль)
                if auth_mode == "1":
                    if not self.password:
                        raise PJLinkError(
                            "Проектор требует PJLink-пароль, но пароль не задан. "
                            "Задайте PROJECTOR_PJLINK_PASSWORD в .env"
                        )
                    digest_seed = parts[2] if len(parts) > 2 else ""
                    auth_digest = hashlib.md5(
                        (digest_seed + self.password).encode("ascii")
                    ).hexdigest()
                    # Отправляем команду с префиксом аутентификации
                    full_command = auth_digest + command + "\r"
                else:
                    full_command = command + "\r"

                sock.sendall(full_command.encode("ascii"))
                response = sock.recv(1024).decode("ascii", errors="ignore").strip()

                # Убираем префикс 'PJACK' или команду-эхо из ответа
                if response.startswith(command.split()[0]):
                    response = response[len(command.split()[0]):].strip()
                if response.startswith("="):
                    response = response[1:].strip()

                return response

        except socket.timeout:
            raise PJLinkError(f"Таймаут соединения с {self.host}:{self.port}")
        except ConnectionRefusedError:
            raise PJLinkError(
                f"Соединение отклонено {self.host}:{self.port}. "
                "Проверьте, что проектор включён и PJLink активирован в настройках сети."
            )
        except socket.gaierror:
            raise PJLinkError(f"Неверный IP-адрес: {self.host}")
        except Exception as e:
            raise PJLinkError(f"Ошибка PJLink: {e}")

    def power_on(self) -> bool:
        """Включить проектор. Возвращает True при успехе."""
        resp = self._send_command(COMMANDS["power_on"])
        if resp == "OK":
            return True
        raise PJLinkError(f"Не удалось включить: {resp}")

    def power_off(self) -> bool:
        """Выключить проектор. Возвращает True при успехе."""
        resp = self._send_command(COMMANDS["power_off"])
        if resp == "OK":
            return True
        raise PJLinkError(f"Не удалось выключить: {resp}")

    def get_power_status(self) -> str:
        """Запросить статус питания.

        Returns:
            'on' | 'off' | 'cooling' | 'warmup' | 'unavailable'
        """
        resp = self._send_command(COMMANDS["power_query"])
        status_map = {"1": "on", "0": "off", "2": "cooling", "3": "warmup"}
        return status_map.get(resp, f"unknown({resp})")

    def switch_input(self, input_name: str) -> bool:
        """Переключить вход проектора.

        Args:
            input_name: Имя входа из словаря INPUTS ('RGB1', 'DIGITAL', 'LAN', и т.д.)
        """
        input_num = INPUTS.get(input_name.upper())
        if input_num is None:
            raise PJLinkError(
                f"Неизвестный вход: {input_name}. Доступные: {list(INPUTS.keys())}"
            )
        resp = self._send_command(f"{COMMANDS['input_switch']} {input_num}")
        if resp == "OK":
            return True
        raise PJLinkError(f"Не удалось переключить вход на {input_name}: {resp}")

    def get_input(self) -> str:
        """Запросить текущий вход."""
        resp = self._send_command(COMMANDS["input_query"])
        # Ответ: 'RG1', 'RG2', 'VID', 'SG1', 'DG1', 'LAN', 'USB' и т.д.
        reverse_map = {v: k for k, v in INPUTS.items()}
        # Нормализуем ответ (PJLink возвращает буквенный код)
        return resp

    def get_errors(self) -> dict:
        """Запросить статус ошибок (fan, lamp, temp, cover, filter, other).

        Returns:
            Dict с ключами 'fan', 'lamp', 'temp', 'cover', 'filter', 'other'.
            Значения: 'ok' или 'error'.
        """
        resp = self._send_command(COMMANDS["error_query"])
        # Ответ: 6 символов (0=ok, 1=error, 2=warning)
        keys = ["fan", "lamp", "temp", "cover", "filter", "other"]
        if len(resp) >= 6:
            return {
                k: ("ok" if v == "0" else "error" if v == "1" else "warning")
                for k, v in zip(keys, resp[:6])
            }
        return {k: "unknown" for k in keys}

    def get_name(self) -> str:
        """Запросить имя проектора."""
        return self._send_command(COMMANDS["name_query"])

    def get_model(self) -> str:
        """Запросить модель проектора."""
        return self._send_command(COMMANDS["model_query"])

    def is_reachable(self) -> bool:
        """Быстрая проверка доступности (без аутентификации)."""
        try:
            with socket.create_connection(
                (self.host, self.port), timeout=2
            ) as _:
                return True
        except Exception:
            return False
