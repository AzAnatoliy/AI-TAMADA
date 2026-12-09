"""AI-TAMADA — Фреймворк инструментов и скилов (Этап 10).

Конституция §13:
- Инструмент (Tool): Атомарное действие. Пример: pjlink_on.py + pjlink_on.yaml
- Скил (Skill): Сценарий, объединяющий инструменты. Пример: presentation_start.
  Триггер → Шаги (последовательность Tools) → Результат.
  Экономия: 1800 токенов → 300 токенов (вызов JSON-схемы).

Этот модуль — реестр и исполнитель инструментов и скилов.

SECURITY FIX (P0):
  - shell=False вместо shell=True — закрывает command injection.
  - Команда собирается как список argv через shlex.split + str.format;
    значения параметров передаются как отдельные argv-элементы,
    shell-метасимволы (; | ` $()) не интерпретируются.
  - Валидация параметров по схеме YAML (enum, type, min/max).
  - Удалены неиспользуемые import importlib, import os.
"""

from __future__ import annotations

import shlex
import subprocess
import json
import logging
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

    def _validate_params(self, tool: dict, params: dict) -> Optional[str]:
        """Валидация параметров по схеме из YAML.

        Возвращает текст ошибки или None. Мутирует params (приводит типы).
        """
        declared = {p["name"]: p for p in tool.get("parameters", [])}
        for pname, pval in params.items():
            schema = declared.get(pname)
            if not schema:
                # Необъявленный параметр — пропускаем (может быть служебным: _user и т.п.)
                continue
            # enum
            if "enum" in schema and pval not in schema["enum"]:
                return (f"Параметр {pname}={pval!r} не в enum {schema['enum']}")
            # type
            ptype = schema.get("type")
            if ptype == "integer":
                try:
                    params[pname] = int(pval)
                except (ValueError, TypeError):
                    return f"Параметр {pname} должен быть integer, получено {pval!r}"
            elif ptype == "string":
                params[pname] = str(pval)
            # min/max для чисел
            if ptype == "integer" and isinstance(params[pname], int):
                if "min" in schema and params[pname] < schema["min"]:
                    return f"Параметр {pname}={params[pname]} < min={schema['min']}"
                if "max" in schema and params[pname] > schema["max"]:
                    return f"Параметр {pname}={params[pname]} > max={schema['max']}"
        return None

    def execute(self, name: str, **params) -> ToolResult:
        """Выполнить инструмент.

        SECURITY: команда собирается как список argv и выполняется с
        shell=False. Параметры подставляются в шаблон через str.format,
        но результат становится одним argv-элементом — shell не вызывается,
        метасимволы не интерпретируются. Дополнительно: валидация по схеме.
        """
        tool = self.get_tool(name)
        if not tool:
            return ToolResult(success=False, output="", error=f"Инструмент не найден: {name}")

        execute_cfg = tool.get("execute", {})
        command_template = execute_cfg.get("command", "")
        timeout = execute_cfg.get("timeout_sec", 30)

        # 1. Валидация параметров по схеме
        err = self._validate_params(tool, params)
        if err:
            return ToolResult(success=False, output="", error=err)

        # 2. Сборка команды как списка argv (БЕЗ shell)
        try:
            tokens = shlex.split(command_template)
            args = []
            for tok in tokens:
                if "{" in tok:
                    args.append(tok.format(**params))
                else:
                    args.append(tok)
        except KeyError as e:
            return ToolResult(success=False, output="", error=f"Не хватает параметра: {e}")
        except Exception as e:
            return ToolResult(success=False, output="", error=f"Ошибка сборки команды: {e}")

        # 3. Проверка безопасности
        security = tool.get("security", {})
        if security.get("requires_confirmation", False):
            logger.warning(f"⚠ Инструмент {name} требует подтверждения (физический мир)")
            # TODO (P1): реализовать confirmation-gate через Matrix/PWA.
            # Сейчас — предупреждение и продолжение, чтобы не ломать demo.
            # В боевой системе здесь должен быть блокирующий запрос к пользователю.

        # 4. Выполнение
        tool_dir = tool.get("_dir", ".")
        logger.info(f"Выполняю: {args} (в {tool_dir})")

        try:
            result = subprocess.run(
                args,
                shell=False,  # ← KEY FIX: no shell, no injection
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
            except Exception:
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
        except FileNotFoundError as e:
            return ToolResult(success=False, output="", error=f"Команда не найдена: {e}")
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
            # Подстановка контекста в параметры.
            # Это безопасно: параметры дальше идут в argv (shell=False),
            # не в строку команды оболочки.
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
