"""AI-TAMADA — Самопочинка (Этап 12).

Конституция §9: Uptime Kuma следит за сервисами. При сбое Тамада читает логи,
перезапускает контейнер, проверяет VRAM. Если не может починить за 3 попытки →
выдаёт «Отчёт об ошибке» Царю Батюшке.

Зависимости:
- docker (перезапуск контейнеров)
- requests (Uptime Kuma API)
- ollama (анализ логов через LLM)
"""

from __future__ import annotations

import subprocess
import json
import logging
import time
from dataclasses import dataclass, field
from typing import Optional
from pathlib import Path

logger = logging.getLogger("tamada.self_heal")


# Конфигурация
HEAL_CONFIG = {
    "uptime_kuma": {
        "url": "http://localhost:3001",
        "api_key": "",  # Если включена аутентификация
    },
    "ollama": {
        "host": "http://localhost:11434",
        "model": "tamada",
    },
    "max_retries": 3,  # Конституция §9
    "services": [
        {"name": "tamada-ollama", "container": "tamada-ollama", "port": 11434, "critical": True},
        {"name": "tamada-qdrant", "container": "tamada-qdrant", "port": 6333, "critical": True},
        {"name": "tamada-n8n", "container": "tamada-n8n", "port": 5678, "critical": False},
        {"name": "tamada-webui", "container": "tamada-webui", "port": 3000, "critical": False},
        {"name": "tamada-kuma", "container": "tamada-kuma", "port": 3001, "critical": False},
    ],
}


@dataclass
class HealthStatus:
    """Статус здоровья сервиса."""
    service: str
    healthy: bool
    response_time_ms: Optional[int] = None
    error: Optional[str] = None
    container_running: bool = False
    container_status: Optional[str] = None


@dataclass
class RepairAttempt:
    """Попытка починки."""
    service: str
    attempt: int
    action: str
    success: bool
    error: Optional[str] = None
    timestamp: float = field(default_factory=time.time)


