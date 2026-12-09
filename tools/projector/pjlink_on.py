"""AI-TAMADA — Инструмент: pjlink_on
Включить проектор Epson L2 по PJLink.

Использование:
    python pjlink_on.py --host 192.168.1.100 [--password SECRET]

Возвращает:
    0 — успех (проектор включён)
    1 — ошибка

SECURITY FIX (P0): починен отступ — строка parser.add_argument("--host", ...)
имела 1 пробел вместо 4 → IndentationError.
"""

import argparse
import sys
import os

from pjlink import PJLinkClient, PJLinkError


def main() -> int:
    parser = argparse.ArgumentParser(description="Включить проектор по PJLink")
    parser.add_argument("--host", required=True, help="IP-адрес проектора")
    parser.add_argument("--port", type=int, default=4352, help="TCP-порт (по умолчанию 4352)")
    parser.add_argument("--password", default=os.environ.get("PROJECTOR_PJLINK_PASSWORD"),
                        help="PJLink-пароль (или из env PROJECTOR_PJLINK_PASSWORD)")
    args = parser.parse_args()

    try:
        client = PJLinkClient(host=args.host, port=args.port, password=args.password)
        status = client.get_power_status()

        if status == "on":
            print(f"Проектор {args.host} уже включён.")
            return 0

        if status in ("cooling", "warmup"):
            print(f"Проектор {args.host} в состоянии '{status}'. Подождите.")
            return 1

        client.power_on()
        print(f"Проектор {args.host} включён.")
        return 0

    except PJLinkError as e:
        print(f"ОШИБКА: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
