# AI-TAMADA — Мульти-агентная панель (Этап 26)
# Веб-интерфейс для создания и управления виртуальными агентами.
# Запускается как отдельный сервис или встраивается в Open WebUI.

from __future__ import annotations

import asyncio
import logging
import json
from aiohttp import web

logger = logging.getLogger("tamada.agent_panel")


class AgentPanel:
    """Веб-панель управления агентами."""

    def __init__(self, port: int = 3002):
        self.port = port
        from agents.agent_manager import AgentManager
        self.manager = AgentManager()

    async def start(self):
        app = web.Application()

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
        site = web.TCPSite(runner, "0.0.0.0", self.port)
        await site.start()

        logger.info(f"Agent Panel: http://localhost:{self.port}")

        while True:
            await asyncio.sleep(3600)

    async def index(self, request):
        from aiohttp import web
        return web.Response(text=self._html(), content_type="text/html")

    async def list_agents(self, request):
        from aiohttp import web
        agents = [a.to_dict() for a in self.manager.list_agents()]
        return web.json_response(agents, ensure_ascii=False)

    async def get_agent(self, request):
        from aiohttp import web
        agent_id = request.match_info.get("agent_id")
        agent = self.manager.get_agent(agent_id)
        if not agent:
            return web.json_response({"error": "Не найден"}, status=404)
        return web.json_response(agent.to_dict(), ensure_ascii=False)

    async def create_agent(self, request):
        from aiohttp import web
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
        from aiohttp import web
        agent_id = request.match_info.get("agent_id")
        data = await request.json()

        success = self.manager.update_agent(agent_id, **data)
        return web.json_response({"success": success})

    async def delete_agent(self, request):
        from aiohttp import web
        agent_id = request.match_info.get("agent_id")
        success = self.manager.delete_agent(agent_id)
        return web.json_response({"success": success, "deactivated": True})

    async def speak_as_agent(self, request):
        from aiohttp import web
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
    </style>
</head>
<body>
    <h1>👑 Tamada — Панель агентов</h1>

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
        async function loadAgents() {
            const resp = await fetch('/api/agents');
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
                    <button class="btn" onclick="speakAs('${agent.id}')">Произнести</button>
                `;
                list.appendChild(card);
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
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify(data),
            });

            if (resp.ok) {
                alert('Агент создан!');
                loadAgents();
            } else {
                alert('Ошибка создания');
            }
        }

        async function speakAs(agentId) {
            const text = prompt('Что сказать?');
            if (!text) return;

            const resp = await fetch(`/api/agents/${agentId}/speak`, {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({text: text}),
            });

            const result = await resp.json();
            alert(result.response || result.error);
        }

        loadAgents();
    </script>
</body>
</html>"""


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
    panel = AgentPanel()
    print(f"Agent Panel: http://localhost:{panel.port}")
    asyncio.run(panel.start())
