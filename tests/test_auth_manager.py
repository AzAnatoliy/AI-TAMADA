# AI-TAMADA — Тесты для AuthManager (P1)
# Проверяют: роли, матрица прав, сессии, check_role.

import sys
import os
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from tools.auth.auth_manager import AuthManager, ROLES


def _make_auth(tmp_path) -> AuthManager:
    db = str(tmp_path / "auth_test.db")
    auth = AuthManager(db_path=db)
    auth.create_user("guest_user", "guest", "Гость")
    auth.create_user("boss_user", "boss", "Босс")
    auth.create_user("creator_user", "creator", "Создатель")
    auth.create_user("admin_user", "admin", "Админ")
    return auth


def test_role_hierarchy(tmp_path):
    assert ROLES["guest"]["level"] == 0
    assert ROLES["boss"]["level"] == 1
    assert ROLES["creator"]["level"] == 2
    assert ROLES["admin"]["level"] == 3


def test_guest_cannot_control_devices(tmp_path):
    auth = _make_auth(tmp_path)
    assert not auth.check_permission("guest_user", "device.control")
    assert not auth.check_permission("guest_user", "projector.control")
    assert auth.check_permission("guest_user", "chat.read")


def test_boss_can_control_devices(tmp_path):
    auth = _make_auth(tmp_path)
    assert auth.check_permission("boss_user", "device.control")
    assert auth.check_permission("boss_user", "projector.control")
    assert auth.check_permission("boss_user", "chat.write")


def test_creator_can_create_agents(tmp_path):
    auth = _make_auth(tmp_path)
    assert auth.check_permission("creator_user", "agent.create")
    assert auth.check_permission("creator_user", "device.control")


def test_admin_can_everything(tmp_path):
    auth = _make_auth(tmp_path)
    assert auth.check_permission("admin_user", "system.config")
    assert auth.check_permission("admin_user", "system.restart")
    assert auth.check_permission("admin_user", "agent.create")


def test_nonexistent_user_no_perms(tmp_path):
    auth = _make_auth(tmp_path)
    assert not auth.check_permission("ghost", "chat.read")


def test_check_role_list(tmp_path):
    auth = _make_auth(tmp_path)
    assert not auth.check_role("guest_user", ["boss", "creator"])
    assert auth.check_role("boss_user", ["boss", "creator"])
    assert auth.check_role("creator_user", ["boss", "creator"])
    assert auth.check_role("admin_user", ["boss", "creator"])


def test_check_role_empty_list_allows_all(tmp_path):
    auth = _make_auth(tmp_path)
    assert auth.check_role("guest_user", [])


def test_session_create_and_verify(tmp_path):
    auth = _make_auth(tmp_path)
    token = auth.create_session("boss_user", ttl_hours=1)
    assert token
    user = auth.verify_session(token)
    assert user is not None
    assert user.username == "boss_user"
    assert user.role == "boss"


def test_session_expired(tmp_path):
    auth = _make_auth(tmp_path)
    token = auth.create_session("boss_user", ttl_hours=0)
    user = auth.verify_session(token)
    assert user is None


def test_session_invalid_token(tmp_path):
    auth = _make_auth(tmp_path)
    user = auth.verify_session("несуществующий_токен_12345")
    assert user is None


def test_critical_action_requires_creator(tmp_path):
    auth = _make_auth(tmp_path)
    assert not auth.check_critical_action("boss_user", "door.open")
    assert auth.check_critical_action("creator_user", "door.open")
    assert auth.check_critical_action("admin_user", "door.open")


def test_unknown_role_rejected(tmp_path):
    auth = _make_auth(tmp_path)
    try:
        auth.create_user("bad", "супербосс", "Супербосс")
        assert False, "Должна была быть ValueError"
    except ValueError:
        pass


def test_get_user_spaces_exact_match(tmp_path):
    auth = _make_auth(tmp_path)
    auth.create_space("arena", "Арена", "organizational", members=["john", "alex"])
    auth.create_space("event1", "Мероприятие", "event", members=["jo", "alex"])
    spaces = auth.get_user_spaces("john")
    ids = [s.id for s in spaces]
    assert "arena" in ids
    assert "event1" not in ids
