import os
import sqlite3
from contextlib import contextmanager
from hashlib import scrypt
from pathlib import Path
from secrets import compare_digest, token_bytes

from dotenv import load_dotenv


def database_path() -> Path:
    load_dotenv()
    default = Path(__file__).resolve().parents[1] / "data" / "rag.sqlite3"
    return Path(os.getenv("RAG_SQLITE_PATH", str(default))).expanduser()


@contextmanager
def connect(path: Path):
    database = sqlite3.connect(path)
    database.row_factory = sqlite3.Row
    database.execute("PRAGMA foreign_keys = ON")
    try:
        with database:
            yield database
    finally:
        database.close()


def initialize_database(*, sync_admin_password: bool = False) -> Path:
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    os.close(os.open(path, os.O_CREAT | os.O_RDWR, 0o600))
    with connect(path) as database:
        database.executescript("""
            CREATE TABLE IF NOT EXISTS accounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                salt BLOB NOT NULL,
                password_hash BLOB NOT NULL
            );
            CREATE TABLE IF NOT EXISTS admin_accounts (
                account_id INTEGER PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS web_search_defaults (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                settings TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS conversations (
                account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
                id TEXT NOT NULL,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                messages TEXT NOT NULL,
                version INTEGER NOT NULL DEFAULT 1,
                PRIMARY KEY (account_id, id)
            );
        """)
        username = os.getenv("RAG_LOGIN_USERNAME", "").strip()
        password = os.getenv("RAG_LOGIN_PASSWORD", "")
        if username and password:
            account = database.execute("""
                SELECT accounts.*, admin_accounts.account_id AS admin_id
                FROM accounts LEFT JOIN admin_accounts ON admin_accounts.account_id = accounts.id
                WHERE username = ?
            """, (username,)).fetchone()
            if account is None:
                account_id = create_account(database, username, password, seed=True)
                if account_id is not None:
                    database.execute("INSERT INTO admin_accounts VALUES (?)", (account_id,))
            elif account["admin_id"] is None or sync_admin_password:
                if sync_admin_password and not 6 <= len(password) <= 1024:
                    raise ValueError("RAG_LOGIN_PASSWORD phải dài 6–1024 ký tự.")
                matches = compare_digest(
                    password_hash(password, account["salt"]), account["password_hash"]
                )
                if account["admin_id"] is None and matches:
                    database.execute(
                        "INSERT INTO admin_accounts VALUES (?) ON CONFLICT DO NOTHING",
                        (account["id"],),
                    )
                elif account["admin_id"] is not None and not matches:
                    update_password(database, username, password)
    return path


def password_hash(password: str, salt: bytes) -> bytes:
    return scrypt(password.encode("utf-8"), salt=salt, n=32768, r=8, p=3, maxmem=64 * 1024**2)


def update_password(database, username: str, password: str) -> bool:
    salt = token_bytes(16)
    result = database.execute(
        "UPDATE accounts SET salt = ?, password_hash = ? WHERE username = ?",
        (salt, password_hash(password, salt), username),
    )
    return result.rowcount == 1


def create_account(database, username: str, password: str, *, seed: bool = False) -> int | None:
    if not 1 <= len(username) <= 128 or not 6 <= len(password) <= 1024:
        raise ValueError("Tên đăng nhập dài 1–128 ký tự, mật khẩu dài 6–1024 ký tự.")
    salt = token_bytes(16)
    conflict_clause = " ON CONFLICT(username) DO NOTHING" if seed else ""
    result = database.execute(
        "INSERT INTO accounts (username, salt, password_hash) VALUES (?, ?, ?)" + conflict_clause,
        (username, salt, password_hash(password, salt)),
    )

    return result.lastrowid if result.rowcount else None


def register_account(path: Path, username: str, password: str) -> int:
    with connect(path) as database:
        account_id = create_account(database, username, password)
        assert account_id is not None
        return account_id


def authenticate(path: Path, username: str, password: str) -> int | None:
    with connect(path) as database:
        account = database.execute(
            "SELECT id, salt, password_hash FROM accounts WHERE username = ?", (username,)
        ).fetchone()
    salt = account["salt"] if account else bytes(16)
    expected = account["password_hash"] if account else bytes(64)
    valid = compare_digest(password_hash(password, salt), expected)
    return account["id"] if account and valid else None
