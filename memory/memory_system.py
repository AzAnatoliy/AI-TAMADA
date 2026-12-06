"""AI-TAMADA — Четырёхуровневая память (Этап 9).

Конституция §12:
1. Рабочая — текущий диалог (контекст модели)
2. Эпизодическая (SQLite) — «Эту задачу решал вчера, вот так»
3. Семантическая (Qdrant) — поиск по смыслу (эмбеддинги)
4. Процедурная (Markdown/YAML) — готовые рецепты и шаблоны

Зависимости:
- sqlite3 (встроен в Python)
- qdrant-client (Qdrant)
- ollama (эмбеддинги через nomic-embed-text)
"""

from __future__ import annotations

import sqlite3
import json
import logging
import os
from datetime import datetime
from typing import Optional
from pathlib import Path

logger = logging.getLogger("tamada.memory")


# ============================================================
# УРОВЕНЬ 1: Рабочая память (контекст модели)
# ============================================================
class WorkingMemory:
    """Рабочая память — текущий диалог в контексте модели."""

    def __init__(self, max_messages: int = 20):
        self.messages: list[dict] = []
        self.max_messages = max_messages

    def add(self, role: str, content: str):
        """Добавить сообщение в контекст."""
        self.messages.append({"role": role, "content": content, "ts": datetime.now().isoformat()})
        if len(self.messages) > self.max_messages:
            self.messages = self.messages[-self.max_messages:]

    def get_context(self, system_prompt: str = None) -> list[dict]:
        """Получить контекст для отправки в LLM."""
        ctx = []
        if system_prompt:
            ctx.append({"role": "system", "content": system_prompt})
        for msg in self.messages:
            ctx.append({"role": msg["role"], "content": msg["content"]})
        return ctx

    def clear(self):
        self.messages.clear()

    def summarize_if_needed(self, threshold: int = 10) -> bool:
        """Если сообщений > threshold — пора суммаризовать (Конституция §11)."""
        return len(self.messages) > threshold


