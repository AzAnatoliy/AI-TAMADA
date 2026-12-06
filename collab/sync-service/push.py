"""AI-TAMADA — Push-клиент для Sync-Service (Этап 21).

Инструмент для n8n/скилов: отправляет push-команды в Sync-Service.
Используется инструментами sync_push_deck, sync_push_camera (Этап 10).

Использование:
    python push.py --type deck --deck_id main --slide 5 --target @group:all
    python push.py --type camera --camera cam_2 --mode follow --target @group:all
    python push.py --type lock --group guests
"""

import argparse
import json
import sys
import requests


SYNC_SERVICE_URL = "http://localhost:7891/push"


def main() -> int:
    parser = argparse.ArgumentParser(description="Push в Sync-Service")
    parser.add_argument("--type", required=True,
                        choices=["deck", "camera", "video", "lock", "unlock", "widget", "close_widget"],
                        help="Тип push-команды")
    parser.add_argument("--deck-id", default="main", help="ID презентации (для deck)")
    parser.add_argument("--slide", type=int, default=1, help="Номер слайда (для deck)")
    parser.add_argument("--camera", help="ID камеры (для camera)")
    parser.add_argument("--video-id", help="ID видео (для video)")
    parser.add_argument("--position", type=float, default=0, help="Позиция видео (для video)")
    parser.add_argument("--group", help="Группа (для lock/unlock)")
    parser.add_argument("--mode", default="follow", choices=["follow", "free", "locked"])
    parser.add_argument("--target", default="@group:all", help="Цель (@group:all, @room:планёрка)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    payload = {"type": args.type, "target": args.target}

    if args.type == "deck":
        payload["deck_id"] = args.deck_id
        payload["slide"] = args.slide
    elif args.type == "camera":
        payload["camera"] = args.camera
        payload["mode"] = args.mode
    elif args.type == "video":
        payload["video_id"] = args.video_id
        payload["position"] = args.position
    elif args.type in ("lock", "unlock"):
        payload["group"] = args.group

    try:
        resp = requests.post(SYNC_SERVICE_URL, json=payload, timeout=5)
        result = resp.json()

        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(f"Push {args.type}: {'OK' if result.get('success') else 'FAIL'}")

        return 0 if result.get("success") else 1

    except Exception as e:
        print(f"Ошибка: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
