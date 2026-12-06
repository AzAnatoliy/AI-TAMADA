"""AI-TAMADA — Обучение RVC-модели из записанного голоса (Этап 16).

Конституция §18: Пользователь может записать 30 сек голоса с телефона →
загрузка на сервер → автоматическое обучение RVC-модели →
Тамада может говорить его голосом в конкурсах.

Зависимости:
- rvc-python (обучение RVC)
- TTS (XTTS v2 для генерации сэмплов)
- scipy / librosa (обработка аудио)
"""

from __future__ import annotations

import logging
import json
import time
import os
from dataclasses import dataclass, field
from typing import Optional
from pathlib import Path
import sqlite3

logger = logging.getLogger("tamada.voice_train")


# Конфигурация RVC-обучения
RVC_TRAIN_CONFIG = {
    "sample_rate": 48000,
    "min_duration_sec": 10,    # Минимум 10 секунд
    "max_duration_sec": 30,    # Максимум 30 секунд (Конституция §18)
    "training_epochs": 100,    # Быстрое обучение
    "batch_size": 4,
    "learning_rate": 0.0001,
    "f0_method": "crepe",
    "output_dir": "users",     # RVC-модели сохраняются в users/<username>/
}


@dataclass
class VoiceTrainingJob:
    """Задача обучения RVC-модели."""
    id: str
    username: str
    audio_path: str
    duration_sec: float
    status: str = "pending"  # pending, processing, completed, failed
    progress_pct: float = 0
    model_path: Optional[str] = None
    error: Optional[str] = None
    created_at: float = field(default_factory=time.time)
    completed_at: Optional[float] = None


