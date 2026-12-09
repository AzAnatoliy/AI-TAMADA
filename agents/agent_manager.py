"""AI-TAMADA — Мульти-агентная система (Этап 26).

Конституция §14: Виртуальные персонажи.
Неограниченное количество ИИ-агентов через веб-панель.

Каждый агент имеет:
- Имя и Аватар
- Характер (5 осей 0-1): Теплота, Формальность, Юмор, Уверенность, Эмпатия
- Мнение (System Prompt)
- Голос (XTTS-сэмпл + RVC-модель)
- Права: доступ к комнатам, инструментам, скилам

Сценарий «Корпоратив»: Левитан открывает, Жванецкий оценивает, Анна ведёт протокол.
Все говорят разными голосами через разные Dante-каналы.

SECURITY FIX (P0): типографские кавычки « » заменены на ASCII " —
иначе Python падает с SyntaxError: invalid character '«' (U+00AB).
"""

from __future__ import annotations

import logging
import json
import time
from dataclasses import dataclass, field
from typing import Optional
from pathlib import Path
import sqlite3

logger = logging.getLogger("tamada.agents")


# 5 осей характера (Конституция §14)
PERSONALITY_AXES = {
    "warmth": {"label": "Теплота", "min": 0.0, "max": 1.0},
    "formality": {"label": "Формальность", "min": 0.0, "max": 1.0},
    "humor": {"label": "Юмор", "min": 0.0, "max": 1.0},
    "confidence": {"label": "Уверенность", "min": 0.0, "max": 1.0},
    "empathy": {"label": "Эмпатия", "min": 0.0, "max": 1.0},
}


@dataclass
class Agent:
    """Виртуальный персонаж."""
    id: str
    name: str
    display_name: str
    avatar: str = ""

    # Характер (5 осей 0-1)
    warmth: float = 0.5
    formality: float = 0.5
    humor: float = 0.5
    confidence: float = 0.5
    empathy: float = 0.5

    # Мнение / личность
    system_prompt: str = ""

    # Голос
    speaker_wav: str = ""   # XTTS-сэмпл
    rvc_model: str = ""     # RVC-модель
    f0_up_key: int = 0      # Сдвиг тона
    dante_channel: str = "tamada_voice"  # Канал вывода

    # Права
    allowed_rooms: list[str] = field(default_factory=list)
    allowed_tools: list[str] = field(default_factory=list)
    allowed_skills: list[str] = field(default_factory=list)

    # Метаданные
    created_at: float = field(default_factory=time.time)
    created_by: str = ""
    active: bool = True

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "display_name": self.display_name,
            "avatar": self.avatar,
            "personality": {
                "warmth": self.warmth,
                "formality": self.formality,
                "humor": self.humor,
                "confidence": self.confidence,
                "empathy": self.empathy,
            },
            "system_prompt": self.system_prompt,
            "voice": {
                "speaker_wav": self.speaker_wav,
                "rvc_model": self.rvc_model,
                "f0_up_key": self.f0_up_key,
                "dante_channel": self.dante_channel,
            },
            "permissions": {
                "rooms": self.allowed_rooms,
                "tools": self.allowed_tools,
                "skills": self.allowed_skills,
            },
            "created_at": self.created_at,
            "created_by": self.created_by,
            "active": self.active,
        }