class SelfHealer:
    """Система самопочинки Тамады."""

    def __init__(self, config: dict = None):
        self.config = config or HEAL_CONFIG
        self._repair_history: list[RepairAttempt] = []

    def check_service(self, service: dict) -> HealthStatus:
        """Проверить здоровье сервиса."""
        import requests

        name = service["name"]
        port = service["port"]

        # 1. HTTP-проверка
        try:
            start = time.time()
            resp = requests.get(f"http://localhost:{port}", timeout=5)
            response_time = int((time.time() - start) * 1000)
            healthy = resp.status_code < 500
        except Exception as e:
            return HealthStatus(
                service=name, healthy=False,
                error=str(e), container_running=self._container_running(service["container"])
            )

        # 2. Проверка контейнера
        container_running = self._container_running(service["container"])
        container_status = self._container_status(service["container"])

        return HealthStatus(
            service=name, healthy=healthy,
            response_time_ms=response_time,
            container_running=container_running,
            container_status=container_status,
        )

    def check_all(self) -> list[HealthStatus]:
        """Проверить все сервисы."""
        return [self.check_service(s) for s in self.config["services"]]

    def get_container_logs(self, container: str, lines: int = 50) -> str:
        """Получить логи контейнера."""
        try:
            result = subprocess.run(
                ["docker", "logs", "--tail", str(lines), container],
                capture_output=True, text=True, timeout=10
            )
            return result.stdout + result.stderr
        except Exception as e:
            return f"Ошибка получения логов: {e}"

    def restart_container(self, container: str) -> bool:
        """Перезапустить контейнер."""
        try:
            result = subprocess.run(
                ["docker", "restart", container],
                capture_output=True, text=True, timeout=30
            )
            success = result.returncode == 0
            logger.info(f"Перезапуск {container}: {'OK' if success else 'FAIL'}")
            return success
        except Exception as e:
            logger.error(f"Ошибка перезапуска {container}: {e}")
            return False

    def check_vram(self) -> dict:
        """Проверить VRAM GPU."""
        try:
            result = subprocess.run(
                ["nvidia-smi", "--query-gpu=memory.total,memory.used,memory.free",
                 "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=5
            )
            if result.returncode == 0:
                parts = result.stdout.strip().split(", ")
                return {
                    "total_mb": int(parts[0]),
                    "used_mb": int(parts[1]),
                    "free_mb": int(parts[2]),
                    "usage_pct": round(int(parts[1]) / int(parts[0]) * 100, 1),
                }
        except Exception as e:
            logger.error(f"nvidia-smi error: {e}")
        return {"error": "GPU недоступен"}

    def analyze_logs_with_llm(self, logs: str, service: str) -> str:
        """Анализ логов через локальную LLM."""
        import requests

        cfg = self.config["ollama"]
        prompt = f"""Проанализируй логи сервиса {service} и определи причину сбоя.
Предложи действие для починки (не более 1 предложения).

Логи (последние 50 строк):
{logs[:2000]}

Ответь кратко: ПРИЧИНА: ... ДЕЙСТВИЕ: ..."""

        try:
            resp = requests.post(
                f"{cfg['host']}/api/generate",
                json={
                    "model": cfg["model"],
                    "prompt": prompt,
                    "stream": False,
                    "options": {"temperature": 0.1, "num_predict": 200},
                },
                timeout=30,
            )
            data = resp.json()
            analysis = data.get("response", "Не удалось проанализировать")
            logger.info(f"LLM-анализ логов {service}: {analysis[:100]}")
            return analysis
        except Exception as e:
            return f"Ошибка LLM-анализа: {e}"

    def repair_service(self, service_name: str) -> dict:
        """Попытаться починить сервис (до max_retries попыток).

        Конституция §9: Если не может починить за 3 попытки → отчёт Царю Батюшке.
        """
        service = next((s for s in self.config["services"] if s["name"] == service_name), None)
        if not service:
            return {"success": False, "error": f"Сервис не найден: {service_name}"}

        max_retries = self.config["max_retries"]
        container = service["container"]

        logger.info(f"=== Починка {service_name} (макс {max_retries} попыток) ===")

        for attempt in range(1, max_retries + 1):
            logger.info(f"Попытка {attempt}/{max_retries}")

            # 1. Чтение логов
            logs = self.get_container_logs(container)

            # 2. LLM-анализ
            analysis = self.analyze_logs_with_llm(logs, service_name)

            # 3. Перезапуск контейнера
            restarted = self.restart_container(container)

            # 4. Проверка VRAM (если GPU-сервис)
            vram = None
            if "ollama" in service_name:
                vram = self.check_vram()
                logger.info(f"VRAM: {vram}")

            # 5. Проверка здоровья
            time.sleep(5)  # Дать время на запуск
            status = self.check_service(service)

            attempt_record = RepairAttempt(
                service=service_name, attempt=attempt,
                action=f"restart + LLM analysis",
                success=status.healthy,
                error=status.error,
            )
            self._repair_history.append(attempt_record)

            if status.healthy:
                logger.info(f"✅ {service_name} починен за {attempt} попыток")
                return {
                    "success": True,
                    "attempts": attempt,
                    "analysis": analysis,
                    "vram": vram,
                }

        # Не удалось починить за max_retries
        logger.error(f"❌ {service_name} не удалось починить за {max_retries} попыток")
        return {
            "success": False,
            "attempts": max_retries,
            "analysis": analysis,
            "vram": vram,
            "error": "Превышен лимит попыток. Требуется вмешательство Царя Батюшки.",
            "report_to_creator": True,  # Конституция §9
        }

    def _container_running(self, container: str) -> bool:
        """Проверить, запущен ли контейнер."""
        try:
            result = subprocess.run(
                ["docker", "inspect", "-f", "{{.State.Running}}", container],
                capture_output=True, text=True, timeout=5
            )
            return "true" in result.stdout.lower()
        except Exception:
            return False

    def _container_status(self, container: str) -> Optional[str]:
        """Получить статус контейнера."""
        try:
            result = subprocess.run(
                ["docker", "inspect", "-f", "{{.State.Status}}", container],
                capture_output=True, text=True, timeout=5
            )
            return result.stdout.strip()
        except Exception:
            return None

    def health_report(self) -> dict:
        """Полный отчёт о здоровье системы."""
        statuses = self.check_all()
        vram = self.check_vram()

        healthy_count = sum(1 for s in statuses if s.healthy)
        total = len(statuses)

        return {
            "timestamp": time.time(),
            "services_total": total,
            "services_healthy": healthy_count,
            "services_unhealthy": total - healthy_count,
            "health_pct": round(healthy_count / total * 100, 1) if total else 0,
            "vram": vram,
            "services": [
                {
                    "name": s.service,
                    "healthy": s.healthy,
                    "response_ms": s.response_time_ms,
                    "container": s.container_running,
                    "error": s.error,
                }
                for s in statuses
            ],
            "repair_history_count": len(self._repair_history),
        }


if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")

    healer = SelfHealer()

    # Отчёт о здоровье
    report = healer.health_report()
    print("=== Отчёт о здоровье системы ===")
    print(f"Сервисов: {report['services_healthy']}/{report['services_total']} здоровы")
    print(f"VRAM: {report['vram']}")
    for s in report["services"]:
        status = "✅" if s["healthy"] else "❌"
        print(f"  {status} {s['name']}: {s.get('response_ms', '?')}ms")

    # Если есть нездоровые — починить
    unhealthy = [s for s in report["services"] if not s["healthy"]]
    for s in unhealthy:
        print(f"\nПочинка {s['name']}...")
        result = healer.repair_service(s["name"])
        print(f"Результат: {result}")
