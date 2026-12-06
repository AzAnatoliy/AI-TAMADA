"""AI-TAMADA — Голосовой тракт (Этап 6)

Полный конвейер:
    ASIO (Behringer) → Silero VAD → Whisper → LLM → XTTS v2 → RVC → Dante → микшер

Задержка всего тракта: 1-2 секунды (Конституция §5).

Модули:
- asio_input: Захват аудио с Behringer через ASIO
- voice_activity: Silero VAD (детекция речи)
- stt: faster-whisper (распознавание речи → текст)
- llm_bridge: Запрос к Ollama (тамada)
- tts: XTTS v2 (синтез речи)
- rvc: RVC (преобразование голоса в Левитана/другого)
- output: Dante Virtual Soundcard → микшер

Зависимости:
- sounddevice / pyaudio (захват аудио)
- faster-whisper (STT)
- ollama (LLM)
- TTS (XTTS v2, Coqui)
- rvc-python / rvc-lib
"""

from __future__ import annotations

import asyncio
import json
import logging
import wave
import io
from dataclasses import dataclass, field
from typing import Optional, Callable
from pathlib import Path

logger = logging.getLogger("tamada.voice")


# --- Конфигурация тракта (Конституция §5) ---
VOICE_CONFIG = {
    "input": {
        "device": "Behringer ASIO",
        "sample_rate": 48000,
        "channels": 1,
        "block_size": 480,  # 10ms при 48kHz
    },
    "vad": {
        "model": "silero_vad",
        "threshold": 0.5,
        "min_speech_duration_ms": 250,
        "max_silence_duration_ms": 1500,
    },
    "stt": {
        "model": "medium",  # faster-whisper medium
        "language": "ru",
        "device": "auto",   # auto = GPU если доступен, иначе CPU
        "compute_type": "int8",
    },
    "llm": {
        "host": "http://localhost:11434",
        "model": "tamada",
        "temperature": 0.3,
        "num_predict": 2048,
    },
    "tts": {
        "model": "tts_models/multilingual/multi-dataset/xtts_v2",
        "language": "ru",
        "speaker_wav": "agents/levitan/voice_sample.wav",
        "temperature": 0.75,
    },
    "rvc": {
        "model": "agents/levitan/rvc_model.pth",
        "f0_up_key": 0,
        "f0_method": "crepe",
    },
    "output": {
        "device": "Dante Virtual Soundcard",
        "channels": 2,  # Стерео на микшер
        "sample_rate": 48000,
    },
}


@dataclass
class VoiceTurn:
    """Один голосовой диалоговый ход."""
    user_text: str = ""
    llm_response: str = ""
    audio_output_path: Optional[str] = None
    processing_time_ms: int = 0
    success: bool = False
    error: Optional[str] = None


