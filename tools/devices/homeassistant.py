"""AI-TAMADA — Библиотека управления устройствами через Home Assistant + MQTT (Этап 8).

Конституция §4: Интеграционный слой — MQTT, REST API, WebSockets.
Управление светом, розетками, замками через Home Assistant.

Зависимости:
- paho-mqtt (MQTT клиент)
- requests (HA REST API)
"""

from __future__ import annotations

import logging
import json
import requests
from typing import Optional

logger = logging.getLogger("tamada.devices")


# Конфигурация Home Assistant + MQTT
DEVICES_CONFIG = {
    "homeassistant": {
        "url": "http://homeassistant.local:8123",
        "token": "",  # Long-lived access token
        "token_env": "HA_TOKEN",
    },
    "mqtt": {
        "host": "homeassistant.local",
        "port": 1883,
        "username": "",
        "password": "",
        "password_env": "MQTT_PASSWORD",
    },
    # Устройства (entity_id в Home Assistant)
    "devices": {
        "light_main": {
            "entity_id": "light.main_hall",
            "type": "light",
            "dimmable": True,
            "security": "high",  # Физический мир — требует подтверждения
        },
        "light_stage": {
            "entity_id": "light.stage",
            "type": "light",
            "dimmable": True,
        },
        "light_ambient": {
            "entity_id": "light.ambient",
            "type": "light",
            "dimmable": True,
        },
        "socket_projector": {
            "entity_id": "switch.projector_power",
            "type": "switch",
            "security": "critical",  # Питание проектора — критично
        },
        "door_main": {
            "entity_id": "lock.main_door",
            "type": "lock",
            "security": "critical",
        },
    },
}


class HomeAssistantClient:
    """Клиент Home Assistant REST API."""

    def __init__(self, url: str = None, token: str = None):
        import os
        cfg = DEVICES_CONFIG["homeassistant"]
        self.url = (url or cfg["url"]).rstrip("/")
        self.token = token or os.environ.get(cfg["token_env"], cfg["token"])
        self.headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
        }

    def get_state(self, entity_id: str) -> Optional[dict]:
        """Получить состояние устройства."""
        try:
            resp = requests.get(
                f"{self.url}/api/states/{entity_id}",
                headers=self.headers, timeout=5
            )
            if resp.status_code == 200:
                return resp.json()
            logger.error(f"HA state {entity_id}: {resp.status_code}")
            return None
        except Exception as e:
            logger.error(f"HA state error: {e}")
            return None

    def call_service(self, domain: str, service: str, data: dict) -> bool:
        """Вызвать сервис Home Assistant."""
        try:
            resp = requests.post(
                f"{self.url}/api/services/{domain}/{service}",
                headers=self.headers, json=data, timeout=10
            )
            success = resp.status_code in (200, 201)
            logger.info(f"HA {domain}.{service}({data}): {resp.status_code}")
            return success
        except Exception as e:
            logger.error(f"HA service error: {e}")
            return False

    def turn_on(self, entity_id: str) -> bool:
        """Включить устройство."""
        domain = entity_id.split(".")[0]
        return self.call_service(domain, "turn_on", {"entity_id": entity_id})

    def turn_off(self, entity_id: str) -> bool:
        """Выключить устройство."""
        domain = entity_id.split(".")[0]
        return self.call_service(domain, "turn_off", {"entity_id": entity_id})

    def set_brightness(self, entity_id: str, brightness: int) -> bool:
        """Установить яркость (0-255)."""
        return self.call_service(
            "light", "turn_on",
            {"entity_id": entity_id, "brightness": brightness}
        )

    def dim_lights(self, entity_ids: list[str], percent: int) -> bool:
        """Приглушить свет (percent от 0 до 100)."""
        brightness = int(255 * percent / 100)
        success = True
        for eid in entity_ids:
            if not self.set_brightness(eid, brightness):
                success = False
        return success


class MQTTClient:
    """MQTT клиент для подписки на события устройств."""

    def __init__(self, host: str = None, port: int = None):
        import os
        cfg = DEVICES_CONFIG["mqtt"]
        self.host = host or cfg["host"]
        self.port = port or cfg["port"]
        self.username = cfg["username"]
        self.password = os.environ.get(cfg["password_env"], cfg["password"])
        self._client = None

    def connect(self) -> bool:
        """Подключиться к MQTT-брокеру."""
        try:
            import paho.mqtt.client as mqtt
            self._client = mqtt.Client()
            if self.username:
                self._client.username_pw_set(self.username, self.password)
            self._client.connect(self.host, self.port, 60)
            self._client.loop_start()
            logger.info(f"MQTT подключён: {self.host}:{self.port}")
            return True
        except Exception as e:
            logger.error(f"MQTT connect error: {e}")
            return False

    def publish(self, topic: str, payload: str | dict) -> bool:
        """Отправить сообщение."""
        if self._client is None:
            if not self.connect():
                return False
        if isinstance(payload, dict):
            payload = json.dumps(payload)
        self._client.publish(topic, payload)
        logger.info(f"MQTT publish: {topic} = {payload[:100]}")
        return True

    def subscribe(self, topic: str, callback):
        """Подписаться на топик."""
        if self._client is None:
            self.connect()
        self._client.subscribe(topic)
        self._client.on_message = lambda c, u, m: callback(m.topic, m.payload.decode())


class DeviceManager:
    """Менеджер устройств: объединяет HA и MQTT."""

    def __init__(self):
        self.ha = HomeAssistantClient()
        self.mqtt = MQTTClient()

    def get_device(self, name: str) -> Optional[dict]:
        """Получить конфигурацию устройства по имени."""
        return DEVICES_CONFIG["devices"].get(name)

    def control_device(self, name: str, action: str, **kwargs) -> bool:
        """Управление устройством.

        Args:
            name: Имя устройства (light_main, socket_projector, и т.д.)
            action: on, off, dim
            **kwargs: brightness (для dim)

        Returns:
            True при успехе
        """
        device = self.get_device(name)
        if not device:
            logger.error(f"Устройство не найдено: {name}")
            return False

        entity_id = device["entity_id"]

        if action == "on":
            return self.ha.turn_on(entity_id)
        elif action == "off":
            return self.ha.turn_off(entity_id)
        elif action == "dim":
            brightness = kwargs.get("brightness", 50)
            return self.ha.set_brightness(entity_id, brightness)
        elif action == "status":
            state = self.ha.get_state(entity_id)
            return state is not None
        else:
            logger.error(f"Неизвестное действие: {action}")
            return False

    def presentation_mode(self) -> bool:
        """Сценарий «Режим презентации».

        Приглушить свет в зале, выключить амбиент, оставить сцену.
        """
        self.ha.dim_lights(["light.main_hall"], 20)   # 20% в зале
        self.ha.turn_off("light.ambient")               # Выключить амбиент
        self.ha.dim_lights(["light.stage"], 80)         # 80% на сцене
        logger.info("Режим презентации активирован")
        return True

    def party_mode(self) -> bool:
        """Сценарий «Конкурс/Корпоратив» — яркий свет, музыка."""
        self.ha.dim_lights(["light.main_hall", "light.stage"], 100)
        self.ha.dim_lights(["light.ambient"], 50)
        logger.info("Конкурсный режим активирован")
        return True


if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")

    mgr = DeviceManager()

    # Тест: статус света
    state = mgr.ha.get_state("light.main_hall")
    if state:
        print(f"Главный свет: {state['state']}")
    else:
        print("Home Assistant недоступен")
        sys.exit(1)
