"""AI-TAMADA — Инструмент: camera_snapshot
Захватить снимок с камеры."""

import argparse
import json
import sys

from camera_pipeline import CameraPipeline, CAMERAS_CONFIG


def main() -> int:
    parser = argparse.ArgumentParser(description="Захватить снимок с камеры")
    parser.add_argument("--camera", required=True, help="ID камеры (например, cam_1)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    pipeline = CameraPipeline()
    snapshot = pipeline.capture_frame(args.camera)
    pipeline.cleanup()

    if snapshot:
        result = {"camera": args.camera, "snapshot": snapshot, "success": True}
    else:
        result = {"camera": args.camera, "error": "Не удалось захватить", "success": False}

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"Снимок: {snapshot}" if snapshot else f"Ошибка: {result['error']}")

    return 0 if snapshot else 1


if __name__ == "__main__":
    sys.exit(main())
