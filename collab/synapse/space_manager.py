"""AI-TAMADA — Управление группами/Spaces в Matrix (Этап 18).

Конституция §15:
- Группы (Spaces): Организационные, Мероприятия, Временные (TTL)
- Матрица прав: Гость видит только чат и камеры.

Создаёт Matrix Spaces и комнаты, управляет участниками.
"""

from __future__ import annotations

import logging
import json
import time
from typing import Optional
import asyncio

logger = logging.getLogger("tamada.spaces")


# Группы по умолчанию (Конституция §15)
DEFAULT_SPACES = {
    "arena": {
        "name": «Арена",
        "type": "organizational",
        "description": «Главная площадка. Все участники.",
        "alias": "#arena:tamada.local",
        "children": ["announce", "chat"],
    },
    "planerka": {
        "name": «Планёрка",
        "type": "organizational",
        "description": «Рабочие встречи.",
        "alias": "#planerka:tamada.local",
        "children": [],
    },
    "contest-2026": {
        "name": «Конкурс 2026",
        "type": "event",
        "description": «Мероприятие. Временная группа для конкурса.",
        "alias": "#contest-2026:tamada.local",
        "children": ["stage", "jury", "participants"],
        "ttl_hours": None,  # Event — без TTL
    },
}


class SpaceManager:
    """Управление группами (Spaces) в Matrix."""

    def __init__(self, homeserver: str, as_token: str):
        self.homeserver = homeserver
        self.as_token = as_token
        self._spaces: dict[str, dict] = {}  # space_id → {room_id, config}

    async def create_space(self, space_id: str, config: dict) -> str:
        """Создать Matrix Space (группу).

        Args:
            space_id: Локальный ID (например, 'arena')
            config: Конфигурация из DEFAULT_SPACES

        Returns:
            Matrix room_id созданного Space
        """
        import aiohttp

        # Создаём Space через Matrix API
        # Space — это комната с типом m.space
        payload = {
            "name": config["name"],
            "topic": config.get("description", ""),
            "preset": "private_chat",
            "room_alias_name": space_id,
            "creation_content": {
                "type": "m.space"
            },
            "initial_state": [
                {
                    "type": "m.room.join_rules",
                    "content": {"join_rule": "invite"}
                }
            ]
        }

        url = f"{self.homeserver}/_matrix/client/v3/createRoom"
        headers = {"Authorization": f"Bearer {self.as_token}"}

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(url, json=payload, headers=headers, timeout=10) as resp:
                    data = await resp.json()
                    room_id = data.get("room_id")

                    if room_id:
                        self._spaces[space_id] = {
                            "room_id": room_id,
                            "config": config,
                            "created_at": time.time(),
                        }
                        logger.info(f"Space создан: {space_id} → {room_id}")
                        return room_id

        except Exception as e:
            logger.error(f"Ошибка создания Space {space_id}: {e}")

        return None

    async def create_room_in_space(self, space_id: str, room_name: str,
                                    room_alias: str = None) -> Optional[str]:
        """Создать комнату внутри Space."""
        import aiohttp

        space = self._spaces.get(space_id)
        if not space:
            logger.error(f"Space не найден: {space_id}")
            return None

        payload = {
            "name": room_name,
            "preset": "private_chat",
            "room_alias_name": room_alias,
        }

        url = f"{self.homeserver}/_matrix/client/v3/createRoom"
        headers = {"Authorization": f"Bearer {self.as_token}"}

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(url, json=payload, headers=headers, timeout=10) as resp:
                    data = await resp.json()
                    room_id = data.get("room_id")

                    if room_id:
                        # Добавить комнату в Space
                        await self._add_child_to_space(space["room_id"], room_id)
                        logger.info(f"Комната {room_name} создана в Space {space_id}")
                        return room_id

        except Exception as e:
            logger.error(f"Ошибка создания комнаты: {e}")

        return None

    async def _add_child_to_space(self, space_room_id: str, child_room_id: str):
        """Добавить дочернюю комнату в Space."""
        import aiohttp
        import time

        url = (
            f"{self.homeserver}/_matrix/client/v3/rooms/{space_room_id}/"
            f"state/m.space.child/{child_room_id}"
        )
        headers = {"Authorization": f"Bearer {self.as_token}"}

        payload = {
            "via": ["tamada.local"],
            "suggested": False,
        }

        try:
            async with aiohttp.ClientSession() as session:
                async with session.put(url, json=payload, headers=headers, timeout=10):
                    pass
        except Exception as e:
            logger.error(f"Ошибка добавления в Space: {e}")

    async def invite_user_to_space(self, space_id: str, user_id: str):
        """Пригласить пользователя в Space."""
        import aiohttp

        space = self._spaces.get(space_id)
        if not space:
            return

        url = f"{self.homeserver}/_matrix/client/v3/rooms/{space['room_id']}/invite"
        headers = {"Authorization": f"Bearer {self.as_token}"}

        payload = {"user_id": user_id}

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(url, json=payload, headers=headers, timeout=10):
                    logger.info(f"Пользователь {user_id} приглашён в {space_id}")
        except Exception as e:
            logger.error(f"Ошибка приглашения: {e}")

    async def initialize_default_spaces(self):
        """Создать все Space по умолчанию."""
        for space_id, config in DEFAULT_SPACES.items():
            await self.create_space(space_id, config)

    def get_space(self, space_id: str) -> Optional[dict]:
        return self._spaces.get(space_id)

    def list_spaces(self) -> list[str]:
        return list(self._spaces.keys())


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")

    import os
    homeserver = os.environ.get("MATRIX_HOMESERVER", "http://localhost:8008")
    token = os.environ.get("TAMADA_BOT_AS_TOKEN", "")

    if not token:
        print("TAMADA_BOT_AS_TOKEN не задан")
        exit(1)

    mgr = SpaceManager(homeserver, token)

    print("Создание Spaces по умолчанию...")
    asyncio.run(mgr.initialize_default_spaces())

    print(f"\nСоздано Spaces: {mgr.list_spaces()}")
