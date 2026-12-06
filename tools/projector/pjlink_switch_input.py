"""AI-TAMADA — Инструмент: pjlink_switch_input
Переключить вход проектора Epson L2."""

import argparse
import sys
import os

from pjlink import PJLinkClient, PJLinkError, INPUTS


def main() -> int:
    parser = argparse.ArgumentParser(description="Переключить вход проектора")
    parser.add_argument("--host", required=True, help="IP-адрес проектора")
    parser.add_argument("--port", type=int, default=4352)
    parser.add_argument("--password", default=os.environ.get("PROJECTOR_PJLINK_PASSWORD"))
    parser.add_argument("--input", required=True,
                        choices=[k.lower() for k in INPUTS.keys()],
                        help=f"Вход: {', '.join(INPUTS.keys())}")
    args = parser.parse_args()

    try:
        client = PJLinkClient(host=args.host, port=args.port, password=args.password)
        client.switch_input(args.input.upper())
        print(f"Проектор {args.host}: вход переключён на {args.input.upper()}.")
        return 0

    except PJLinkError as e:
        print(f"ОШИБКА: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
