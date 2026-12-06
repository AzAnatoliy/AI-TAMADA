"""AI-TAMADA — Кэширующий клиент внешних API (Этап 11).

Конституция §9: Внешние API (Claude, OpenAI) — крайняя мера.
Конституция §11: Кэш + экономия токенов >80%.

Кэширует ответы внешних API в SQLite, чтобы не платить дважды за один запрос.
"""

from __future__ import annotations

import sqlite3
import json
import hashlib
import logging
import time
from typing import Optional
from pathlib import Path

logger = logging.getLogger("tamada.external_api")


class APICache:
    """Кэш для внешних API-запросов."""

    def __init__(self, db_path: str = "cache/api_cache.db", ttl_sec: int = 3600):
        self.db_path = db_path
        self.ttl_sec = ttl_sec
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS api_cache (
                    cache_key TEXT PRIMARY KEY,
                    provider TEXT,
                    model TEXT,
                    prompt TEXT,
                    response TEXT,
                    timestamp REAL,
                    tokens_used INTEGER DEFAULT 0,
                    cost_usd REAL DEFAULT 0
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_provider ON api_cache(provider)")

    def _make_key(self, provider: str, model: str, prompt: str, **params) -> str:
        """Создать ключ кэша."""
        data = f"{provider}:{model}:{prompt}:{json.dumps(params, sort_keys=True)}"
        return hashlib.sha256(data.encode()).hexdigest()

    def get(self, provider: str, model: str, prompt: str, **params) -> Optional[dict]:
        """Получить ответ из кэша, если не устарел."""
        key = self._make_key(provider, model, prompt, **params)
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT * FROM api_cache WHERE cache_key = ?", (key,)
            ).fetchone()

        if row and (time.time() - row["timestamp"] < self.ttl_sec):
            logger.info(f"Кэш HIT: {provider}/{model} (возраст {int(time.time()-row['timestamp'])}с)")
            return {
                "response": json.loads(row["response"]),
                "cached": True,
                "tokens_saved": row["tokens_used"],
                "cost_saved": row["cost_usd"],
            }

        logger.debug(f"Кэш MISS: {provider}/{model}")
        return None

    def set(self, provider: str, model: str, prompt: str, response: dict,
            tokens_used: int = 0, cost_usd: float = 0, **params):
        """Сохранить ответ в кэш."""
        key = self._make_key(provider, model, prompt, **params)
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT OR REPLACE INTO api_cache
                (cache_key, provider, model, prompt, response, timestamp, tokens_used, cost_usd)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                key, provider, model, prompt,
                json.dumps(response, ensure_ascii=False),
                time.time(),
                tokens_used, cost_usd,
            ))
        logger.info(f"Кэш сохранён: {provider}/{model} ({tokens_used} токенов)")

    def stats(self) -> dict:
        """Статистика кэша."""
        with sqlite3.connect(self.db_path) as conn:
            total = conn.execute("SELECT COUNT(*) FROM api_cache").fetchone()[0]
            total_tokens = conn.execute("SELECT COALESCE(SUM(tokens_used),0) FROM api_cache").fetchone()[0]
            total_cost = conn.execute("SELECT COALESCE(SUM(cost_usd),0) FROM api_cache").fetchone()[0]

        return {
            "total_entries": total,
            "total_tokens_saved": total_tokens,
            "total_cost_saved_usd": round(total_cost, 4),
        }


class ExternalAPIClient:
    """Кэширующий клиент для внешних API (Claude, OpenAI)."""

    # Цены за 1K токенов (USD, на момент написания)
    PRICING = {
        "anthropic": {
            "claude-3-5-sonnet": {"input": 0.003, "output": 0.015},
        },
        "openai": {
            "o1-preview": {"input": 0.015, "output": 0.060},
        },
    }

    def __init__(self, cache: APICache = None):
        self.cache = cache or APICache()

    async def call_anthropic(self, prompt: str, model: str = "claude-3-5-sonnet",
                             max_tokens: int = 4096) -> dict:
        """Вызвать Claude 3.5 Sonnet (с кэшем)."""
        # Проверка кэша
        cached = self.cache.get("anthropic", model, prompt, max_tokens=max_tokens)
        if cached:
            return cached

        # Реальный вызов
        import os, aiohttp
        api_key = os.environ.get("ANTHROPIC_API_KEY")
        if not api_key:
            return {"error": "ANTHROPIC_API_KEY не задан", "cached": False}

        headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        payload = {
            "model": model,
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": prompt}],
        }

        async with aiohttp.ClientSession() as session:
            async with session.post(
                "https://api.anthropic.com/v1/messages",
                headers=headers, json=payload, timeout=60
            ) as resp:
                data = await resp.json()

        # Подсчёт стоимости
        input_tokens = data.get("usage", {}).get("input_tokens", 0)
        output_tokens = data.get("usage", {}).get("output_tokens", 0)
        price = self.PRICING["anthropic"][model]
        cost = (input_tokens / 1000 * price["input"]) + (output_tokens / 1000 * price["output"])

        # Сохранение в кэш
        self.cache.set(
            "anthropic", model, prompt, data,
            tokens_used=input_tokens + output_tokens,
            cost_usd=cost,
            max_tokens=max_tokens,
        )

        data["cached"] = False
        data["cost_usd"] = cost
        return data

    async def call_openai(self, prompt: str, model: str = "o1-preview",
                          max_tokens: int = 4096) -> dict:
        """Вызвать OpenAI o1-preview (с кэшем)."""
        cached = self.cache.get("openai", model, prompt, max_tokens=max_tokens)
        if cached:
            return cached

        import os, aiohttp
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            return {"error": "OPENAI_API_KEY не задан", "cached": False}

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
        }

        async with aiohttp.ClientSession() as session:
            async with session.post(
                "https://api.openai.com/v1/chat/completions",
                headers=headers, json=payload, timeout=120
            ) as resp:
                data = await resp.json()

        usage = data.get("usage", {})
        total_tokens = usage.get("total_tokens", 0)
        price = self.PRICING["openai"][model]
        cost = (usage.get("prompt_tokens", 0) / 1000 * price["input"]) + \
               (usage.get("completion_tokens", 0) / 1000 * price["output"])

        self.cache.set(
            "openai", model, prompt, data,
            tokens_used=total_tokens, cost_usd=cost,
            max_tokens=max_tokens,
        )

        data["cached"] = False
        data["cost_usd"] = cost
        return data


if __name__ == "__main__":
    import asyncio, sys
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")

    client = ExternalAPIClient()

    # Статистика кэша
    stats = client.cache.stats()
    print("Статистика кэша:")
    print(f"  Записей: {stats['total_entries']}")
    print(f"  Токенов сэкономлено: {stats['total_tokens_saved']}")
    print(f"  Стоимость сэкономлена: ${stats['total_cost_saved_usd']}")
