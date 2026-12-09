# AI-TAMADA — Мульти-агентная панель (Этап 26)
# Веб-интерфейс для создания и управления виртуальными агентами.
# Запускается как отдельный сервис или встраивается в Open WebUI.
#
# SECURITY FIX (P0):
#   - Bind to 127.0.0.1 (was 0.0.0.0) — панель доступна только с localhost.
#     Для внешнего доступа ставьте reverse-proxy (nginx/caddy) с TLS + auth.
#   - Auth middleware на /api/* — требует env TAMADA_PANEL_TOKEN.
#     Все /api/* запросы должны содержать Authorization: Bearer <token>.
#     Если токен не задан — /api/* возвращает 503 (fail-safe).
#   - В HTML добавлено поле для ввода токена (хранится в localStorage).

from __future__ import annotations

import asyncio
import logging
import os
from aiohttp import web

logger = logging.getLogger("tamada.agent_panel")


class AgentPanel:
    """Веб-панель управления агентами."""

    def __init__(self, port: int = 3002):
        self.port = port
        from agents.agent_manager import AgentManager
        self.manager = AgentManager()
        # Токен для защиты API. Если не задан — /api/* отказывает (fail-safe).
        self.api_token = os.environ.get("TAMADA_PANEL_TOKEN")
        if not self.api_token:
            logger.warning(
                "TAMADA_PANEL_TOKEN не задан — /api/* эндпоинты будут возвращать 503. "
                "Задайте токен: export TAMADA_PANEL_TOKEN=$(openssl rand -hex 32)"
            )

    async def start(self):
        app = web.Application()
        app.middlewares.append(self._auth_middleware)

        # API endpoints
        app.router.add_get("/api/agents", self.list_agents)
        app.router.add_get("/api/agents/{agent_id}", self.get_agent)
        app.router.add_post("/api/agents", self.create_agent)
        app.router.add_put("/api/agents/{agent_id}", self.update_agent)
        app.router.add_delete("/api/agents/{agent_id}", self.delete_agent)
        app.router.add_post("/api/agents/{agent_id}/speak", self.speak_as_agent)

        # UI
        app.router.add_get("/", self.index)

        runner = web.AppRunner(app)
        await runner.setup()
        # FIX: bind to 127.0.0.1 only (was 0.0.0.0)
        site = web.TCPSite(runner, "127.0.0.1", self.port)
        await site.start()

        logger.info(f"Agent Panel: http://127.0.0.1:{self.port}")
        if self.api_token:
            logger.info("API auth: Bearer token (TAMADA_PANEL_TOKEN)")
        else:
            logger.warning("API auth: DISABLED (TAMADA_PANEL_TOKEN not set)")

        while True:
            await asyncio.sleep(3600)

    @web.middleware
    async def _auth_middleware(self, request, handler):
        """Проверка Bearer-токена для /api/* эндпоинтов."""
        if request.path.startswith("/api/"):
            if not self.api_token:
                return web.json_response(
                    {"error": "Панель не настроена: задайте TAMADA_PANEL_TOKEN"},
                    status=503,
                )
            auth = request.headers.get("Authorization", "")
            if not auth.startswith("Bearer "):
                return web.json_response(
                    {"error": "Не авторизован: ожидается Authorization: Bearer <token>"},
                    status=401,
                )
            token = auth[len("Bearer "):]
            if token != self.api_token:
                return web.json_response({"error": "Неверный токен"}, status=401)
        return await handler(request)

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
            created_by=data.get("created_by", "web_panel"),
        )

        self.manager.create_agent(agent, created_by="web_panel")
        return web.json_response(agent.to_dict(), ensure_ascii=False)

    async def update_agent(self, request):
        agent_id = request.match_info.get("agent_id")
        data = await request.json()

        success = self.manager.update_agent(agent_id, **data)
        return web.json_response({"success": success})

    async def delete_agent(self, request):
        agent_id = request.match_info.get("agent_id")
        success = self.manager.delete_agent(agent_id)
        return web.json_response({"success": success, "deactivated": True})

    async def speak_as_agent(self, request):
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
        .personality { display: flex; gap: 8px; margin: 8px 0; }
        .axis { background: #0f3460; padding: 4px 8px; border-radius: 4px; font-size: 12px; }
        .btn { background: #e94560; color: #fff; border: none; padding: 8px 16px; border-radius: 4px; cursor: pointer; }
        .btn:hover { background: #c73e54; }
        input, textarea { width: 100%; background: #0f3460; color: #fff; border: none; padding: 8px; border-radius: 4px; margin: 4px 0; }
        .slider-container { margin: 8px 0; }
        .slider-container label { font-size: 12px; }
        input[type="range"] { width: 100%; }
        .auth-bar { background: #0f3460; padding: 8px; border-radius: 4px; margin-bottom: 16px; }
        .auth-bar input { width: auto; margin: 0; }
    </style>
</head>
<body>
    <h1>👑 Tamada — Панель агентов</h1>
    <div class="auth-bar">
        <label>API токен: </label>
        <input type="password" id="api-token" placeholder="TAMADA_PANEL_TOKEN">
        <button class="btn" onclick="saveToken()">Сохранить</button>
        <span id="auth-status" style="font-size: 12px; margin-left: 8px;"></span>
    </div>

    <div id="agents-list"></div>

    <h2>Создать агента</h2>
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

    <script>
        function getToken() {
            return localStorage.getItem('tamada_token') || '';
        }
        function saveToken() {
            const t = document.getElementById('api-token').value;
            localStorage.setItem('tamada_token', t);
            document.getElementById('auth-status').textContent = t ? '✓ Сохранён' : '✗ Пустой';
            loadAgents();
        }
        function authHeaders() {
            return {
                'Content-Type': 'application/json',
                'Authorization': 'Bearer ' + getToken(),
            };
        }

        async function loadAgents() {
            try {
                const resp = await fetch('/api/agents', { headers: authHeaders() });
                if (resp.status === 401) {
                    document.getElementById('auth-status').textContent = '✗ Нужен токен';
                    return;
                }
                if (resp.status === 503) {
                    document.getElementById('auth-status').textContent = '✗ Сервер: TAMADA_PANEL_TOKEN не задан';
                    return;
                }
                const agents = await resp.json();
                document.getElementById('auth-status').textContent = '✓ OK';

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
                        <button class="btn" onclick="speakAs('${agent.id}')">Произнести</button>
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
                alert('Нужен API токен');
            } else {
                alert('Ошибка создания: ' + resp.status);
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

            const result = await resp.json();
            alert(result.response || result.error);
        }

        // При загрузке: подставить сохранённый токен
        document.getElementById('api-token').value = getToken();
        loadAgents();
    </script>
</body>
</html>"""


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
    panel = AgentPanel()
    print(f"Agent Panel: http://127.0.0.1:{panel.port}")
    asyncio.run(panel.start())
