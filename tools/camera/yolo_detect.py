"""AI-TAMADA — Инструмент: yolo_detect
Детекция объектов на изображении через YOLOv8s."""

import argparse
import json
import sys

from camera_pipeline import CameraPipeline


def main() -> int:
    parser = argparse.ArgumentParser(description="YOLO детекция объектов")
    parser.add_argument("--image", required=True, help="Путь к изображению")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    pipeline = CameraPipeline()
    detections = pipeline.detect_objects(args.image)

    result = {"image": args.image, "detections": detections, "count": len(detections)}

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"Объектов: {len(detections)}")
        for d in detections:
            print(f"  {d['class_name']} ({d['confidence']:.2f}) bbox={d['bbox']}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
