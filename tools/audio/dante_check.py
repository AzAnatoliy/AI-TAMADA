"""AI-TAMADA — Инструмент: dante_check
Проверить статус Dante Virtual Soundcard."""

import argparse
import json
import sys

from dante import DanteManager


def main() -> int:
    parser = argparse.ArgumentParser(description="Проверить статус Dante")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    manager = DanteManager()
    status = manager.get_status()
    status["dvs_running"] = manager.check_dvs_running()

    if args.json:
        print(json.dumps(status, ensure_ascii=False, indent=2, default=str))
    else:
        print(f"Dante Virtual Soundcard: {'запущена' if status['dvs_running'] else 'НЕ запущена'}")
        print(f"Частота: {status['sample_rate']} Hz / {status['bit_depth']} bit")
        print(f"Задержка: {status['latency_ms']} ms")
        print(f"Каналы: {', '.join(status['channels'].keys())}")

    return 0 if status["dvs_running"] else 1


if __name__ == "__main__":
    sys.exit(main())
