from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

ROLES = ("manager", "staff", "supply_chain")
ROLE_DASHBOARDS = {
    "manager": ("manager", "supply_chain"),
    "staff": ("staff",),
    "supply_chain": ("supply_chain",),
}
PASSWORD_ITERATIONS = 600_000
MIN_PASSWORD_LENGTH = 6


def initialize_auth_database(database_path: Path) -> None:
    with closing(sqlite3.connect(database_path, timeout=10)) as connection:
        with connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    username TEXT PRIMARY KEY COLLATE NOCASE,
                    role TEXT NOT NULL CHECK (role IN ('manager', 'staff', 'supply_chain')),
                    password_salt BLOB NOT NULL,
                    password_hash BLOB NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )


def user_count(database_path: Path) -> int:
    with closing(sqlite3.connect(database_path, timeout=10)) as connection:
        row = connection.execute("SELECT COUNT(*) FROM users").fetchone()
    return int(row[0])


def create_user(
    database_path: Path,
    username: str,
    password: str,
    role: str,
    *,
    only_if_empty: bool = False,
) -> str:
    normalized_username = username.strip()
    if not normalized_username or len(normalized_username) > 64:
        raise ValueError("Username must be between 1 and 64 characters.")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(
            f"Password must be at least {MIN_PASSWORD_LENGTH} characters long."
        )
    if role not in ROLES:
        raise ValueError("Choose a valid account role.")

    salt = secrets.token_bytes(16)
    password_hash = _hash_password(password, salt)
    try:
        with closing(sqlite3.connect(database_path, timeout=10)) as connection:
            connection.execute("BEGIN IMMEDIATE")
            if only_if_empty and connection.execute(
                "SELECT EXISTS(SELECT 1 FROM users)"
            ).fetchone()[0]:
                raise ValueError("Initial setup has already been completed.")
            connection.execute(
                """
                INSERT INTO users (username, role, password_salt, password_hash)
                VALUES (?, ?, ?, ?)
                """,
                (normalized_username, role, salt, password_hash),
            )
            connection.commit()
    except sqlite3.IntegrityError as error:
        if "users.username" in str(error):
            raise ValueError("That username is already in use.") from error
        raise
    return normalized_username


def authenticate_user(
    database_path: Path,
    username: str,
    password: str,
    selected_role: str,
) -> dict[str, str] | None:
    if selected_role not in ROLES or not username.strip():
        return None

    with closing(sqlite3.connect(database_path, timeout=10)) as connection:
        connection.row_factory = sqlite3.Row
        row = connection.execute(
            """
            SELECT username, role, password_salt, password_hash
            FROM users
            WHERE username = ?
            """,
            (username.strip(),),
        ).fetchone()

    if row is None:
        return None
    candidate_hash = _hash_password(password, row["password_salt"])
    if row["role"] != selected_role or not hmac.compare_digest(
        candidate_hash,
        row["password_hash"],
    ):
        return None
    return {"username": row["username"], "role": row["role"]}


def get_user_role(database_path: Path, username: str) -> str | None:
    with closing(sqlite3.connect(database_path, timeout=10)) as connection:
        row = connection.execute(
            "SELECT role FROM users WHERE username = ?",
            (username,),
        ).fetchone()
    return str(row[0]) if row else None


def list_users(database_path: Path) -> list[dict[str, str]]:
    with closing(sqlite3.connect(database_path, timeout=10)) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            "SELECT username, role, created_at FROM users ORDER BY username"
        ).fetchall()
    return [dict(row) for row in rows]


def _hash_password(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PASSWORD_ITERATIONS,
    )