# ============================================================
# УРОВЕНЬ 2: Эпизодическая память (SQLite)
# ============================================================
class EpisodicMemory:
    """Эпизодическая память — что и когда делал."""

    def __init__(self, db_path: str = "memory/episodes.db"):
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS episodes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    task TEXT NOT NULL,
                    action TEXT NOT NULL,
                    result TEXT,
                    success INTEGER DEFAULT 0,
                    context_json TEXT,
                    tags TEXT
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_episodes_ts ON episodes(timestamp)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_episodes_tags ON episodes(tags)")

    def record(self, task: str, action: str, result: str = None,
               success: bool = False, context: dict = None, tags: list[str] = None):
        """Записать эпизод."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT INTO episodes (timestamp, task, action, result, success, context_json, tags)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                datetime.now().isoformat(),
                task, action, result,
                int(success),
                json.dumps(context, ensure_ascii=False) if context else None,
                ",".join(tags) if tags else None,
            ))
        logger.info(f"Эпизод записан: {task[:50]}")

    def search_by_tag(self, tag: str) -> list[dict]:
        """Поиск по тегу."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM episodes WHERE tags LIKE ? ORDER BY timestamp DESC LIMIT 20",
                (f"%{tag}%",)
            ).fetchall()
        return [dict(r) for r in rows]

    def get_recent(self, limit: int = 10) -> list[dict]:
        """Последние эпизоды."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM episodes ORDER BY timestamp DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]


# ============================================================
# УРОВЕНЬ 3: Семантическая память (Qdrant)
# ============================================================
class SemanticMemory:
    """Семантическая память — поиск по смыслу через эмбеддинги."""

    def __init__(self, qdrant_host: str = "http://localhost:6333",
                 collection: str = "tamada_memory",
                 ollama_host: str = "http://localhost:11434",
                 embed_model: str = "nomic-embed-text"):
        self.qdrant_host = qdrant_host
        self.collection = collection
        self.ollama_host = ollama_host
        self.embed_model = embed_model
        self._client = None
        self._init_collection()

    def _init_collection(self):
        """Создать коллекцию в Qdrant, если не существует."""
        try:
            from qdrant_client import QdrantClient
            from qdrant_client.models import Distance, VectorParams

            self._client = QdrantClient(url=self.qdrant_host)
            collections = self._client.get_collections().collections
            if not any(c.name == self.collection for c in collections):
                self._client.create_collection(
                    collection_name=self.collection,
                    vectors_config=VectorParams(size=768, distance=Distance.COSINE),
                )
                logger.info(f"Qdrant коллекция '{self.collection}' создана")
        except Exception as e:
            logger.warning(f"Qdrant недоступен ({e}), семантический поиск отключён")

    def _get_embedding(self, text: str) -> list[float]:
        """Получить эмбеддинг текста через Ollama."""
        import requests
        resp = requests.post(
            f"{self.ollama_host}/api/embeddings",
            json={"model": self.embed_model, "prompt": text},
            timeout=10,
        )
        return resp.json().get("embedding", [])

    def store(self, text: str, metadata: dict = None):
        """Сохранить фрагмент в семантическую память."""
        if self._client is None:
            return False

        try:
            from qdrant_client.models import PointStruct
            import uuid

            embedding = self._get_embedding(text)
            point_id = str(uuid.uuid4())
            self._client.upsert(
                collection_name=self.collection,
                points=[PointStruct(
                    id=point_id,
                    vector=embedding,
                    payload={"text": text, "ts": datetime.now().isoformat(), **(metadata or {})}
                )]
            )
            logger.info(f"Семантическая память: сохранено {point_id}")
            return True
        except Exception as e:
            logger.error(f"Ошибка сохранения в Qdrant: {e}")
            return False

    def search(self, query: str, limit: int = 5, threshold: float = 0.85) -> list[dict]:
        """Поиск по смыслу. Возвращает фрагменты с сходством >= threshold."""
        if self._client is None:
            return []

        try:
            embedding = self._get_embedding(query)
            results = self._client.search(
                collection_name=self.collection,
                query_vector=embedding,
                limit=limit,
            )
            return [
                {"text": r.payload.get("text", ""), "score": r.score, "payload": r.payload}
                for r in results if r.score >= threshold
            ]
        except Exception as e:
            logger.error(f"Ошибка поиска в Qdrant: {e}")
            return []


# ============================================================
# УРОВЕНЬ 4: Процедурная память (Markdown/YAML)
# ============================================================
class ProceduralMemory:
    """Процедурная память — готовые рецепты и шаблоны."""

    def __init__(self, procedures_dir: str = "procedures"):
        self.dir = Path(procedures_dir)
        self.dir.mkdir(parents=True, exist_ok=True)

    def add_recipe(self, name: str, content: str):
        """Добавить рецепт (how_to_*.md)."""
        path = self.dir / f"how_to_{name}.md"
        path.write_text(content, encoding="utf-8")
        logger.info(f"Рецепт сохранён: {path}")

    def get_recipe(self, name: str) -> Optional[str]:
        """Получить рецепт по имени."""
        path = self.dir / f"how_to_{name}.md"
        if path.exists():
            return path.read_text(encoding="utf-8")
        return None

    def list_recipes(self) -> list[str]:
        """Список всех рецептов."""
        return [f.stem.replace("how_to_", "") for f in self.dir.glob("how_to_*.md")]

    def add_pattern(self, name: str, pattern: dict):
        """Добавить YAML-шаблон."""
        import yaml
        path = self.dir / "patterns" / f"{name}.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.dump(pattern, allow_unicode=True), encoding="utf-8")
        logger.info(f"Шаблон сохранён: {path}")

    def get_pattern(self, name: str) -> Optional[dict]:
        """Получить YAML-шаблон."""
        import yaml
        path = self.dir / "patterns" / f"{name}.yaml"
        if path.exists():
            return yaml.safe_load(path.read_text(encoding="utf-8"))
        return None


# ============================================================
# ОБЪЕДИНЁННАЯ ПАМЯТЬ
# ============================================================
class MemorySystem:
    """Объединяет все 4 уровня памяти."""

    def __init__(self):
        self.working = WorkingMemory()
        self.episodic = EpisodicMemory()
        self.semantic = SemanticMemory()
        self.procedural = ProceduralMemory()

    def remember(self, task: str, action: str, result: str = None,
                 success: bool = False, tags: list[str] = None):
        """Запомнить эпизод + сохранить в семантическую для будущего поиска."""
        # Эпизодическая
        self.episodic.record(task, action, result, success, tags=tags)
        # Семантическая
        text = f"Задача: {task}\nДействие: {action}\nРезультат: {result}"
        self.semantic.store(text, metadata={"tags": tags, "success": success})

    def recall_similar(self, query: str) -> list[dict]:
        """Найти похожие задачи в прошлом (сходство > 0.85)."""
        return self.semantic.search(query, threshold=0.85)


if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")

    mem = MemorySystem()

    # Тест эпизодической памяти
    mem.remember(
        task="Включить проектор для презентации",
        action="pjlink_on(host=192.168.1.100)",
        result="Проектор включён",
        success=True,
        tags=["projector", "presentation"],
    )

    # Поиск
    results = mem.recall_similar("как включить проектор")
    print(f"\nНайдено похожих: {len(results)}")
    for r in results:
        print(f"  Сходство: {r['score']:.2f}, Текст: {r['text'][:80]}")

    # Последние эпизоды
    recent = mem.episodic.get_recent(5)
    print(f"\nПоследние эпизоды: {len(recent)}")
    for e in recent:
        print(f"  {e['timestamp']}: {e['task']}")
