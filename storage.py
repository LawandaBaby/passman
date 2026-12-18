"""Хранилище на SQLite. Логин, пароль и заметки шифруются, заголовок и URL хранятся открыто
(чтобы список и поиск работали без расшифровки всей базы)."""
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional

import crypto_utils as cu

VERIFIER_PLAIN = "passman-vault-v1"

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS entries (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    title      TEXT NOT NULL,
    url        TEXT NOT NULL DEFAULT '',
    username   BLOB NOT NULL,
    password   BLOB NOT NULL,
    notes      BLOB NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


class VaultError(Exception):
    pass


class VaultLockedError(VaultError):
    pass


class WrongPasswordError(VaultError):
    pass


@dataclass
class Entry:
    title: str
    password: str = ""
    username: str = ""
    url: str = ""
    notes: str = ""
    id: Optional[int] = None
    created_at: str = ""
    updated_at: str = ""


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Vault:
    def __init__(self, path: str, kdf_n: int = cu.SCRYPT_N):
        self.path = path
        self._kdf_n = kdf_n
        self._key: Optional[bytes] = None
        with self._db() as db:
            db.executescript(SCHEMA)

    # ---------- служебное ----------
    @contextmanager
    def _db(self):
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _meta(self, key: str):
        with self._db() as db:
            row = db.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None

    def _require_key(self) -> bytes:
        if self._key is None:
            raise VaultLockedError("Хранилище заблокировано")
        return self._key

    # ---------- мастер-пароль ----------
    def is_initialized(self) -> bool:
        return self._meta("salt") is not None

    @property
    def is_unlocked(self) -> bool:
        return self._key is not None

    def create(self, master_password: str) -> None:
        if self.is_initialized():
            raise VaultError("Хранилище уже создано")
        if len(master_password) < 8:
            raise VaultError("Мастер-пароль должен содержать не менее 8 символов")
        salt = cu.new_salt()
        key = cu.derive_key(master_password, salt, n=self._kdf_n)
        verifier = cu.encrypt(key, VERIFIER_PLAIN, b"verifier")
        with self._db() as db:
            db.executemany(
                "INSERT INTO meta (key, value) VALUES (?, ?)",
                [("salt", salt), ("kdf_n", str(self._kdf_n).encode()), ("verifier", verifier)],
            )
        self._key = key

    def unlock(self, master_password: str) -> None:
        salt = self._meta("salt")
        verifier = self._meta("verifier")
        kdf_n = self._meta("kdf_n")
        if salt is None or verifier is None or kdf_n is None:
            raise VaultError("Хранилище не создано")
        key = cu.derive_key(master_password, salt, n=int(kdf_n))
        try:
            ok = cu.decrypt(key, verifier, b"verifier") == VERIFIER_PLAIN
        except cu.DecryptError:
            ok = False
        if not ok:
            raise WrongPasswordError("Неверный мастер-пароль")
        self._key = key

    def lock(self) -> None:
        self._key = None

    # ---------- записи ----------
    @staticmethod
    def _validate(entry: Entry) -> None:
        if not entry.title.strip():
            raise VaultError("Название не может быть пустым")
        if not entry.password:
            raise VaultError("Пароль не может быть пустым")

    def add_entry(self, entry: Entry) -> int:
        key = self._require_key()
        self._validate(entry)
        now = _now()
        with self._db() as db:
            cur = db.execute(
                "INSERT INTO entries (title, url, username, password, notes, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (entry.title.strip(), entry.url.strip(),
                 cu.encrypt(key, entry.username, b"username"),
                 cu.encrypt(key, entry.password, b"password"),
                 cu.encrypt(key, entry.notes, b"notes"),
                 now, now),
            )
            return cur.lastrowid

    def update_entry(self, entry: Entry) -> None:
        key = self._require_key()
        self._validate(entry)
        if entry.id is None:
            raise VaultError("Не указан идентификатор записи")
        with self._db() as db:
            cur = db.execute(
                "UPDATE entries SET title=?, url=?, username=?, password=?, notes=?, updated_at=?"
                " WHERE id=?",
                (entry.title.strip(), entry.url.strip(),
                 cu.encrypt(key, entry.username, b"username"),
                 cu.encrypt(key, entry.password, b"password"),
                 cu.encrypt(key, entry.notes, b"notes"),
                 _now(), entry.id),
            )
            if cur.rowcount == 0:
                raise VaultError("Запись не найдена")

    def delete_entry(self, entry_id: int) -> None:
        self._require_key()
        with self._db() as db:
            cur = db.execute("DELETE FROM entries WHERE id = ?", (entry_id,))
            if cur.rowcount == 0:
                raise VaultError("Запись не найдена")

    def get_entry(self, entry_id: int) -> Entry:
        key = self._require_key()
        with self._db() as db:
            row = db.execute("SELECT * FROM entries WHERE id = ?", (entry_id,)).fetchone()
        if row is None:
            raise VaultError("Запись не найдена")
        return Entry(
            id=row["id"], title=row["title"], url=row["url"],
            username=cu.decrypt(key, row["username"], b"username"),
            password=cu.decrypt(key, row["password"], b"password"),
            notes=cu.decrypt(key, row["notes"], b"notes"),
            created_at=row["created_at"], updated_at=row["updated_at"],
        )

    def list_entries(self, query: str = "") -> List[Entry]:
        """Список для таблицы: без пароля и заметок. Поиск по названию, URL и логину."""
        key = self._require_key()
        with self._db() as db:
            rows = db.execute(
                "SELECT id, title, url, username, created_at, updated_at FROM entries"
            ).fetchall()
        q = query.strip().casefold()
        result = []
        for row in rows:
            username = cu.decrypt(key, row["username"], b"username")
            if q and not any(q in v.casefold() for v in (row["title"], row["url"], username)):
                continue
            result.append(Entry(
                id=row["id"], title=row["title"], url=row["url"], username=username,
                created_at=row["created_at"], updated_at=row["updated_at"],
            ))
        result.sort(key=lambda e: e.title.casefold())
        return result