class AgentManager:
    """Менеджер виртуальных агентов."""

    def __init__(self, agents_dir: str = "agents", db_path: str = "memory/agents.db"):
        self.agents_dir = Path(agents_dir)
        self.agents_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()
        self._init_default_agents()

    def _init_db(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS agents (
                    id TEXT PRIMARY KEY,
                    name TEXT,
                    display_name TEXT,
                    avatar TEXT,
                    warmth REAL,
                    formality REAL,
                    humor REAL,
                    confidence REAL,
                    empathy REAL,
                    system_prompt TEXT,
                    speaker_wav TEXT,
                    rvc_model TEXT,
                    f0_up_key INTEGER,
                    dante_channel TEXT,
                    allowed_rooms_json TEXT,
                    allowed_tools_json TEXT,
                    allowed_skills_json TEXT,
                    created_at REAL,
                    created_by TEXT,
                    active INTEGER
                )
            """)

    def _init_default_agents(self):
        """Создать агентов по умолчанию, если их нет."""
        defaults = [
            Agent(
                id="levitan",
                name="levitan",
                display_name="Юрий Левитан",
                warmth=0.3,
                formality=0.9,
                humor=0.1,
                confidence=0.9,
                empathy=0.5,
                system_prompt="Ты — Юрий Левитан, легендарный диктор. Говоришь торжественно, мощно, с пафосом. Объявляешь мероприятия, конкурсы, торжественные моменты. Каждое слово весомо.",
                speaker_wav="agents/levitan/voice_sample.wav",
                rvc_model="agents/levitan/rvc_model.pth",
                f0_up_key=-2,
                dante_channel="tamada_voice",
                allowed_skills=["presentation_start", "contest_announce", "contest_mode"],
            ),
            Agent(
                id="zhvanetsky",
                name="zhvanetsky",
                display_name="Михаил Жванецкий",
                warmth=0.6,
                formality=0.2,
                humor=0.95,
                confidence=0.7,
                empathy=0.6,
                system_prompt="Ты — Михаил Жванецкий. Ироничный, философский, наблюдаешь за конкурсами и комментируешь с юмором. Краткие, меткие фразы. Немного грустный, но добрый.",
                speaker_wav="agents/zhvanetsky/voice_sample.wav",
                rvc_model="agents/zhvanetsky/rvc_model.pth",
                f0_up_key=0,
                dante_channel="conference",  # Другой канал, не мешает основному голосу
                allowed_skills=[],
            ),
            Agent(
                id="anna",
                name="anna",
                display_name="Секретарь Анна",
                warmth=0.7,
                formality=0.8,
                humor=0.3,
                confidence=0.6,
                empathy=0.8,
                system_prompt="Ты — Анна, секретарь. Следишь за таймингом, ведешь протокол, напоминаешь о регламенте. Деловой, четкий стиль. Добрая, но настойчивая.",
                speaker_wav="agents/anna/voice_sample.wav",
                rvc_model="agents/anna/rvc_model.pth",
                f0_up_key=4,
                dante_channel="tamada_voice",
                allowed_skills=["agenda_start_timer"],
            ),
        ]

        for agent in defaults:
            existing = self.get_agent(agent.id)
            if not existing:
                self.create_agent(agent, created_by="system")

    def create_agent(self, agent: Agent, created_by: str = "") -> bool:
        """Создать нового агента."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT OR REPLACE INTO agents
                (id, name, display_name, avatar, warmth, formality, humor, confidence, empathy,
                 system_prompt, speaker_wav, rvc_model, f0_up_key, dante_channel,
                 allowed_rooms_json, allowed_tools_json, allowed_skills_json,
                 created_at, created_by, active)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                agent.id, agent.name, agent.display_name, agent.avatar,
                agent.warmth, agent.formality, agent.humor, agent.confidence, agent.empathy,
                agent.system_prompt, agent.speaker_wav, agent.rvc_model,
                agent.f0_up_key, agent.dante_channel,
                json.dumps(agent.allowed_rooms),
                json.dumps(agent.allowed_tools),
                json.dumps(agent.allowed_skills),
                agent.created_at, created_by or agent.created_by,
                int(agent.active),
            ))

        # Создать директорию агента
        agent_dir = self.agents_dir / agent.id
        agent_dir.mkdir(parents=True, exist_ok=True)

        # Сохранить конфигурацию в JSON
        config_path = agent_dir / "agent.json"
        config_path.write_text(
            json.dumps(agent.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        logger.info(f"Агент создан: {agent.id} ({agent.display_name})")
        return True

    def get_agent(self, agent_id: str) -> Optional[Agent]:
        """Получить агента по ID."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT * FROM agents WHERE id = ?", (agent_id,)
            ).fetchone()

        if not row:
            return None

        return Agent(
            id=row["id"],
            name=row["name"],
            display_name=row["display_name"],
            avatar=row["avatar"],
            warmth=row["warmth"],
            formality=row["formality"],
            humor=row["humor"],
            confidence=row["confidence"],
            empathy=row["empathy"],
            system_prompt=row["system_prompt"],
            speaker_wav=row["speaker_wav"],
            rvc_model=row["rvc_model"],
            f0_up_key=row["f0_up_key"],
            dante_channel=row["dante_channel"],
            allowed_rooms=json.loads(row["allowed_rooms_json"] or "[]"),
            allowed_tools=json.loads(row["allowed_tools_json"] or "[]"),
            allowed_skills=json.loads(row["allowed_skills_json"] or "[]"),
            created_at=row["created_at"],
            created_by=row["created_by"],
            active=bool(row["active"]),
        )

    def list_agents(self, active_only: bool = True) -> list[Agent]:
        """Список всех агентов."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            if active_only:
                rows = conn.execute("SELECT * FROM agents WHERE active = 1 ORDER BY name").fetchall()
            else:
                rows = conn.execute("SELECT * FROM agents ORDER BY name").fetchall()

        return [self._row_to_agent(r) for r in rows]

    def _row_to_agent(self, row: sqlite3.Row) -> Agent:
        return Agent(
            id=row["id"],
            name=row["name"],
            display_name=row["display_name"],
            avatar=row["avatar"],
            warmth=row["warmth"],
            formality=row["formality"],
            humor=row["humor"],
            confidence=row["confidence"],
            empathy=row["empathy"],
            system_prompt=row["system_prompt"],
            speaker_wav=row["speaker_wav"],
            rvc_model=row["rvc_model"],
            f0_up_key=row["f0_up_key"],
            dante_channel=row["dante_channel"],
            allowed_rooms=json.loads(row["allowed_rooms_json"] or "[]"),
            allowed_tools=json.loads(row["allowed_tools_json"] or "[]"),
            allowed_skills=json.loads(row["allowed_skills_json"] or "[]"),
            created_at=row["created_at"],
            created_by=row["created_by"],
            active=bool(row["active"]),
        )

    def update_agent(self, agent_id: str, **kwargs) -> bool:
        """Обновить поля агента."""
        allowed_fields = [
            "name", "display_name", "avatar", "warmth", "formality", "humor",
            "confidence", "empathy", "system_prompt", "speaker_wav", "rvc_model",
            "f0_up_key", "dante_channel", "active"
        ]

        updates = []
        values = []
        for k, v in kwargs.items():
            if k in allowed_fields:
                updates.append(f"{k} = ?")
                values.append(v)

        if not updates:
            return False

        values.append(agent_id)

        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                f"UPDATE agents SET {', '.join(updates)} WHERE id = ?",
                values
            )

        logger.info(f"Агент обновлён: {agent_id}")
        return True

    def delete_agent(self, agent_id: str) -> bool:
        """Деактивировать агента (не удаляем данные)."""
        return self.update_agent(agent_id, active=False)

    async def speak_as_agent(self, agent_id: str, text: str,
                              room_id: str = None) -> dict:
        """Произнести текст от имени агента.

        1. Генерация ответа с system_prompt агента через Ollama
        2. Синтез через XTTS с speaker_wav агента
        3. RVC-преобразование с rvc_model агента
        4. Вывод в dante_channel агента
        5. Отправка в Matrix от имени виртуального пользователя (Этап 19)
        """
        agent = self.get_agent(agent_id)
        if not agent:
            return {"error": f"Агент не найден: {agent_id}"}

        import aiohttp, os

        # 1. LLM-генерация с system_prompt агента
        ollama_host = os.environ.get("OLLAMA_HOST", "http://localhost:11434")

        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"{ollama_host}/api/generate",
                json={
                    "model": "tamada",
                    "system": agent.system_prompt,
                    "prompt": text,
                    "stream": False,
                    "options": {
                        "temperature": 0.3 + agent.humor * 0.4,  # Больше юмора → больше температуры
                        "num_predict": 2048,
                    },
                },
                timeout=60,
            ) as resp:
                data = await resp.json()
                response = data.get("response", "")

        # 2-4. TTS + RVC + Dante — через голосовой тракт (Этап 6)
        # В реальной системе: вызов VoicePipeline с конфигом агента
        logger.info(f"Агент {agent_id} говорит: {response[:100]}")

        # 5. Отправка в Matrix (через Tamada-Bot)
        if room_id:
            bot_url = os.environ.get("TAMADA_BOT_URL", "http://localhost:8091")
            async with aiohttp.ClientSession() as session:
                await session.post(
                    f"{bot_url}/send_message",
                    json={
                        "room_id": room_id,
                        "text": response,
                        "agent": agent_id,
                    },
                    timeout=10,
                )

        return {
            "agent": agent_id,
            "response": response,
            "dante_channel": agent.dante_channel,
            "success": True,
        }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")

    mgr = AgentManager()

    print("=== Агенты Тамады ===")
    for agent in mgr.list_agents():
        print(f"\n{agent.display_name} ({agent.id})")
        print(f"  Характер: warmth={agent.warmth}, formality={agent.formality}, "
              f"humor={agent.humor}, confidence={agent.confidence}, empathy={agent.empathy}")
        print(f"  Голос: {agent.speaker_wav}")
        print(f"  Канал: {agent.dante_channel}")
        print(f"  Скилы: {agent.allowed_skills}")
