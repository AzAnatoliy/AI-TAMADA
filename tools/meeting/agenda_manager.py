"""AI-TAMADA — Повестка, таймер и протокол (Этап 24).

Конституция §16: Запись встреч с авто-протоколом (LLM).

Управление повесткой встречи:
- Agenda: список пунктов с временем на каждый
- Timer: обратный отсчёт для каждого пункта
- Protocol: живой протокол (LLM-транскрипция встречи)
"""

from __future__ import annotations

import logging
import json
import time
import asyncio
from dataclasses import dataclass, field
from typing import Optional
from pathlib import Path

logger = logging.getLogger("tamada.agenda")


@dataclass
class AgendaItem:
    """Пункт повестки."""
    id: str
    title: str
    duration_sec: int          # Запланированная длительность
    presenter: Optional[str] = None
    status: str = "pending"     # pending, active, completed, skipped
    started_at: Optional[float] = None
    completed_at: Optional[float] = None
    protocol_entries: list[str] = field(default_factory=list)


@dataclass
class MeetingProtocol:
    """Протокол встречи."""
    meeting_id: str
    title: str
    started_at: float
    items: list[AgendaItem] = field(default_factory=list)
    transcripts: list[dict] = field(default_factory=list)  # {ts, speaker, text}
    ended_at: Optional[float] = None
    summary: Optional[str] = None  # LLM-суммаризация в конце


