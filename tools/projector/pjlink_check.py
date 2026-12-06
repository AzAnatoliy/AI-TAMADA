"""AI-TAMADA — Инструмент: pjlink_check
Проверить статус проектора Epson L2."""

import argparse
import json
import sys
import os

from pjlink import PJLinkClient, PJLinkError


def main() -> int:
    parser = argparse.ArgumentParser(description="Проверить статус проектора")
    parser.add_argument("--host", required=True, help="IP-адрес проектора")
    parser.add_argument("--port", type=int, default=4352)
    parser.add_argument("--password", default=os.environ.get("PROJECTOR_PJLINK_PASSWORD"))
    parser.add_argument("--json", action="store_true", help="Вывод в JSON")
    args = parser.parse_args()

    try:
        client = PJLinkClient(host=args.host, port=args.port, password=args.password)

        info = {
            "host": args.host,
            "reachable": client.is_reachable(),
            "power": client.get_power_status(),
            "input": client.get_input(),
            "errors": client.get_errors(),
            "name": client.get_name(),
            "model": client.get_model(),
        }

        if args.json:
            print(json.dumps(info, ensure_ascii=False, indent=2))
        else:
            print(f"Проектор: {info['name']} ({info['model']})")
            print(f"IP: {info['host']}")
            print(f"Доступен: {'да' if info['reachable'] else 'нет'}")
            print(f"Питание: {info['power']}")
            print(f"Вход: {info['input']}")
            print(f"Ошибки: {info['errors']}")

        return 0

    except PJLinkError as e:
        if args.json:
            print(json.dumps({"host": args.host, "error": str(e)}, ensure_ascii=False))
        else:
            print(f"ОШИБКА: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
