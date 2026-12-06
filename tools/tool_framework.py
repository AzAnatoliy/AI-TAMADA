"""AI-TAMADA — Фреймворк инструментов и скилов (Этап 10).

Конституция §13:
- Инструмент (Tool): Атомарное действие. Пример: pjlink_on.py + pjlink_on.yaml
- Скил (Skill): Сценарий, объединяющий инструменты. Пример: presentation_start.
  Триггер → Шаги (последовательность Tools) → Результат.
  Экономия: 1800 токенов → 300 токенов (вызов JSON-схемы).

Этот модуль — реестр и исполнитель инструментов и скилов.
"""

from __future__ import annotations

import importlib
import subprocess
import json
import logging
import os
import yaml
from dataclasses import dataclass
from typing import Optional
from pathlib import Path

logger = logging.getLogger("tamada.skills")


@dataclass
class ToolResult:
    """Результат выполнения инструмента."""
    success: bool
    output: str
    error: Optional[str] = None
    exit_code: int = 0
    data: Optional[dict] = None


class ToolRegistry:
    """Реестр инструментов."""

    def __init__(self, tools_dir: str = "tools"):
        self.tools_dir = Path(tools_dir)
        self._registry: dict[str, dict] = {}  # name → yaml config
        self._discover()

    def _discover(self):
        """Найти все .yaml-схемы в tools/ и подкаталогах."""
        for yaml_file in self.tools_dir.rglob("*.yaml"):
            try:
                config = yaml.safe_load(yaml_file.read_text(encoding="utf-8"))
                if config and "name" in config:
                    name = config["name"]
                    config["_file"] = str(yaml_file)
                    config["_dir"] = str(yaml_file.parent)
                    self._registry[name] = config
                    logger.debug(f"Инструмент зарегистрирован: {name}")
            except Exception as e:
                logger.warning(f"Ошибка загрузки {yaml_file}: {e}")

        logger.info(f"Зарегистрировано инструментов: {len(self._registry)}")

    def list_tools(self) -> list[str]:
        """Список всех инструментов."""
        return list(self._registry.keys())

    def get_tool(self, name: str) -> Optional[dict]:
        """Получить конфигурацию инструмента."""
        return self._registry.get(name)

    def execute(self, name: str, **params) -> ToolResult:
        """Выполнить инструмент.

        Args:
            name: Имя инструмента
            **params: Параметры (подставляются в execute.command)
        """
        tool = self.get_tool(name)
        if not tool:
            return ToolResult(success=False, output="", error=f"Инструмент не найден: {name}")

        execute_cfg = tool.get("execute", {})
        command_template = execute_cfg.get("command", "")
        timeout = execute_cfg.get("timeout_sec", 30)

        # Подстановка параметров
        try:
            command = command_template.format(**params)
        except KeyError as e:
            return ToolResult(success=False, output="", error=f"Не хватает параметра: {e}")

        # Проверка безопасности
        security = tool.get("security", {})
        if security.get("requires_confirmation", False):
            logger.warning(f"⚠ Инструмент {name} требует подтверждения (физический мир)")
            # В реальной системе: запрос подтверждения у пользователя
            # Здесь — заглушка

        # Выполнение
        tool_dir = tool.get("_dir", ".")
        logger.info(f"Выполняю: {command} (в {tool_dir})")

        try:
            result = subprocess.run(
                command,
                shell=True,
                cwd=tool_dir,
                capture_output=True,
                text=True,
                timeout=timeout,
            )

            success = result.returncode == execute_cfg.get("success_exit_code", 0)

            # Попытка распарсить JSON из stdout
            data = None
            try:
                data = json.loads(result.stdout)
            except:
                pass

            return ToolResult(
                success=success,
                output=result.stdout,
                error=result.stderr if result.returncode != 0 else None,
                exit_code=result.returncode,
                data=data,
            )

        except subprocess.TimeoutExpired:
            return ToolResult(success=False, output="", error=f"Таймаут ({timeout}с)")
        except Exception as e:
            return ToolResult(success=False, output="", error=str(e))


class SkillExecutor:
    """Исполнитель скилов."""

    def __init__(self, skills_dir: str = "skills", tool_registry: ToolRegistry = None):
        self.skills_dir = Path(skills_dir)
        self.tools = tool_registry or ToolRegistry()
        self._registry: dict[str, dict] = {}
        self._discover()

    def _discover(self):
        """Найти все скилы (skill.yaml в подкаталогах skills/)."""
        for yaml_file in self.skills_dir.rglob("skill.yaml"):
            try:
                config = yaml.safe_load(yaml_file.read_text(encoding="utf-8"))
                if config and "name" in config:
                    name = config["name"]
                    self._registry[name] = config
                    logger.debug(f"Скил зарегистрирован: {name}")
            except Exception as e:
                logger.warning(f"Ошибка загрузка скила {yaml_file}: {e}")

        logger.info(f"Зарегистрировано скилов: {len(self._registry)}")

    def list_skills(self) -> list[str]:
        return list(self._registry.keys())

    def get_skill(self, name: str) -> Optional[dict]:
        return self._registry.get(name)

    def execute(self, name: str, **context) -> dict:
        """Выполнить скил (последовательность инструментов).

        Returns:
            Dict с результатами каждого шага
        """
        skill = self.get_skill(name)
        if not skill:
            return {"success": False, "error": f"Скил не найден: {name}"}

        steps = skill.get("steps", [])
        results = []
        all_success = True

        logger.info(f"=== Выполнение скила: {name} ===")
        logger.info(f"Описание: {skill.get('description', '')}")
        logger.info(f"Шагов: {len(steps)}")

        for i, step in enumerate(steps, 1):
            tool_name = step.get("tool")
            params = step.get("params", {})
            # Подстановка контекста в параметры
            for k, v in params.items():
                if isinstance(v, str) and "{" in v:
                    try:
                        params[k] = v.format(**context)
                    except KeyError:
                        pass

            logger.info(f"Шаг {i}/{len(steps)}: {tool_name}({params})")
            result = self.tools.execute(tool_name, **params)
            results.append({
                "step": i,
                "tool": tool_name,
                "success": result.success,
                "output": result.output[:200],
                "error": result.error,
            })

            if not result.success:
                all_success = False
                if step.get("on_failure") == "abort":
                    logger.error(f"Шаг {i} провален, прерываю скил")
                    break

        # Сохранить результат в процедурную память
        logger.info(f"=== Скил {name}: {'успех' if all_success else 'провал'} ===")

        return {
            "skill": name,
            "success": all_success,
            "steps_completed": len(results),
            "steps_total": len(steps),
            "results": results,
        }


if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")

    registry = ToolRegistry()
    print(f"\nИнструменты: {registry.list_tools()}")

    executor = SkillExecutor()
    print(f"Скилы: {executor.list_skills()}")

    # Тест: выполнить инструмент pjlink_check
    result = registry.execute("pjlink_check", host="192.168.1.100")
    print(f"\npjlink_check: success={result.success}")
    if result.data:
        print(json.dumps(result.data, indent=2, ensure_ascii=False))
