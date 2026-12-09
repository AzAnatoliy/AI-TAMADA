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

        # login/logout — без проверки токена (это точки входа)
        if path in ("/api/auth/login", "/api/auth/logout"):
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
        .personality { display: flex; gap: 8px; margin: 8px 0; flex-wrap: wrap; }
        .axis { background: #0f3460; padding: 4px 8px; border-radius: 4px; font-size: 12px; }
        .btn { background: #e94560; color: #fff; border: none; padding: 8px 16px; border-radius: 4px; cursor: pointer; }
        .btn:hover { background: #c73e54; }
        input, textarea { width: 100%; background: #0f3460; color: #fff; border: none; padding: 8px; border-radius: 4px; margin: 4px 0; box-sizing: border-box; }
        .slider-container { margin: 8px 0; }
        .slider-container label { font-size: 12px; }
        input[type="range"] { width: 100%; }
        .auth-bar { background: #0f3460; padding: 12px; border-radius: 4px; margin-bottom: 16px; }
        .auth-bar input { width: auto; margin: 0 4px; }
        .auth-bar .btn { margin-left: 4px; }
        .status { font-size: 12px; margin-left: 8px; }
    </style>
</head>
<body>
    <h1>👑 Tamada — Панель агентов</h1>

    <div class="auth-bar">
        <label>Имя пользователя: </label>
        <input type="text" id="username" placeholder="tsar_batyushka" value="tsar_batyushka">
        <button class="btn" onclick="login()">Войти</button>
        <button class="btn" onclick="logout()" style="background:#0f3460;">Выйти</button>
        <span id="auth-status" class="status"></span>
    </div>

    <div id="agents-list"></div>

    <div id="create-section" style="display:none;">
        <h2>Создать агента (требуется роль creator)</h2>
        <div class="agent-card">
            <input type="text" id="new-name" placeholder="Имя (например: Аналитик Пётр)">
            <textarea id="new-prompt" placeholder="System prompt — характер, роль, стиль речи"></textarea>

            <div class="slider-container">
                <label>Теплота: <span id="warmth-val">0.5</span></label>
                <input type="range" id="warmth" min="0" max="1" step="0.1" value="0.5" oninput="document.getElementById('warmth-val').textContent=this.value">
            </div>
            <div class="slider-container">
                <label>Формальность: <span id="formality-val">0.5</span></label>
                <input type="range" id="formality" min="0" max="1" step="0.1" value="0.5" oninput="document.getElementById('formality-val').textContent=this.value">
            </div>
            <div class="slider-container">
                <label>Юмор: <span id="humor-val">0.5</span></label>
                <input type="range" id="humor" min="0" max="1" step="0.1" value="0.5" oninput="document.getElementById('humor-val').textContent=this.value">
            </div>
            <div class="slider-container">
                <label>Уверенность: <span id="confidence-val">0.5</span></label>
                <input type="range" id="confidence" min="0" max="1" step="0.1" value="0.5" oninput="document.getElementById('confidence-val').textContent=this.value">
            </div>
            <div class="slider-container">
                <label>Эмпатия: <span id="empathy-val">0.5</span></label>
                <input type="range" id="empathy" min="0" max="1" step="0.1" value="0.5" oninput="document.getElementById('empathy-val').textContent=this.value">
            </div>

            <input type="text" id="new-dante" placeholder="Dante-канал (tamada_voice / conference / music_bg)" value="tamada_voice">

            <button class="btn" onclick="createAgent()">Создать агента</button>
        </div>
    </div>

    <script>
        function getToken() {
            return localStorage.getItem('tamada_session') || '';
        }
        function setToken(t) {
            if (t) localStorage.setItem('tamada_session', t);
            else localStorage.removeItem('tamada_session');
        }
        function authHeaders() {
            return {
                'Content-Type': 'application/json',
                'Authorization': 'Bearer ' + getToken(),
            };
        }

        async function login() {
            const username = document.getElementById('username').value;
            if (!username) { alert('Введите имя пользователя'); return; }
            try {
                const resp = await fetch('/api/auth/login', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({username: username}),
                });
                if (!resp.ok) {
                    const err = await resp.json();
                    alert('Ошибка входа: ' + (err.error || resp.status));
                    document.getElementById('auth-status').textContent = '✗ ' + (err.error || 'ошибка');
                    return;
                }
                const data = await resp.json();
                setToken(data.token);
                document.getElementById('auth-status').textContent = '✓ ' + data.user + ' (' + data.role + ')';
                loadAgents();
                // Показать форму создания только для creator/admin
                if (data.role === 'creator' || data.role === 'admin') {
                    document.getElementById('create-section').style.display = 'block';
                } else {
                    document.getElementById('create-section').style.display = 'none';
                }
            } catch (e) {
                document.getElementById('auth-status').textContent = '✗ Ошибка сети';
            }
        }

        async function logout() {
            try {
                await fetch('/api/auth/logout', {
                    method: 'POST',
                    headers: authHeaders(),
                });
            } catch (e) {}
            setToken('');
            document.getElementById('auth-status').textContent = '✗ Вы вышли';
            document.getElementById('agents-list').innerHTML = '';
            document.getElementById('create-section').style.display = 'none';
        }

        async function loadAgents() {
            if (!getToken()) {
                document.getElementById('auth-status').textContent = 'Сначала войдите';
                return;
            }
            try {
                const resp = await fetch('/api/agents', { headers: authHeaders() });
                if (resp.status === 401) {
                    document.getElementById('auth-status').textContent = '✗ Сессия истекла — войдите снова';
                    setToken('');
                    return;
                }
                const agents = await resp.json();
                const list = document.getElementById('agents-list');
                list.innerHTML = '<h2>Агенты (' + agents.length + ')</h2>';

                for (const agent of agents) {
                    const p = agent.personality;
                    const card = document.createElement('div');
                    card.className = 'agent-card';
                    card.innerHTML = `
                        <div class="agent-name">${agent.display_name} (${agent.id})</div>
                        <div class="personality">
                            <span class="axis">Теплота: ${p.warmth}</span>
                            <span class="axis">Формальность: ${p.formality}</span>
                            <span class="axis">Юмор: ${p.humor}</span>
                            <span class="axis">Уверенность: ${p.confidence}</span>
                            <span class="axis">Эмпатия: ${p.empathy}</span>
                        </div>
                        <div style="font-size: 12px; color: #888; margin: 4px 0;">
                            Канал: ${agent.voice.dante_channel} | Голос: ${agent.voice.speaker_wav}
                        </div>
                        <div style="font-size: 12px; margin: 4px 0;">
                            ${agent.system_prompt.substring(0, 100)}...
                        </div>
                        <button class="btn" onclick="speakAs('${agent.id}')">Произнести (нужна роль boss+)</button>
                    `;
                    list.appendChild(card);
                }
            } catch (e) {
                document.getElementById('auth-status').textContent = '✗ Ошибка сети';
            }
        }

        async function createAgent() {
            const name = document.getElementById('new-name').value;
            if (!name) { alert('Введите имя'); return; }

            const data = {
                name: name,
                display_name: name,
                system_prompt: document.getElementById('new-prompt').value,
                warmth: parseFloat(document.getElementById('warmth').value),
                formality: parseFloat(document.getElementById('formality').value),
                humor: parseFloat(document.getElementById('humor').value),
                confidence: parseFloat(document.getElementById('confidence').value),
                empathy: parseFloat(document.getElementById('empathy').value),
                dante_channel: document.getElementById('new-dante').value,
            };

            const resp = await fetch('/api/agents', {
                method: 'POST',
                headers: authHeaders(),
                body: JSON.stringify(data),
            });

            if (resp.ok) {
                alert('Агент создан!');
                loadAgents();
            } else if (resp.status === 401) {
                alert('Сессия истекла — войдите снова');
            } else if (resp.status === 403) {
                alert('Недостаточно прав — нужна роль creator');
            } else {
                const err = await resp.json();
                alert('Ошибка: ' + (err.error || resp.status));
            }
        }

        async function speakAs(agentId) {
            const text = prompt('Что сказать?');
            if (!text) return;

            const resp = await fetch(`/api/agents/${agentId}/speak`, {
                method: 'POST',
                headers: authHeaders(),
                body: JSON.stringify({text: text}),
            });

            if (resp.status === 403) {
                alert('Недостаточно прав — нужна роль boss+');
                return;
            }
            const result = await resp.json();
            alert(result.response || result.error);
        }

        // При загрузке: если есть сохранённый токен — пробуем загрузить агентов
        if (getToken()) {
            loadAgents();
            document.getElementById('auth-status').textContent = '✓ Восстановлена сессия';
            // Проверим роль, чтобы показать/скрыть форму создания
            fetch('/api/agents', { headers: authHeaders() }).then(r => {
                if (r.ok) {
                    // Токен валиден; покажем форму — если роль не creator, POST вернёт 403.
                    document.getElementById('create-section').style.display = 'block';
                } else if (r.status === 401) {
                    setToken('');
                    document.getElementById('auth-status').textContent = 'Сессия истекла — войдите';
                }
            });
        } else {
            document.getElementById('auth-status').textContent = 'Сначала войдите';
        }
    </script>
</body>
</html>"""


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
    panel = AgentPanel()
    print(f"Agent Panel: http://{panel.host}:{panel.port} (localhost only, auth required)")
    asyncio.run(panel.start())