class RVCTrainer:
    """Обучение RVC-модели из голосового сэмпла."""

    def __init__(self, config: dict = None):
        self.config = config or RVC_TRAIN_CONFIG
        self._init_db()

    def _init_db(self):
        with sqlite3.connect("memory/voice_training.db") as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS training_jobs (
                    id TEXT PRIMARY KEY,
                    username TEXT,
                    audio_path TEXT,
                    duration_sec REAL,
                    status TEXT,
                    progress_pct REAL,
                    model_path TEXT,
                    error TEXT,
                    created_at REAL,
                    completed_at REAL
                )
            """)

    def upload_sample(self, username: str, audio_data: bytes,
                      filename: str = "voice_sample.webm") -> VoiceTrainingJob:
        """Загрузить голосовой сэмпл и создать задачу обучения."""
        import uuid

        job_id = str(uuid.uuid4())[:8]

        # Сохранить аудио
        user_dir = Path(self.config["output_dir"]) / username
        user_dir.mkdir(parents=True, exist_ok=True)

        audio_path = user_dir / f"voice_sample_{job_id}.wav"

        # Конвертация webm → wav (если нужно)
        if filename.endswith(".webm"):
            self._convert_webm_to_wav(audio_data, audio_path)
        else:
            audio_path.write_bytes(audio_data)

        # Проверка длительности
        duration = self._get_audio_duration(audio_path)
        if duration < self.config["min_duration_sec"]:
            raise ValueError(
                f"Слишком короткий сэмпл: {duration:.1f}с "
                f"(минимум {self.config['min_duration_sec']}с)"
            )

        job = VoiceTrainingJob(
            id=job_id,
            username=username,
            audio_path=str(audio_path),
            duration_sec=duration,
        )

        # Сохранить в БД
        with sqlite3.connect("memory/voice_training.db") as conn:
            conn.execute("""
                INSERT INTO training_jobs
                (id, username, audio_path, duration_sec, status, progress_pct, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (job.id, job.username, job.audio_path, job.duration_sec,
                  job.status, job.progress_pct, job.created_at))

        logger.info(f"Сэмпл загружен: {job_id} ({duration:.1f}с) для {username}")
        return job

    def train(self, job_id: str) -> VoiceTrainingJob:
        """Обучить RVC-модель из загруженного сэмпла."""
        job = self._get_job(job_id)
        if not job:
            raise ValueError(f"Задача не найдена: {job_id}")

        self._update_job(job_id, status="processing", progress_pct=0)

        try:
            # Подготовка данных
            self._update_job(job_id, progress_pct=10)
            processed_path = self._preprocess_audio(job.audio_path, job_id)

            # Извлечение признаков (pitch)
            self._update_job(job_id, progress_pct=30)
            self._extract_features(processed_path, job_id)

            # Обучение RVC
            self._update_job(job_id, progress_pct=50)
            model_path = self._train_rvc(processed_path, job.username, job_id)

            # Сохранение модели
            self._update_job(job_id, progress_pct=90, model_path=model_path)

            # Регистрация модели для агента
            self._register_voice_model(job.username, model_path)

            self._update_job(
                job_id, status="completed", progress_pct=100,
                model_path=model_path, completed_at=time.time()
            )

            logger.info(f"RVC-модель обучена: {model_path}")
            return self._get_job(job_id)

        except Exception as e:
            logger.error(f"Ошибка обучения {job_id}: {e}")
            self._update_job(job_id, status="failed", error=str(e))
            return self._get_job(job_id)

    def _convert_webm_to_wav(self, webm_data: bytes, output_path: Path):
        """Конвертация webm → wav через ffmpeg."""
        import subprocess
        import tempfile

        temp_webm = tempfile.NamedTemporaryFile(suffix=".webm", delete=False)
        temp_webm.write(webm_data)
        temp_webm.close()

        try:
            subprocess.run([
                "ffmpeg", "-y", "-i", temp_webm.name,
                "-ar", str(self.config["sample_rate"]),
                "-ac", "1",
                str(output_path)
            ], check=True, capture_output=True, timeout=30)
        finally:
            os.unlink(temp_webm.name)

    def _get_audio_duration(self, audio_path: Path) -> float:
        """Получить длительность аудио."""
        import wave
        with wave.open(str(audio_path), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            return frames / rate

    def _preprocess_audio(self, audio_path: str, job_id: str) -> str:
        """Предобработка: нормализация, шумоподавление."""
        # Заглушка — в реальности: librosa, noisereduce
        logger.info(f"[{job_id}] Предобработка...")
        return audio_path  # Возвращаем тот же путь

    def _extract_features(self, audio_path: str, job_id: str):
        """Извлечение pitch-признаков."""
        # Заглушка — в реальности: rvc-python feature extraction
        logger.info(f"[{job_id}] Извлечение признаков...")

    def _train_rvc(self, audio_path: str, username: str, job_id: str) -> str:
        """Обучение RVC-модели."""
        # В реальности: rvc-python training API
        model_path = f"users/{username}/rvc_model_{job_id}.pth"
        logger.info(f"[{job_id}] Обучение RVC → {model_path}")
        # Заглушка: создаём пустой файл
        Path(model_path).parent.mkdir(parents=True, exist_ok=True)
        Path(model_path).touch()
        return model_path

    def _register_voice_model(self, username: str, model_path: str):
        """Регистрация модели для использования в голосовом тракте."""
        # Обновляем конфигурацию агента пользователя
        profile_path = Path(self.config["output_dir"]) / username / "profile.json"
        profile = {}
        if profile_path.exists():
            import json
            profile = json.loads(profile_path.read_text(encoding="utf-8"))

        profile["voice_model"] = model_path
        profile["voice_trained_at"] = time.time()

        profile_path.write_text(json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8")
        logger.info(f"Модель зарегистрирована для {username}: {model_path}")

    def _get_job(self, job_id: str) -> Optional[VoiceTrainingJob]:
        with sqlite3.connect("memory/voice_training.db") as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT * FROM training_jobs WHERE id = ?", (job_id,)
            ).fetchone()

        if not row:
            return None

        return VoiceTrainingJob(
            id=row["id"],
            username=row["username"],
            audio_path=row["audio_path"],
            duration_sec=row["duration_sec"],
            status=row["status"],
            progress_pct=row["progress_pct"],
            model_path=row["model_path"],
            error=row["error"],
            created_at=row["created_at"],
            completed_at=row["completed_at"],
        )

    def _update_job(self, job_id: str, **kwargs):
        with sqlite3.connect("memory/voice_training.db") as conn:
            for key, value in kwargs.items():
                conn.execute(
                    f"UPDATE training_jobs SET {key} = ? WHERE id = ?",
                    (value, job_id)
                )

    def get_job_status(self, job_id: str) -> Optional[dict]:
        """Получить статус задачи обучения."""
        job = self._get_job(job_id)
        if not job:
            return None
        return {
            "id": job.id,
            "status": job.status,
            "progress": job.progress_pct,
            "model_path": job.model_path,
            "error": job.error,
        }


if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")

    trainer = RVCTrainer()

    # Симуляция загрузки
    print("RVC Trainer готов.")
    print(f"Параметры: {trainer.config}")
