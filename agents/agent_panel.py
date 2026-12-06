"""AI-TAMADA — Мульти-агентная панель (Этап 26).

Веб-интерфейс для создания и управления виртуальными агентами.

Безопасность (исправлено после аудита):
- Слушает только на 127.0.0.1 (не 0.0.0.0)
- Auth middleware: проверка session token через AuthManager
- Создание/изменение/удаление агентов требует роль creator
- Произношение требует роль boss
"""

from __future__ import annotations

import asyncio
import logging
from aiohttp import web

logger = logging.getLogger("tamada.agent_panel")


class AgentPanel:
    """Веб-панель управления агентами."""

    def __init__(self, port: int = 3002, host: str = "127.0.0.1"):
        self.port = port
        self.host = host  # Только localhost!
        from agents.agent_manager import AgentManager
        self.manager = AgentManager()
        from tools.auth.auth_manager import AuthManager
        self.auth = AuthManager()

    @web.middleware
    async def auth_middleware(self, request, handler):
        """Проверка авторизации для API эндпоинтов."""
        path = request.path

        # UI (GET /) — без авторизации (статика)
        if path == "/" and request.method == "GET":
            return await handler(request)

        # Все /api/ эндпоинты требуют токен
        if path.startswith("/api/"):
            auth_header = request.headers.get("Authorization", "")
            token = None
            if auth_header.startswith("Bearer "):
                token = auth_header[7:]
            elif auth_header.startswith("token "):
                token = auth_header[6:]

            if not token:
                return web.json_response(
                    {"error": "Требуется Authorization: Bearer <token>"},
                    status=401
                )

            user = self.auth.verify_session(token)
            if not user:
                return web.json_response(
                    {"error": "Сессия недействительна или истекла"},
                    status=401
                )

            # Сохраняем пользователя в request
            request["user"] = user

        return await handler(request)

    def _require_role(self, request, allowed_roles: list[str]):
        """Проверить роль пользователя. Возвращает (user, error_response)."""
        user = request.get("user")
        if not user:
            return None, web.json_response({"error": "Не авторизован"}, status=401)
        if not self.auth.check_role(user.username, allowed_roles):
            return None, web.json_response(
                {"error": f"Требуется роль: {allowed_roles}"},
                status=403
            )
        return user, None

    async def start(self):
        app = web.Application(middlewares=[self.auth_middleware])

        # API endpoints
        app.router.add_get("/api/agents", self.list_agents)
        app.router.add_get("/api/agents/{agent_id}", self.get_agent)
        app.router.add_post("/api/agents", self.create_agent)        # creator only
        app.router.add_put("/api/agents/{agent_id}", self.update_agent)  # creator only
        app.router.add_delete("/api/agents/{agent_id}", self.delete_agent)  # creator only
        app.router.add_post("/api/agents/{agent_id}/speak", self.speak_as_agent)  # boss+

        # Auth endpoints
        app.router.add_post("/api/auth/login", self.login)
        app.router.add_post("/api/auth/logout", self.logout)

        # UI
        app.router.add_get("/", self.index)

        runner = web.AppRunner(app)
        await runner.setup()
        # КРИТИЧНО: 127.0.0.1, не 0.0.0.0
        site = web.TCPSite(runner, self.host, self.port)
        await site.start()

        logger.info(f"Agent Panel: http://{self.host}:{self.port} (localhost only)")

        while True:
            await asyncio.sleep(3600)

    async def login(self, request):
        """Аутентификация: возвращает session token."""
        data = await request.json()
        username = data.get("username")
        # В реальной системе: проверка пароля. Здесь — заглушка.
        # Для production: добавить хеширование паролей (bcrypt).
        user = self.auth.get_user(username)
        if not user:
            return web.json_response({"error": "Пользователь не найден"}, status=404)
        token = self.auth.create_session(username, ttl_hours=24)
        return web.json_response({"token": token, "user": user.username, "role": user.role})

    async def logout(self, request):
        """Завершить сессию."""
        # В реальной системе: удалить token из БД
        return web.json_response({"success": True})

    async def index(self, request):
        return web.Response(text=self._html(), content_type="text/html")

    async def list_agents(self, request):
        agents = [a.to_dict() for a in self.manager.list_agents()]
        return web.json_response(agents, ensure_ascii=False)

    async def get_agent(self, request):
        agent_id = request.match_info.get("agent_id")
        agent = self.manager.get_agent(agent_id)
        if not agent:
            return web.json_response({"error": "Не найден"}, status=404)
        return web.json_response(agent.to_dict(), ensure_ascii=False)

    async def create_agent(self, request):
        # Требуется роль creator
        user, error = self._require_role(request, ["creator"])
        if error:
            return error

        from agents.agent_manager import Agent
        data = await request.json()

        agent = Agent(
            id=data.get("id") or data.get("name", "").lower().replace(" ", "_"),
            name=data.get("name", ""),
            display_name=data.get("display_name", data.get("name", "")),
            avatar=data.get("avatar", ""),
            warmth=data.get("warmth", 0.5),
            formality=data.get("formality", 0.5),
            humor=data.get("humor", 0.5),
            confidence=data.get("confidence", 0.5),
            empathy=data.get("empathy", 0.5),
            system_prompt=data.get("system_prompt", ""),
            speaker_wav=data.get("speaker_wav", ""),
            rvc_model=data.get("rvc_model", ""),
            f0_up_key=data.get("f0_up_key", 0),
            dante_channel=data.get("dante_channel", "tamada_voice"),
            allowed_rooms=data.get("allowed_rooms", []),
            allowed_tools=data.get("allowed_tools", []),
            allowed_skills=data.get("allowed_skills", []),
            created_by=user.username,
        )
        self.manager.create_agent(agent, created_by=user.username)
        return web.json_response(agent.to_dict(), ensure_ascii=False)

    async def update_agent(self, request):
        # Требуется роль creator
        user, error = self._require_role(request, ["creator"])
        if error:
            return error

        agent_id = request.match_info.get("agent_id")
        data = await request.json()
        success = self.manager.update_agent(agent_id, **data)
        return web.json_response({"success": success})

    async def delete_agent(self, request):
        # Требуется роль creator
        user, error = self._require_role(request, ["creator"])
        if error:
            return error

        agent_id = request.match_info.get("agent_id")
        success = self.manager.delete_agent(agent_id)
        return web.json_response({"success": success, "deactivated": True})

    async def speak_as_agent(self, request):
        # Требуется роль boss+
        user, error = self._require_role(request, ["boss"])
        if error:
            return error

        agent_id = request.match_info.get("agent_id")
        data = await request.json()
        text = data.get("text", "")
        room_id = data.get("room_id")
        result = await self.manager.speak_as_agent(agent_id, text, room_id)
        return web.json_response(result, ensure_ascii=False)

    def _html(self) -> str:
        return """<!DOCTYPE html>
<html lang="ru">
<head>
    <meta charset="UTF-8">
    <title>Tamada — Панель агентов</title>
    <style>
        body { font-family: sans-serif; background: #1a1a2e; color: #fff; margin: 20px; }
        h1 { color: #e94560; }
        .agent-card { background: #16213e; padding: 16px; margin: 8px 0; border-radius: 8px; }
        .agent-name { font-size: 18px; font-weight: bold; }
        .btn { background: #e94560; color: #fff; border: none; padding: 8px 16px; border-radius: 4px; cursor: pointer; }
        .btn:hover { background: #c73e54; }
        input, textarea { width: 100%; background: #0f3460; color: #fff; border: none; padding: 8px; border-radius: 4px; margin: 4px 0; }
    </style>
</head>
<body>
    <h1>Tamada — Панель агентов</h1>
    <p style="color:#888;">Авторизация: POST /api/auth/login {"username":"tsar_batyushka"} → token</p>
    <div id="agents-list"></div>
</body>
</html>"""


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
    panel = AgentPanel()
    print(f"Agent Panel: http://{panel.host}:{panel.port} (localhost only, auth required)")
    asyncio.run(panel.start())
