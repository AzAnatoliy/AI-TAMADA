"""AI-TAMADA — Tamada-Bot: Matrix Application Service (Этап 19).

Tamada-Bot — это Application Service для Matrix Synapse.
Читает сообщения из комнат, маршрутизирует их в n8n (Дирижор),
и отправляет ответы обратно в Matrix.

Конституция §16: Matrix Synapse + Element Web (локально, без федерации).

Зависимости:
- matrix-bot-api / matrix-nio (Python Matrix SDK)
- aiohttp (HTTP-клиент для n8n и Ollama)
"""

from __future__ import annotations

import asyncio
import logging
import json
import os
from typing import Optional

logger = logging.getLogger("tamada.bot")


# Конфигурация бота
BOT_CONFIG = {
    "homeserver": os.environ.get("MATRIX_HOMESERVER", "http://synapse:8008"),
    "as_token": os.environ.get("TAMADA_BOT_AS_TOKEN", ""),
    "bot_user": "@tamada:tamada.local",
    "listen_port": 8091,
    "n8n_webhook": os.environ.get("N8N_HOST", "http://n8n:5678") + "/webhook/tamada",
    "ollama_host": os.environ.get("OLLAMA_HOST", "http://ollama:11434"),
    "default_model": "tamada",
}


# Виртуальные агенты (Конституция §14)
VIRTUAL_AGENTS = {
    "levitan": {
        "user_id": "@levitan:tamada.local",
        "display_name": «Юрий Левитан (ведущий)",
        "avatar": "agents/levitan/avatar.png",
        "model": "tamada",
        "system_prompt": «Ты — Юрий Левитан, легендарный диктор. Говоришь торжественно, мощно, с пафосом. Объявляешь мероприятия, конкурсы, торжественные моменты.",
    },
    "zhvanetsky": {
        "user_id": "@zhvanetsky:tamada.local",
        "display_name": «Михаил Жванецкий (комментатор)",
        "avatar": "agents/zhvanetsky/avatar.png",
        "model": "tamada",
        "system_prompt": «Ты — Михаил Жванецкий. Ироничный, философский, наблюдаешь за конкурсами и комментируешь с юмором. Краткие, меткие фразы.",
    },
    "anna": {
        "user_id": "@anna:tamada.local",
        "display_name": «Секретарь Анна",
        "avatar": "agents/anna/avatar.png",
        "model": "tamada",
        "system_prompt": «Ты — Анна, секретарь. Следишь за таймингом, ведешь протокол, напоминаешь о регламенте. Деловой, четкий стиль.",
    },
}


class TamadaBot:
    """Matrix Application Service — Tamada-Bot.

    Слушает события от Synapse (сообщения в комнатах),
    маршрутизирует в n8n, возвращает ответы.
    """

    def __init__(self, config: dict = None):
        self.config = config or BOT_CONFIG
        self.app = None
        self._setup_aiohttp()

    def _setup_aiohttp(self):
        from aiohttp import web
        self.app = web.Application()
        self.app.router.add_put("/_matrix/app/v1/transactions/{transaction_id}", self.handle_transaction)
        self.app.router.add_get("/_matrix/app/v1/users/{user_id}", self.handle_user_query)
        self.app.router.add_post("/send_message", self.send_message_api)
        logger.info(f"Tamada-Bot готов на порту {self.config['listen_port']}")

    async def handle_transaction(self, request):
        """Обработка транзакции событий от Synapse."""
        data = await request.json()
        events = data.get("events", [])

        for event in events:
            if event.get("type") == "m.room.message":
                await self.handle_message(event)

        from aiohttp import web
        return web.json_response({})

    async def handle_message(self, event: dict):
        """Обработка входящего сообщения."""
        room_id = event.get("room_id")
        sender = event.get("sender")
        content = event.get("content", {})
        body = content.get("body", "")

        # Игнорируем собственные сообщения
        if sender == self.config["bot_user"]:
            return
        # Игнорируем сообщения от виртуальных агентов
        for agent in VIRTUAL_AGENTS.values():
            if sender == agent["user_id"]:
                return

        logger.info(f"Сообщение от {sender} в {room_id}: {body[:50]}")

        # Маршрутизация в n8n
        response = await self.route_to_n8n(body, sender, room_id)

        # Отправка ответа в комнату
        if response:
            await self.send_matrix_message(room_id, response)

    async def route_to_n8n(self, message: str, sender: str, room_id: str) -> str:
        """Отправить сообщение в n8n webhook."""
        import aiohttp

        payload = {
            "message": message,
            "user": sender.replace("@", "").split(":")[0],
            "room_id": room_id,
            "source": "matrix",
        }

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.config["n8n_webhook"], json=payload, timeout=30
                ) as resp:
                    data = await resp.json()
                    return data.get("response", «")
        except Exception as e:
            logger.error(f"Ошибка n8n: {e}")
            return f"Ошибка обработки: {e}"

    async def send_matrix_message(self, room_id: str, text: str,
                                   agent: str = None):
        """Отправить сообщение в Matrix комнату."""
        import aiohttp

        # Если указан агент — отправляем от его имени
        sender_user = self.config["bot_user"]
        if agent and agent in VIRTUAL_AGENTS:
            sender_user = VIRTUAL_AGENTS[agent]["user_id"]

        # Получаем access token для пользователя
        token = self.config["as_token"]

        payload = {
            "msgtype": "m.text",
            "body": text,
        }

        import time
        txn_id = str(int(time.time() * 1000))

        url = f"{self.config['homeserver']}/_matrix/client/v3/rooms/{room_id}/send/m.room.message/{txn_id}"

        try:
            async with aiohttp.ClientSession() as session:
                async with session.put(
                    url,
                    json=payload,
                    headers={"Authorization": f"Bearer {token}"},
                    timeout=10
                ) as resp:
                    if resp.status == 200:
                        logger.info(f"Сообщение отправлено в {room_id}")
                    else:
                        logger.error(f"Ошибка отправки: {resp.status}")
        except Exception as e:
            logger.error(f"Ошибка Matrix: {e}")

    async def handle_user_query(self, request):
        """Запрос существования виртуального пользователя."""
        user_id = request.match_info.get("user_id")

        from aiohttp import web

        # Проверяем, это агент?
        for agent in VIRTUAL_AGENTS.values():
            if user_id == agent["user_id"]:
                return web.json_response({})  # Пользователь существует

        return web.json_response({"errcode": "M_NOT_FOUND"}, status=404)

    async def send_message_api(self, request):
        """HTTP API для отправки сообщений (из n8n/скилов)."""
        data = await request.json()
        room_id = data.get("room_id")
        text = data.get("text")
        agent = data.get("agent")

        await self.send_matrix_message(room_id, text, agent)

        from aiohttp import web
        return web.jsonResponse({"success": True})

    def run(self):
        """Запустить бот."""
        from aiohttp import web
        web.run_app(self.app, port=self.config["listen_port"])


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")

    bot = TamadaBot()
    print(f"Tamada-Bot запускается на порту {BOT_CONFIG['listen_port']}")
    print(f"Homeserver: {BOT_CONFIG['homeserver']}")
    print(f"Bot user: {BOT_CONFIG['bot_user']}")
    print(f"Агенты: {list(VIRTUAL_AGENTS.keys())}")

    bot.run()
