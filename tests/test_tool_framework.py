# AI-TAMADA — Тесты для ToolRegistry (P0/P1 security)
# Проверяют: command injection закрыт, валидация параметров работает,
# confirmation-gate блокирует физические действия без callback.

import sys
import os
import tempfile
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from tools.tool_framework import ToolRegistry, SkillExecutor, ToolResult


def _make_registry_with_tools(tmpdir: Path) -> ToolRegistry:
    """Создать реестр с тестовыми инструментами в tmpdir."""
    echo_yaml = tmpdir / "echo.yaml"
    echo_yaml.write_text("""
name: echo
description: "Echo arguments (test tool)"
parameters:
  - name: text
    type: string
    required: true
execute:
  command: "echo {text}"
  timeout_sec: 5
  success_exit_code: 0
""", encoding="utf-8")

    physical_yaml = tmpdir / "physical.yaml"
    physical_yaml.write_text("""
name: physical_action
description: "Physical world action"
parameters:
  - name: target
    type: string
    required: true
    enum: [door, light, projector]
security:
  affects_physical_world: true
  requires_confirmation: true
  requires_role: [boss, creator]
execute:
  command: "echo doing {target}"
  timeout_sec: 5
""", encoding="utf-8")

    return ToolRegistry(tools_dir=str(tmpdir))


def test_injection_blocked(tmp_path):
    """Параметр с shell-метасимволами НЕ выполняется как отдельная команда."""
    reg = _make_registry_with_tools(tmp_path)
    evil = "hello; touch /tmp/PWNED_BY_TEST_$$"
    result = reg.execute("echo", text=evil)
    assert result.success, f"echo должен был выполниться: {result.error}"
    assert evil in result.output, f"Параметр должен быть в выводе как есть: {result.output!r}"
    import glob
    markers = glob.glob("/tmp/PWNED_BY_TEST_*")
    assert not markers, f"Инъекция сработала! Созданы файлы: {markers}"


def test_enum_validation(tmp_path):
    """Параметр вне enum отклоняется."""
    reg = _make_registry_with_tools(tmp_path)
    result = reg.execute("physical_action", target="nuclear_launch")
    assert not result.success, "Должен был отклонить (target не в enum)"
    assert "список" in result.error.lower() or "списке" in result.error.lower() or "enum" in result.error.lower(), f"Ошибка должна упоминать список/enum: {result.error}"


def test_required_param_missing(tmp_path):
    """Отсутствие required параметра — ошибка."""
    reg = _make_registry_with_tools(tmp_path)
    result = reg.execute("echo")
    assert not result.success
    assert "обязател" in result.error.lower() or "required" in result.error.lower() or "параметр" in result.error.lower()


def test_physical_blocks_without_callback(tmp_path):
    """affects_physical_world без confirmation_callback — блокируется."""
    reg = _make_registry_with_tools(tmp_path)
    result = reg.execute("physical_action", target="door", username="boss")
    assert not result.success, "Физическое действие без callback должно блокироваться"
    assert "confirmation" in result.error.lower() or "подтвержд" in result.error.lower()


def test_physical_allowed_with_callback(tmp_path):
    """affects_physical_world с одобренным callback — выполняется."""
    reg = _make_registry_with_tools(tmp_path)
    reg.confirmation_callback = lambda name, params, user: True
    result = reg.execute("physical_action", target="door", username="boss")
    assert result.success, f"С одобренным callback должно выполниться: {result.error}"


def test_physical_blocked_by_callback_reject(tmp_path):
    """affects_physical_world с отклонённым callback — блокируется."""
    reg = _make_registry_with_tools(tmp_path)
    reg.confirmation_callback = lambda name, params, user: False
    result = reg.execute("physical_action", target="door", username="boss")
    assert not result.success
    assert "подтвержд" in result.error.lower() or "confirmation" in result.error.lower() or "одобрено" in result.error.lower()


def test_role_check_blocks_guest(tmp_path):
    """requires_role=[boss,creator] — guest не проходит (если auth задан)."""
    reg = _make_registry_with_tools(tmp_path)
    class FakeAuth:
        def check_role(self, username, roles):
            return username == "boss"
    reg.auth = FakeAuth()
    result = reg.execute("physical_action", target="door", username="guest")
    assert not result.success, "Guest не должен пройти role check"
    assert "роль" in result.error.lower() or "прав" in result.error.lower()


def test_tool_not_found(tmp_path):
    """Несуществующий инструмент — ошибка."""
    reg = _make_registry_with_tools(tmp_path)
    result = reg.execute("nonexistent_tool")
    assert not result.success
    assert "не найден" in result.error.lower()
