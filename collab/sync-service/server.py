"""AI-TAMADA — Sync-Service: State Sync для синхронных презентаций (Этап 21).

Конституция §17: Принцип State Sync — синхронизируем СОСТОЯНИЕ
(номер слайда, позиция видео), а не стримим экран.
Трафик <5 Кбит/с, чёткая картинка.

Архитектура:
  [ Tamada / n8n ]
      │ WebSocket
      ▼
  [ Sync-Service (port 7890) ]
      │ │
      │ ├─ push_deck(deck_id, slide) → всем клиентам
      │ ├─ push_camera(camera_id) → всем клиентам
      │ ├─ push_video(video_id, position) → всем клиентам
      │ └─ lock_group(group) → заблокировать окна
      │
      ▼
  [ Electron Float Windows (Этап 13) ]
  [ PWA (Этап 15) ]
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass, field
from typing import Optional, Set
from pathlib import Path

logger = logging.getLogger("tamada.sync")


@dataclass
class SyncState:
    """Состояние синхронизации."""
    deck_id: str = "main"
    slide: int = 1
    video_id: Optional[str] = None
    video_position: float = 0
    camera_focus: Optional[str] = None
    locked_groups: list[str] = field(default_factory=list)
    timestamp: float = field(default_factory=time.time)


class SyncService:
    """Сервис синхронизации состояния.

    WebSocket-сервер на порту 7890.
    HTTP API на порту 7891 (для n8n и скилов).
    """

    def __init__(self, ws_port: int = 7890, http_port: int = 7891):
        self.ws_port = ws_port
        self.http_port = http_port
        self.state = SyncState()
        self._clients: Set = set()  # WebSocket клиенты
        self._state_history: list[dict] = []  # Для новых клиентов
        self._app = None

    async def start(self):
        """Запустить WebSocket и HTTP серверы."""
        from aiohttp import web, WSMsgType

        app = web.Application()
        app.router.add_get("/ws", self.ws_handler)
        app.router.add_post("/push", self.http_push)
        app.router.add_get("/state", self.http_get_state)
        app.router.add_get("/decks/{deck_id}/{slide}.png", self.serve_slide)

        runner = web.AppRunner(app)
        await runner.setup()

        ws_site = web.TCPSite(runner, "0.0.0.0", self.ws_port)
        http_site = web.TCPSite(runner, "0.0.0.0", self.http_port)

        await ws_site.start()
        await http_site.start()

        logger.info(f"Sync-Service: WS на {self.ws_port}, HTTP на {self.http_port}")

        # Держим сервер запущенным
        while True:
            await asyncio.sleep(3600)

    async def ws_handler(self, request):
        """WebSocket-обработчик для клиентов (Electron, PWA)."""
        from aiohttp import web, WSMsgType

        ws = web.WebSocketResponse()
        await ws.prepare(request)

        self._clients.add(ws)
        logger.info(f"Клиент подключён: {request.remote}, всего: {len(self._clients)}")

        # Отправить текущее состояние новому клиенту
        await ws.send_json({
            "type": "init",
            "state": self._state_to_dict(),
        })

        try:
            async for msg in ws:
                if msg.type == WSMsgType.TEXT:
                    data = json.loads(msg.data)
                    await self.handle_client_message(ws, data)
                elif msg.type == WSMsgType.ERROR:
                    logger.error(f"WS ошибка: {ws.exception()}")
        finally:
            self._clients.discard(ws)
            logger.info(f"Клиент отключён, осталось: {len(self._clients)}")

        return ws

    async def handle_client_message(self, ws, data: dict):
        """Обработка сообщений от клиентов."""
        msg_type = data.get("type")

        if msg_type == "register":
            role = data.get("role", "client")
            logger.info(f"Клиент зарегистрирован как {role}")

        elif msg_type == "request_state":
            await ws.send_json({
                "type": "state",
                "state": self._state_to_dict(),
            })

        elif msg_type == "widget_closed":
            widget_id = data.get("widget_id")
            logger.info(f"Виджет закрыт клиентом: {widget_id}")

    async def broadcast(self, message: dict):
        """Разослать сообщение всем клиентам."""
        msg_str = json.dumps(message, ensure_ascii=False)
        disconnected = set()

        for ws in self._clients:
            try:
                await ws.send_str(msg_str)
            except Exception:
                disconnected.add(ws)

        self._clients -= disconnected

    async def http_push(self, request):
        """HTTP API для push-команд (из n8n/скилов)."""
        from aiohttp import web

        data = await request.json()
        push_type = data.get("type")

        logger.info(f"Push: {push_type} from n8n/skill")

        if push_type == "deck":
            deck_id = data.get("deck_id", "main")
            slide = data.get("slide", 1)
            target = data.get("target", "@group:all")

            self.state.deck_id = deck_id
            self.state.slide = slide
            self.state.timestamp = time.time()

            await self.broadcast({
                "type": "push_deck",
                "deck_id": deck_id,
                "slide": slide,
                "target": target,
            })

            logger.info(f"Слайд {slide} из {deck_id} → {target}")

        elif push_type == "camera":
            camera = data.get("camera")
            target = data.get("target", "@group:all")
            mode = data.get("mode", "follow")

            self.state.camera_focus = camera
            self.state.timestamp = time.time()

            await self.broadcast({
                "type": "push_camera",
                "camera": camera,
                "target": target,
                "mode": mode,
            })

            logger.info(f"Камера {camera} → {target} (mode={mode})")

        elif push_type == "video":
            video_id = data.get("video_id")
            position = data.get("position", 0)
            target = data.get("target", "@group:all")

            self.state.video_id = video_id
            self.state.video_position = position
            self.state.timestamp = time.time()

            await self.broadcast({
                "type": "push_video",
                "video_id": video_id,
                "position": position,
                "target": target,
            })

        elif push_type == "lock":
            group = data.get("group")
            if group not in self.state.locked_groups:
                self.state.locked_groups.append(group)

            await self.broadcast({
                "type": "lock_group",
                "group": group,
            })

            logger.info(f"Группа заблокирована: {group}")

        elif push_type == "unlock":
            group = data.get("group")
            if group in self.state.locked_groups:
                self.state.locked_groups.remove(group)

            await self.broadcast({
                "type": "unlock_group",
                "group": group,
            })

        elif push_type == "widget":
            widget = data.get("widget")
            await self.broadcast({
                "type": "push_widget",
                "widget": widget,
            })

        elif push_type == "close_widget":
            widget_id = data.get("widget_id")
            await self.broadcast({
                "type": "close_widget",
                "widget_id": widget_id,
            })

        # Сохранить в историю
        self._state_history.append(self._state_to_dict())
        if len(self._state_history) > 100:
            self._state_history = self._state_history[-100:]

        from aiohttp import web
        return web.json_response({"success": True, "state": self._state_to_dict()})

    async def http_get_state(self, request):
        """Получить текущее состояние."""
        from aiohttp import web
        return web.json_response(self._state_to_dict())

    async def serve_slide(self, request):
        """Отдать PNG-слайд из кэша."""
        from aiohttp import web

        deck_id = request.match_info.get("deck_id")
        slide = request.match_info.get("slide")

        slide_path = Path(f"cache/decks/{deck_id}/{slide}.png")
        if slide_path.exists():
            return web.FileResponse(slide_path)

        return web.Response(status=404, text="Слайд не найден")

    def _state_to_dict(self) -> dict:
        return {
            "deck_id": self.state.deck_id,
            "slide": self.state.slide,
            "video_id": self.state.video_id,
            "video_position": self.state.video_position,
            "camera_focus": self.state.camera_focus,
            "locked_groups": self.state.locked_groups,
            "timestamp": self.state.timestamp,
        }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")

    service = SyncService()
    print(f"Sync-Service запускается: WS={service.ws_port}, HTTP={service.http_port}")
    asyncio.run(service.start())
