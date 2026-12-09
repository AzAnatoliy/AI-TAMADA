"""AI-TAMADA — Фреймворк инструментов и скилов (Этап 10).

Конституция §13:
- Инструмент (Tool): Атомарное действие. Пример: pjlink_on.py + pjlink_on.yaml
- Скил (Skill): Сценарий, объединяющий инструменты.

Безопасность (исправлено после аудита):
- shell=False + shlex.split (без command injection)
- Валидация параметров по YAML-схеме (type, enum, pattern)
- Проверка ролей через AuthManager (requires_role)
- Подтверждение для affects_physical_world (confirmation callback)
"""

from __future__ import annotations

import subprocess
import shlex
import json
import logging
import re
import os
import yaml
from dataclasses import dataclass
from typing import Optional, Callable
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
    """Реестр инструментов с безопасным выполнением."""

    def __init__(self, tools_dir: str = "tools", auth_manager=None,
                 confirmation_callback: Optional[Callable] = None):
        self.tools_dir = Path(tools_dir)
        self.auth = auth_manager
        # confirmation_callback(name, params, user) -> bool
        # Вызывается для инструментов с affects_physical_world: true
        self.confirmation_callback = confirmation_callback
        self._registry: dict[str, dict] = {}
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
        return list(self._registry.keys())

    def get_tool(self, name: str) -> Optional[dict]:
        return self._registry.get(name)

    def _validate_params(self, tool: dict, params: dict) -> Optional[str]:
        """Валидация параметров по YAML-схеме. Возвращает ошибку или None."""
        schema_params = tool.get("parameters", [])
        schema_by_name = {p["name"]: p for p in schema_params if "name" in p}

        for pname, pval in params.items():
            schema = schema_by_name.get(pname)
            if not schema:
                # Параметр не в схеме — пропускаем (не блокируем)
                continue

            # Проверка enum
            enum = schema.get("enum")
            if enum and pval not in enum:
                return f"Параметр {pname}={pval!r} не в списке: {enum}"

            # Проверка pattern (regex)
            pattern = schema.get("pattern")
            if pattern and isinstance(pval, str):
                if not re.match(pattern, pval):
                    return f"Параметр {pname}={pval!r} не matches {pattern}"

            # Проверка типа
            ptype = schema.get("type")
            if ptype == "integer" and not isinstance(pval, int):
                try:
                    int(pval)
                except (ValueError, TypeError):
                    return f"Параметр {pname} должен быть integer"
            elif ptype == "string" and not isinstance(pval, str):
                # Допускаем числа как строки
                if not isinstance(pval, (int, float)):
                    return f"Параметр {pname} должен быть string"

        # Проверка required
        for schema in schema_params:
            pname = schema.get("name")
            if schema.get("required") and pname not in params:
                # Проверяем default_env
                env_var = schema.get("default_env")
                if env_var and os.environ.get(env_var):
                    continue
                return f"Обязательный параметр отсутствует: {pname}"

        return None

    def _check_security(self, tool: dict, username: Optional[str]) -> Optional[str]:
        """Проверка безопасности: роли и подтверждение. Возвращает ошибку или None."""
        security = tool.get("security", {})

        # Проверка роли
        if self.auth and username:
            required_roles = security.get("requires_role", [])
            if required_roles:
                if not self.auth.check_role(username, required_roles):
                    return f"Недостаточно прав. Требуется роль: {required_roles}"

        return None

    def execute(self, name: str, username: str = None, **params) -> ToolResult:
        """Выполнить инструмент безопасно.

        Args:
            name: Имя инструмента
            username: Имя пользователя (для проверки прав)
            **params: Параметры (валидируются по схеме)
        """
        tool = self.get_tool(name)
        if not tool:
            return ToolResult(success=False, output="", error=f"Инструмент не найден: {name}")

        # 1. Валидация параметров
        validation_error = self._validate_params(tool, params)
        if validation_error:
            return ToolResult(success=False, output="", error=validation_error)

        # 2. Проверка ролей
        security_error = self._check_security(tool, username)
        if security_error:
            logger.warning(f"Доступ запрещён: {username} → {name}: {security_error}")
            return ToolResult(success=False, output="", error=security_error)

        # 3. Проверка подтверждения для физического мира
        security = tool.get("security", {})
        if security.get("affects_physical_world", False):
            if self.confirmation_callback:
                approved = self.confirmation_callback(name, params, username)
                if not approved:
                    return ToolResult(
                        success=False, output="",
                        error="Действие требует подтверждения и не было одобрено"
                    )
            else:
                logger.warning(
                    f"⚠ Инструмент {name} воздействует на физический мир, "
                    f"но confirmation_callback не задан. Блокирую выполнение."
                )
                return ToolResult(
                    success=False, output="",
                    error="Требуется confirmation_callback для физических действий"
                )

        # 4. Сборка команды
        execute_cfg = tool.get("execute", {})
        command_template = execute_cfg.get("command", "")
        timeout = execute_cfg.get("timeout_sec", 30)

        try:
            # Подстановка параметров в шаблон (параметры уже провалидированы)
            command_str = command_template.format(**params)
        except KeyError as e:
            return ToolResult(success=False, output="", error=f"Не хватает параметра: {e}")

        # 5. Безопасный разбор команды: shlex.split + shell=False
        # shlex.split корректно обработает аргументы с пробелами,
        # а shell=False предотвратит интерпретацию метасимволов (;, |, $)
        try:
            argv = shlex.split(command_str)
        except ValueError as e:
            return ToolResult(success=False, output="", error=f"Ошибка разбора команды: {e}")

        if not argv:
            return ToolResult(success=False, output="", error="Пустая команда")

        tool_dir = tool.get("_dir", ".")
        logger.info(f"Выполняю: {argv[0]} (argc={len(argv)}, cwd={tool_dir})")

        # 6. Выполнение БЕЗ shell
        try:
            result = subprocess.run(
                argv,
                shell=False,  # КРИТИЧНО: без shell!
                cwd=tool_dir,
                capture_output=True,
                text=True,
                timeout=timeout,
            )

            success = result.returncode == execute_cfg.get("success_exit_code", 0)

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
        except FileNotFoundError:
            return ToolResult(
                success=False, output="",
                error=f"Исполняемый файл не найден: {argv[0]}"
            )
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

    def execute(self, name: str, username: str = None, **context) -> dict:
        """Выполнить скил."""
        skill = self.get_skill(name)
        if not skill:
            return {"success": False, "error": f"Скил не найден: {name}"}

        steps = skill.get("steps", [])
        results = []
        all_success = True

        logger.info(f"=== Выполнение скила: {name} ===")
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

            logger.info(f"Шаг {i}/{len(steps)}: {tool_name}")
            result = self.tools.execute(tool_name, username=username, **params)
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
                    logger.error(f"Шаг {i} провален, прерываю скил: {result.error}")
                    break

        logger.info(f"=== Скил {name}: {'успех' if all_success else 'провал'} ===")
        return {
            "skill": name,
            "success": all_success,
            "steps_completed": len(results),
            "steps_total": len(steps),
            "results": results,
        }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
    registry = ToolRegistry()
    print(f"\nИнструменты: {registry.list_tools()}")
    executor = SkillExecutor()
    print(f"Скилы: {executor.list_skills()}")
