"""AI-TAMADA — Ролевая модель и система прав (Этап 14).

Конституция §15:
- Роли: Гость, Босс, Создатель (Царь Батюшка), Админ
- Группы (Spaces): Организационные, Мероприятия, Временные (TTL)
- Матрица прав: Гость видит только чат и камеры. Босс управляет устройствами.
  Создатель имеет полный доступ и может создавать агентов.

SECURITY FIX (P0): типографские кавычки « » заменены на ASCII ".
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from typing import Optional
from pathlib import Path
import sqlite3

logger = logging.getLogger("tamada.auth")


# Роли в системе (Конституция §15)
ROLES = {
    "guest": {
        "name": "Гость",
        "level": 0,
        "description": "Видит только чат и камеры. Не управляет устройствами.",
        "permissions": ["chat.read", "camera.view", "profile.self"],
    },
    "boss": {
        "name": "Босс",
        "level": 1,
        "description": "Управляет устройствами (свет, проектор, звук).",
        "permissions": ["chat.read", "chat.write", "camera.view", "device.control",
                        "projector.control", "audio.control", "profile.self", "meeting.start"],
    },
    "creator": {
        "name": "Создатель (Царь Батюшка)",
        "level": 2,
        "description": "Полный доступ. Может создавать агентов, изменять конфигурацию.",
        "permissions": ["*"],  # Все права
    },
    "admin": {
        "name": "Админ",
        "level": 3,
        "description": "Технический администратор. Управляет пользователями и сервисами.",
        "permissions": ["*", "user.manage", "system.config", "system.restart"],
    },
}

# Матрица прав: действие → минимальная роль
PERMISSIONS_MATRIX = {
    # Чат и просмотр
    "chat.read": "guest",
    "chat.write": "boss",
    "camera.view": "guest",

    # Устройства (физический мир)
    "device.control": "boss",
    "projector.control": "boss",
    "audio.control": "boss",
    "light.control": "boss",

    # Презентации и конференции
    "meeting.start": "boss",
    "meeting.manage": "boss",
    "presentation.push": "boss",
    "window.lock": "boss",

    # Агенты и система
    "agent.create": "creator",
    "agent.manage": "creator",
    "system.config": "admin",
    "system.restart": "admin",
    "user.manage": "admin",

    # Профиль
    "profile.self": "guest",
    "voice.record": "guest",  # Гость может записать свой голос
}

# Критические действия (двойное подтверждение)
CRITICAL_ACTIONS = {
    "door.open": "creator",
    "door.close": "creator",
    "power.projector_cutoff": "creator",
    "system.shutdown": "admin",
}


@dataclass
class User:
    """Пользователь системы."""
    username: str
    role: str
    display_name: str = ""
    avatar: str = ""
    spaces: list[str] = field(default_factory=list)  # Группы, в которых состоит
    created_at: float = field(default_factory=time.time)
    last_active: float = field(default_factory=time.time)


@dataclass
class Space:
    """Группа (Space) — организационная единица."""
    id: str
    name: str
    type: str  # organizational, event, temporary
    members: list[str] = field(default_factory=list)
    ttl_hours: Optional[int] = None  # Для временных групп
    created_at: float = field(default_factory=time.time)


class AuthManager:
    """Менеджер авторизации и прав."""

    def __init__(self, db_path: str = "memory/auth.db"):
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS users (
                    username TEXT PRIMARY KEY,
                    role TEXT NOT NULL,
                    display_name TEXT,
                    avatar TEXT,
                    spaces_json TEXT,
                    created_at REAL,
                    last_active REAL
                );

                CREATE TABLE IF NOT EXISTS spaces (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    type TEXT NOT NULL,
                    members_json TEXT,
                    ttl_hours INTEGER,
                    created_at REAL
                );

                CREATE TABLE IF NOT EXISTS sessions (
                    token TEXT PRIMARY KEY,
                    username TEXT NOT NULL,
                    created_at REAL,
                    expires_at REAL,
                    FOREIGN KEY (username) REFERENCES users(username)
                );
            """)

    def create_user(self, username: str, role: str, display_name: str = None) -> User:
        """Создать пользователя."""
        if role not in ROLES:
            raise ValueError(f"Неизвестная роль: {role}")

        user = User(
            username=username,
            role=role,
            display_name=display_name or username,
        )

        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT OR REPLACE INTO users
                (username, role, display_name, avatar, spaces_json, created_at, last_active)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                user.username, user.role, user.display_name, user.avatar,
                json.dumps(user.spaces), user.created_at, user.last_active,
            ))

        logger.info(f"Пользователь создан: {username} ({role})")
        return user

    def get_user(self, username: str) -> Optional[User]:
        """Получить пользователя."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT * FROM users WHERE username = ?", (username,)
            ).fetchone()

        if not row:
            return None

        return User(
            username=row["username"],
            role=row["role"],
            display_name=row["display_name"],
            avatar=row["avatar"],
            spaces=json.loads(row["spaces_json"] or "[]"),
            created_at=row["created_at"],
            last_active=row["last_active"],
        )

    def check_permission(self, username: str, permission: str) -> bool:
        """Проверить, есть ли у пользователя право."""
        user = self.get_user(username)
        if not user:
            return False

        role_config = ROLES.get(user.role)
        if not role_config:
            return False

        # Создатель и админ — всё могут
        if "*" in role_config["permissions"]:
            return True

        # Проверка по матрице прав
        required_role = PERMISSIONS_MATRIX.get(permission)
        if not required_role:
            return False

        user_level = role_config["level"]
        required_level = ROLES[required_role]["level"]
        return user_level >= required_level

    def check_critical_action(self, username: str, action: str) -> bool:
        """Проверка критического действия (двойное подтверждение)."""
        required_role = CRITICAL_ACTIONS.get(action)
        if not required_role:
            return True  # Не критическое

        user = self.get_user(username)
        if not user:
            return False

        user_level = ROLES[user.role]["level"]
        required_level = ROLES[required_role]["level"]
        return user_level >= required_level

    def create_space(self, space_id: str, name: str, space_type: str,
                     members: list[str] = None, ttl_hours: int = None) -> Space:
        """Создать группу (Space)."""
        space = Space(
            id=space_id,
            name=name,
            type=space_type,
            members=members or [],
            ttl_hours=ttl_hours if space_type == "temporary" else None,
        )

        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT OR REPLACE INTO spaces
                (id, name, type, members_json, ttl_hours, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                space.id, space.name, space.type,
                json.dumps(space.members), space.ttl_hours, space.created_at,
            ))

        logger.info(f"Группа создана: {space_id} ({space_type})")
        return space

    def get_user_spaces(self, username: str) -> list[Space]:
        """Получить группы пользователя.

        FIX: раньше был LIKE %username% — давал ложные срабатывания
        (поиск 'jo' матчил 'john'). Теперь фильтруем в Python после
        загрузки всех строк: точное совпадение по элементу списка.
        """
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("SELECT * FROM spaces").fetchall()

        result = []
        for r in rows:
            members = json.loads(r["members_json"] or "[]")
            if username in members:
                result.append(Space(
                    id=r["id"],
                    name=r["name"],
                    type=r["type"],
                    members=members,
                    ttl_hours=r["ttl_hours"],
                    created_at=r["created_at"],
                ))
        return result

    def create_session(self, username: str, ttl_hours: int = 24) -> str:
        """Создать сессию (токен)."""
        import secrets
        token = secrets.token_urlsafe(32)
        now = time.time()

        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT INTO sessions (token, username, created_at, expires_at)
                VALUES (?, ?, ?, ?)
            """, (token, username, now, now + ttl_hours * 3600))

        return token

    def verify_session(self, token: str) -> Optional[User]:
        """Проверить сессию."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT * FROM sessions WHERE token = ? AND expires_at > ?",
                (token, time.time())
            ).fetchone()

        if not row:
            return None

        return self.get_user(row["username"])


if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")

    auth = AuthManager()

    # Создать Царя Батюшку
    auth.create_user("tsar_batyushka", "creator", "Царь Батюшка")
    auth.create_user("guest_1", "guest", "Гость 1")
    auth.create_user("boss_1", "boss", "Босс 1")

    # Проверка прав
    print("Права guest_1 на device.control:", auth.check_permission("guest_1", "device.control"))
    print("Права boss_1 на device.control:", auth.check_permission("boss_1", "device.control"))
    print("Права tsar_batyushka на agent.create:", auth.check_permission("tsar_batyushka", "agent.create"))

    # Сессия
    token = auth.create_session("tsar_batyushka")
    user = auth.verify_session(token)
    print(f"Сессия: {user.username} ({user.role})")
