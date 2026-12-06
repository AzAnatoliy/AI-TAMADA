"""AI-TAMADA — Инструмент: dante_route
Маршрутизировать аудио-канал в микшер через Dante Virtual Soundcard."""

import argparse
import json
import sys

from dante import DanteManager, DANTE_CHANNELS


def main() -> int:
    parser = argparse.ArgumentParser(description="Маршрутизировать Dante-канал")
    parser.add_argument("--channel", required=True,
                        choices=list(DANTE_CHANNELS.keys()),
                        help="Имя канала: tamada_voice, conference, music_bg, reserved")
    parser.add_argument("--mixer-channel", type=int, required=True,
                        help="Канал на микшере (1-based)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    manager = DanteManager()

    route_methods = {
        "tamada_voice": manager.route_voice,
        "conference": manager.route_conference,
        "music_bg": manager.route_music,
    }

    method = route_methods.get(args.channel)
    if not method:
        print(f"Неизвестный канал: {args.channel}", file=sys.stderr)
        return 1

    success = method(target_mixer_channel=args.mixer_channel)
    result = {
        "channel": args.channel,
        "mixer_channel": args.mixer_channel,
        "success": success,
    }

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"Маршрут: {args.channel} → микшер {args.mixer_channel}: {'OK' if success else 'FAIL'}")

    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
