"""AI-TAMADA — Конвейер обработки камер (Этап 7)

Архитектура (Конституция §6):
    Камеры (RTSP/USB/ONVIF)
        → Agent DVR (запись, детекция движения)
        → YOLOv8s (детекция объектов/событий)
        → Если событие важное → Снимок
        → Qwen2.5-VL 7B (анализ сцены)
        → Тамада (решение)

Зависимости:
- opencv-python (захват RTSP/USB)
- ultralytics (YOLOv8s)
- ollama (Qwen2.5-VL)
- requests (Agent DVR API)
"""

from __future__ import annotations

import logging
import base64
import time
from dataclasses import dataclass, field
from typing import Optional
from pathlib import Path

logger = logging.getLogger("tamada.vision")


# Конфигурация камер
CAMERAS_CONFIG = {
    "cameras": [
        {"id": "cam_1", "name": "Главный зал", "url": "rtsp://192.168.1.50/stream1", "type": "rtsp"},
        {"id": "cam_2", "name": "Сцена", "url": "rtsp://192.168.1.51/stream1", "type": "rtsp"},
        {"id": "cam_3", "name": "Вход", "url": "rtsp://192.168.1.52/stream1", "type": "rtsp"},
    ],
    "agent_dvr": {
        "url": "http://localhost:8090",
        "api_key": "",
    },
    "yolo": {
        "model": "yolov8s.pt",   # YOLOv8s (small = баланс скорости/точности)
        "device": "cuda:0",       # GPU
        "confidence": 0.5,
        "important_classes": [0, 1, 2, 3, 5, 7, 9, 15, 16],
        # 0=person, 1=bicycle, 2=car, 3=motorcycle, 5=bus, 7=truck, 9=traffic light,
        # 15=cat, 16=dog
    },
    "vlm": {
        "host": "http://localhost:11434",
        "model": "qwen2.5vl:7b",
        "prompt": "Опиши, что происходит на этом изображении. Кто присутствует? Какое событие?",
    },
}

# Классы YOLO, считающиеся «важными событиями»
IMPORTANT_EVENTS = {
    0: "person_entered",   # Появился человек
    15: "cat_detected",
    16: "dog_detected",
}


@dataclass
class DetectionEvent:
    """Событие детекции."""
    camera_id: str
    camera_name: str
    class_id: int
    class_name: str
    confidence: float
    timestamp: float = field(default_factory=time.time)
    snapshot_path: Optional[str] = None
    vlm_analysis: Optional[str] = None
    important: bool = False


class CameraPipeline:
    """Конвейер обработки камер."""

    def __init__(self, config: dict = None):
        self.config = config or CAMERAS_CONFIG
        self._yolo_model = None
        self._cap_cache = {}  # Кэш VideoCapture

    # ================================================================
    # Захват кадра
    # ================================================================
    def capture_frame(self, camera_id: str) -> Optional[str]:
        """Захватить кадр с камеры. Возвращает путь к JPEG."""
        import cv2

        camera = next((c for c in self.config["cameras"] if c["id"] == camera_id), None)
        if not camera:
            logger.error(f"Камера не найдена: {camera_id}")
            return None

        cap = self._cap_cache.get(camera_id)
        if cap is None or not cap.isOpened():
            cap = cv2.VideoCapture(camera["url"])
            self._cap_cache[camera_id] = cap

        ret, frame = cap.read()
        if not ret:
            logger.error(f"Не удалось захватить кадр с {camera_id}")
            return None

        Path("cache/snapshots").mkdir(parents=True, exist_ok=True)
        snapshot_path = f"cache/snapshots/{camera_id}_{int(time.time())}.jpg"
        cv2.imwrite(snapshot_path, frame)
        logger.info(f"Снимок: {snapshot_path}")
        return snapshot_path

    # ================================================================
    # YOLO детекция
    # ================================================================
    def detect_objects(self, image_path: str) -> list[dict]:
        """Детекция объектов через YOLOv8s."""
        if self._yolo_model is None:
            from ultralytics import YOLO
            cfg = self.config["yolo"]
            self._yolo_model = YOLO(cfg["model"])

        cfg = self.config["yolo"]
        results = self._yolo_model(image_path, conf=cfg["confidence"], device=cfg["device"])

        detections = []
        for r in results:
            for box in r.boxes:
                detections.append({
                    "class_id": int(box.cls[0]),
                    "class_name": self._yolo_model.names[int(box.cls[0])],
                    "confidence": float(box.conf[0]),
                    "bbox": [int(x) for x in box.xyxy[0].tolist()],
                })

        logger.info(f"YOLO: {len(detections)} объектов")
        return detections

    # ================================================================
    # Анализ сцены через Qwen-VL
    # ================================================================
    def analyze_scene(self, image_path: str, prompt: str = None) -> str:
        """Анализ изображения через Qwen2.5-VL."""
        import requests

        cfg = self.config["vlm"]
        prompt = prompt or cfg["prompt"]

        with open(image_path, "rb") as f:
            img_b64 = base64.b64encode(f.read()).decode()

        payload = {
            "model": cfg["model"],
            "prompt": prompt,
            "images": [img_b64],
            "stream": False,
        }

        try:
            resp = requests.post(f"{cfg['host']}/api/generate", json=payload, timeout=30)
            data = resp.json()
            analysis = data.get("response", "").strip()
            logger.info(f"VLM: {analysis[:100]}...")
            return analysis
        except Exception as e:
            logger.error(f"VLM ошибка: {e}")
            return f"Ошибка анализа: {e}"

    # ================================================================
    # Полный цикл обработки
    # ================================================================
    def process_camera(self, camera_id: str) -> Optional[DetectionEvent]:
        """Полный цикл: захват → YOLO → (если важно) VLM.

        Returns:
            DetectionEvent если найдено важное событие, иначе None
        """
        camera = next((c for c in self.config["cameras"] if c["id"] == camera_id), None)
        if not camera:
            return None

        snapshot = self.capture_frame(camera_id)
        if not snapshot:
            return None

        detections = self.detect_objects(snapshot)
        important_classes = self.config["yolo"]["important_classes"]

        for det in detections:
            if det["class_id"] in important_classes:
                event = DetectionEvent(
                    camera_id=camera_id,
                    camera_name=camera["name"],
                    class_id=det["class_id"],
                    class_name=det["class_name"],
                    confidence=det["confidence"],
                    snapshot_path=snapshot,
                    important=True,
                )
                # Анализ сцены через VLM
                event.vlm_analysis = self.analyze_scene(snapshot)
                logger.info(f"Важное событие: {event.class_name} на {camera_id}")
                return event

        return None

    # ================================================================
    # Проверка всех камер
    # ================================================================
    def check_all_cameras(self) -> list[DetectionEvent]:
        """Проверить все камеры. Возвращает список важных событий."""
        events = []
        for cam in self.config["cameras"]:
            event = self.process_camera(cam["id"])
            if event:
                events.append(event)
        return events

    def cleanup(self):
        """Освободить ресурсы."""
        import cv2
        for cap in self._cap_cache.values():
            cap.release()
        self._cap_cache.clear()


if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")

    pipeline = CameraPipeline()
    events = pipeline.check_all_cameras()

    if events:
        for e in events:
            print(f"\nСобытие: {e.class_name} ({e.confidence:.2f})")
            print(f"Камера: {e.camera_name}")
            print(f"Снимок: {e.snapshot_path}")
            print(f"Анализ: {e.vlm_analysis}")
    else:
        print("Важных событий не обнаружено.")

    pipeline.cleanup()