class AgendaManager:
    """Управление повесткой и таймером."""

    def __init__(self):
        self.current_meeting: Optional[MeetingProtocol] = None
        self.current_item: Optional[AgendaItem] = None
        self._timer_task: Optional[asyncio.Task] = None
        self._timer_remaining: int = 0
        self._on_timer_expire = None  # Callback когда время вышло

    def start_meeting(self, meeting_id: str, title: str,
                      agenda: list[dict]) -> MeetingProtocol:
        """Начать встречу с повесткой.

        Args:
            meeting_id: Уникальный ID встречи
            title: Название встречи
            agenda: Список пунктов [{title, duration_min, presenter}, ...]
        """
        protocol = MeetingProtocol(
            meeting_id=meeting_id,
            title=title,
            started_at=time.time(),
        )

        for i, item in enumerate(agenda):
            agenda_item = AgendaItem(
                id=f"item_{i+1}",
                title=item["title"],
                duration_sec=item.get("duration_min", 5) * 60,
                presenter=item.get("presenter"),
            )
            protocol.items.append(agenda_item)

        self.current_meeting = protocol
        logger.info(f"Встреча начата: {title} ({len(protocol.items)} пунктов)")
        return protocol

    def start_next_item(self) -> Optional[AgendaItem]:
        """Перейти к следующему пункту повестки."""
        if not self.current_meeting:
            return None

        # Завершить текущий пункт
        if self.current_item and self.current_item.status == "active":
            self.complete_current_item()

        # Найти следующий pending
        for item in self.current_meeting.items:
            if item.status == "pending":
                item.status = "active"
                item.started_at = time.time()
                self.current_item = item
                self._timer_remaining = item.duration_sec
                logger.info(f"Пункт начат: {item.title} ({item.duration_sec//60} мин)")

                # Запустить таймер
                asyncio.create_task(self._run_timer())

                return item

        return None  # Все пункты пройдены

    def complete_current_item(self) -> bool:
        """Завершить текущий пункт."""
        if not self.current_item:
            return False

        self.current_item.status = "completed"
        self.current_item.completed_at = time.time()
        logger.info(f"Пункт завершён: {self.current_item.title}")

        self.current_item = None
        self._stop_timer()

        return True

    async def _run_timer(self):
        """Обратный отсчёт для текущего пункта."""
        while self._timer_remaining > 0 and self.current_item:
            await asyncio.sleep(1)
            self._timer_remaining -= 1

            # Уведомлять за 5 минут и за 1 минуту
            if self._timer_remaining == 300:
                logger.info(f"⏰ Осталось 5 минут: {self.current_item.title}")
                await self._notify_timer("5 минут", self.current_item)
            elif self._timer_remaining == 60:
                logger.info(f"⏰ Осталась 1 минута: {self.current_item.title}")
                await self._notify_timer("1 минута", self.current_item)

        # Время вышло
        if self.current_item and self._timer_remaining <= 0:
            logger.info(f"⏰ Время истекло: {self.current_item.title}")
            await self._notify_timer("истекло", self.current_item)
            if self._on_timer_expire:
                self._on_timer_expire(self.current_item)

    async def _notify_timer(self, remaining: str, item: AgendaItem):
        """Уведомление о таймере (через Tamada-Bot в Matrix)."""
        # В реальной системе: отправка в Matrix через bot.py
        logger.info(f"Уведомление: {remaining} — {item.title}")

    def _stop_timer(self):
        self._timer_remaining = 0

    def get_timer_status(self) -> dict:
        """Получить статус таймера."""
        if not self.current_item:
            return {"active": False}

        mins, secs = divmod(self._timer_remaining, 60)
        return {
            "active": True,
            "item": self.current_item.title,
            "remaining": f"{mins:02d}:{secs:02d}",
            "remaining_sec": self._timer_remaining,
            "presenter": self.current_item.presenter,
        }

    def add_protocol_entry(self, text: str, speaker: str = None):
        """Добавить запись в протокол."""
        if not self.current_meeting:
            return

        entry = {
            "ts": time.time(),
            "speaker": speaker,
            "text": text,
            "item": self.current_item.id if self.current_item else None,
        }
        self.current_meeting.transcripts.append(entry)

        if self.current_item:
            self.current_item.protocol_entries.append(text)

    async def end_meeting(self, llm_summarize: bool = True) -> dict:
        """Завершить встречу и сгенерировать протокол.

        Args:
            llm_summarize: Сгенерировать LLM-суммаризацию протокола
        """
        if not self.current_meeting:
            return {"error": "Нет активной встречи"}

        self._stop_timer()

        # Завершить все активные пункты
        for item in self.current_meeting.items:
            if item.status == "active":
                item.status = "completed"
                item.completed_at = time.time()

        self.current_meeting.ended_at = time.time()

        # LLM-суммаризация
        if llm_summarize:
            self.current_meeting.summary = await self._llm_summarize()

        # Сохранить протокол
        protocol_path = self._save_protocol()

        result = {
            "meeting_id": self.current_meeting.meeting_id,
            "title": self.current_meeting.title,
            "duration_sec": int(self.current_meeting.ended_at - self.current_meeting.started_at),
            "items_total": len(self.current_meeting.items),
            "items_completed": sum(1 for i in self.current_meeting.items if i.status == "completed"),
            "transcripts_count": len(self.current_meeting.transcripts),
            "summary": self.current_meeting.summary,
            "protocol_path": str(protocol_path),
        }

        self.current_meeting = None
        self.current_item = None

        return result

    async def _llm_summarize(self) -> str:
        """Суммаризация протокола через локальную LLM."""
        import aiohttp
        import os

        ollama_host = os.environ.get("OLLAMA_HOST", "http://localhost:11434")

        # Подготовить текст протокола
        transcript_text = "\n".join(
            f"[{t['speaker'] or '?'}]: {t['text']}"
            for t in self.current_meeting.transcripts
        )

        prompt = f"""Сделай краткий протокол встречи "{self.current_meeting.title}".

Повестка:
{chr(10).join(f'{i+1}. {item.title}' for i, item in enumerate(self.current_meeting.items))}

Транскрипция:
{transcript_text[:3000]}

Сформируй протокол в формате:
1. Решения
2. Задачи (с ответственными)
3. Следующие шаги"""

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{ollama_host}/api/generate",
                    json={
                        "model": "tamada",
                        "prompt": prompt,
                        "stream": False,
                        "options": {"temperature": 0.1, "num_predict": 1000},
                    },
                    timeout=120,
                ) as resp:
                    data = await resp.json()
                    summary = data.get("response", "")
                    logger.info(f"Протокол сгенерирован ({len(summary)} символов)")
                    return summary
        except Exception as e:
            logger.error(f"Ошибка LLM-суммаризации: {e}")
            return f"Ошибка суммаризации: {e}"

    def _save_protocol(self) -> Path:
        """Сохранить протокол в JSON."""
        protocols_dir = Path("memory/protocols")
        protocols_dir.mkdir(parents=True, exist_ok=True)

        path = protocols_dir / f"{self.current_meeting.meeting_id}.json"
        path.write_text(
            json.dumps({
                "meeting_id": self.current_meeting.meeting_id,
                "title": self.current_meeting.title,
                "started_at": self.current_meeting.started_at,
                "ended_at": self.current_meeting.ended_at,
                "items": [
                    {
                        "id": i.id, "title": i.title,
                        "presenter": i.presenter, "status": i.status,
                        "started_at": i.started_at, "completed_at": i.completed_at,
                        "protocol_entries": i.protocol_entries,
                    }
                    for i in self.current_meeting.items
                ],
                "transcripts": self.current_meeting.transcripts,
                "summary": self.current_meeting.summary,
            }, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        logger.info(f"Протокол сохранён: {path}")
        return path


if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")

    async def test():
        mgr = AgendaManager()

        # Начать встречу
        protocol = mgr.start_meeting(
            meeting_id="meeting_001",
            title="Планёрка декабря",
            agenda=[
                {"title": "Отчёт за ноябрь", "duration_min": 1, "presenter": «Босс»},
                {"title": "План на декабрь", "duration_min": 2, "presenter": «Царь»},
                {"title": «Конкурс-2026», "duration_min": 1},
            ],
        )

        print(f"Встреча: {protocol.title}")
        print(f"Пунктов: {len(protocol.items)}")

        # Запустить первый пункт
        item = mgr.start_next_item()
        print(f"\nТекущий пункт: {item.title}")
        print(f"Таймер: {mgr.get_timer_status()['remaining']}")

        # Добавить запись в протокол
        mgr.add_protocol_entry(«Отчёт готов, все показатели в норме», «Босс»)

        # Подождать немного
        await asyncio.sleep(2)

        # Завершить текущий и перейти к следующему
        mgr.complete_current_item()
        item2 = mgr.start_next_item()
        if item2:
            print(f"\nСледующий пункт: {item2.title}")

        # Завершить встречу
        result = await mgr.end_meeting(llm_summarize=False)  # Без LLM для теста
        print(f"\nРезультат: {json.dumps(result, ensure_ascii=False, indent=2)}")

    asyncio.run(test())