class VoicePipeline:
    """Главный класс голосового тракта.

    Оркестрирует: ASIO → VAD → Whisper → LLM → XTTS → RVC → Dante.

    Args:
        config: Словарь с конфигурацией (по умолчанию VOICE_CONFIG)
        on_user_text: Callback при распознанном тексте пользователя
        on_llm_response: Callback при ответе LLM
        on_audio_ready: Callback при готовом аудио
    """

    def __init__(
        self,
        config: dict = None,
        on_user_text: Optional[Callable] = None,
        on_llm_response: Optional[Callable] = None,
        on_audio_ready: Optional[Callable] = None,
    ):
        self.config = config or VOICE_CONFIG
        self.on_user_text = on_user_text
        self.on_llm_response = on_llm_response
        self.on_audio_ready = on_audio_ready
        self._running = False

        # Компоненты (ленивая инициализация)
        self._whisper_model = None
        self._tts_model = None
        self._rvc_model = None

    # ================================================================
    # ЭТАП 1: Захват аудио (ASIO)
    # ================================================================
    def capture_audio(self, duration_sec: float = 5.0) -> bytes:
        """Захват аудио с микрофона Behringer через ASIO.

        Возвращает WAV-байты.
        """
        import sounddevice as sd
        import numpy as np

        cfg = self.config["input"]
        sr = cfg["sample_rate"]
        channels = cfg["channels"]

        logger.info(f"Захват аудио: {duration_sec}с, {sr}Hz, {channels}кан)")
        audio = sd.rec(int(duration_sec * sr), samplerate=sr, channels=channels, dtype="float32")
        sd.wait()

        return self._numpy_to_wav(audio, sr, channels)

    # ================================================================
    # ЭТАП 2: Детекция речи (Silero VAD)
    # ================================================================
    def detect_speech(self, wav_bytes: bytes) -> bool:
        """Проверить, есть ли речь в аудио (Silero VAD)."""
        try:
            # torchaudio + silero-vad
            import torch
            import torchaudio
            model, _ = torch.hub.load('snakers4/silero-vad', 'silero_vad')
            wav, sr = self._wav_to_tensor(wav_bytes)
            if sr != 16000:
                wav = torchaudio.functional.resample(wav, sr, 16000)
                sr = 16000
            # Детекция
            threshold = self.config["vad"]["threshold"]
            speech_prob = model(wav.squeeze(0))
            return speech_prob.item() > threshold
        except Exception as e:
            logger.warning(f"VAD недоступен ({e}), пропускаем проверку")
            return True

    # ================================================================
    # ЭТАП 3: Распознавание речи (faster-whisper)
    # ================================================================
    def transcribe(self, wav_bytes: bytes) -> str:
        """Распознать речь в текст через faster-whisper."""
        if self._whisper_model is None:
            from faster_whisper import WhisperModel
            cfg = self.config["stt"]
            self._whisper_model = WhisperModel(
                cfg["model"],
                device=cfg["device"],
                compute_type=cfg["compute_type"],
            )

        cfg = self.config["stt"]
        wav_path = self._wav_bytes_to_file(wav_bytes)
        segments, _ = self._whisper_model.transcribe(
            wav_path, language=cfg["language"], beam_size=5
        )
        text = " ".join(seg.text for seg in segments).strip()
        logger.info(f"STT: {text}")
        return text

    # ================================================================
    # ЭТАП 4: Генерация ответа (LLM через Ollama)
    # ================================================================
    async def generate_response(self, user_text: str) -> str:
        """Запросить ответ у локальной LLM через Ollama API."""
        import aiohttp

        cfg = self.config["llm"]
        payload = {
            "model": cfg["model"],
            "prompt": user_text,
            "stream": False,
            "options": {
                "temperature": cfg["temperature"],
                "num_predict": cfg["num_predict"],
            },
        }

        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"{cfg['host']}/api/generate", json=payload
            ) as resp:
                data = await resp.json()
                response = data.get("response", "").strip()
                logger.info(f"LLM: {response[:100]}...")
                return response

    # ================================================================
    # ЭТАП 5: Синтез речи (XTTS v2)
    # ================================================================
    def synthesize_speech(self, text: str) -> str:
        """Синтезировать речь через XTTS v2.

        Возвращает путь к WAV-файлу.
        """
        if self._tts_model is None:
            from TTS.api import TTS
            cfg = self.config["tts"]
            self._tts_model = TTS(cfg["model"])

        cfg = self.config["tts"]
        output_path = f"cache/tts_output_{id(text)}.wav"
        Path("cache").mkdir(exist_ok=True)

        self._tts_model.tts_to_file(
            text=text,
            language=cfg["language"],
            speaker_wav=cfg["speaker_wav"],
            file_path=output_path,
            temperature=cfg["temperature"],
        )
        logger.info(f"TTS: {output_path}")
        return output_path

    # ================================================================
    # ЭТАП 6: Преобразование голоса (RVC)
    # ================================================================
    def apply_rvc(self, wav_path: str) -> str:
        """Применить RVC для клонирования голоса (Левитан/другой)."""
        cfg = self.config["rvc"]
        output_path = wav_path.replace(".wav", "_rvc.wav")

        try:
            # rvc-python или rvc-lib
            from rvc_python.api import RVCPipeline

            rvc = RVCPipeline(model_path=cfg["model"])
            rvc.process_audio(
                input_path=wav_path,
                output_path=output_path,
                f0_up_key=cfg["f0_up_key"],
                f0_method=cfg["f0_method"],
            )
            logger.info(f"RVC: {output_path}")
            return output_path
        except ImportError:
            logger.warning("RVC недоступен, возвращаем оригинальный TTS")
            return wav_path
        except Exception as e:
            logger.error(f"RVC ошибка: {e}")
            return wav_path

    # ================================================================
    # ЭТАП 7: Вывод в микшер (Dante)
    # ================================================================
    def play_to_dante(self, wav_path: str) -> bool:
        """Воспроизвести WAV в Dante Virtual Soundcard → микшер."""
        import sounddevice as sd
        import numpy as np

        wav_bytes = Path(wav_path).read_bytes()
        audio, sr = self._wav_to_numpy(wav_bytes)

        cfg = self.config["output"]
        # Dante Virtual Soundcard — выбираем по имени
        try:
            sd.play(audio, samplerate=sr, device=cfg["device"], channels=cfg["channels"])
            sd.wait()
            logger.info("Вывод в Dante: OK")
            return True
        except Exception as e:
            logger.error(f"Вывод в Dante: {e}")
            return False

    # ================================================================
    # ПОЛНЫЙ КОНВЕЙЕР
    # ================================================================
    async def process_turn(self, duration_sec: float = 5.0) -> VoiceTurn:
        """Полный голосовой ход: слушай → думай → говори.

        Args:
            duration_sec: Длительность захвата аудио

        Returns:
            VoiceTurn с результатами
        """
        import time
        start = time.time()
        turn = VoiceTurn()

        try:
            # 1. Захват
            wav_bytes = self.capture_audio(duration_sec)

            # 2. VAD
            if not self.detect_speech(wav_bytes):
                turn.error = "Речь не обнаружена (VAD)"
                return turn

            # 3. STT
            turn.user_text = self.transcribe(wav_bytes)
            if not turn.user_text:
                turn.error = "Не удалось распознать речь"
                return turn
            if self.on_user_text:
                self.on_user_text(turn.user_text)

            # 4. LLM
            turn.llm_response = await self.generate_response(turn.user_text)
            if not turn.llm_response:
                turn.error = "LLM не вернул ответ"
                return turn
            if self.on_llm_response:
                self.on_llm_response(turn.llm_response)

            # 5. TTS
            tts_wav = self.synthesize_speech(turn.llm_response)

            # 6. RVC
            rvc_wav = self.apply_rvc(tts_wav)
            turn.audio_output_path = rvc_wav

            # 7. Вывод в Dante
            self.play_to_dante(rvc_wav)
            if self.on_audio_ready:
                self.on_audio_ready(rvc_wav)

            turn.success = True

        except Exception as e:
            turn.error = str(e)
            logger.error(f"Ошибка тракта: {e}")

        turn.processing_time_ms = int((time.time() - start) * 1000)
        logger.info(f"Ход завершён за {turn.processing_time_ms}ms, успех={turn.success}")
        return turn

    # ================================================================
    # Утилиты
    # ================================================================
    def _numpy_to_wav(self, audio, sr: int, channels: int) -> bytes:
        """Конвертация numpy array в WAV-байты."""
        import numpy as np
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(channels)
            wf.setsampwidth(2)  # 16-bit
            wf.setframerate(sr)
            wf.writeframes((audio * 32767).astype(np.int16).tobytes())
        return buf.getvalue()

    def _wav_to_numpy(self, wav_bytes: bytes):
        """Конвертация WAV-байтов в numpy array + sample rate."""
        import numpy as np
        buf = io.BytesIO(wav_bytes)
        with wave.open(buf, "rb") as wf:
            sr = wf.getframerate()
            channels = wf.getnchannels()
            frames = wf.readframes(wf.getnframes())
        audio = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32767.0
        if channels > 1:
            audio = audio[::channels]
        return audio, sr

    def _wav_bytes_to_file(self, wav_bytes: bytes) -> str:
        """Сохранить WAV-байты во временный файл."""
        import tempfile, os
        path = os.path.join(tempfile.gettempdir(), f"tamada_input_{os.getpid()}.wav")
        with open(path, "wb") as f:
            f.write(wav_bytes)
        return path

    def _wav_to_tensor(self, wav_bytes: bytes):
        """WAV-байты → torch tensor."""
        import torch, torchaudio
        import tempfile, os
        path = self._wav_bytes_to_file(wav_bytes)
        wav, sr = torchaudio.load(path)
        return wav, sr


# --- Точка входа для теста ---
if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")

    pipeline = VoicePipeline(
        on_user_text=lambda t: print(f"\n[Вы сказали] {t}"),
        on_llm_response=lambda r: print(f"\n[Тамада] {r}"),
    )

    print("Голосовой тракт Тамады. Говорите 5 секунд...")
    turn = asyncio.run(pipeline.process_turn(duration_sec=5.0))

    print(f"\nУспех: {turn.success}, Время: {turn.processing_time_ms}ms")
    if turn.error:
        print(f"Ошибка: {turn.error}", file=sys.stderr)
        sys.exit(1)
