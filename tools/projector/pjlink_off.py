"""AI-TAMADA — Инструмент: pjlink_off
Выключить проектор Epson L2 по PJLink."""

import argparse
import sys
import os

from pjlink import PJLinkClient, PJLinkError


def main() -> int:
    parser = argparse.ArgumentParser(description="Выключить проектор по PJLink")
    parser.add_argument("--host", required=True, help="IP-адрес проектора")
    parser.add_argument("--port", type=int, default=4352)
    parser.add_argument("--password", default=os.environ.get("PROJECTOR_PJLINK_PASSWORD"))
    args = parser.parse_args()

    try:
        client = PJLinkClient(host=args.host, port=args.port, password=args.password)
        status = client.get_power_status()

        if status == "off":
            print(f"Проектор {args.host} уже выключен.")
            return 0

        client.power_off()
        print(f"Проектор {args.host} выключен.")
        return 0

    except PJLinkError as e:
        print(f"ОШИБКА: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
