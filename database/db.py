"""
SQLite database connection, initialization, cache-version tracking, and safe backup utilities.
All queries must use parameterized SQL via this module.
"""

from __future__ import annotations

import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator, Optional

from config import BACKUP_DIR, DATABASE_DIR, DATABASE_PATH

SCHEMA_PATH = DATABASE_DIR / "schema.sql"

_cache_lock = threading.Lock()
_cache_version: int = 1


def get_db_path() -> Path:
    """Resolve active SQLite database path (allows test overrides via env)."""
    override = os.environ.get("SMART_KRISHI_DB_PATH", "").strip()
    if override:
        return Path(override)
    return DATABASE_PATH


def get_cache_version() -> int:
    with _cache_lock:
        return _cache_version


def bump_cache_version() -> int:
    """Invalidate in-memory assistant/service caches immediately after admin writes."""
    global _cache_version
    with _cache_lock:
        _cache_version += 1
        return _cache_version


def create_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    target = Path(db_path) if db_path else get_db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    return conn


@contextmanager
def get_db(db_path: Optional[Path] = None) -> Iterator[sqlite3.Connection]:
    """Context-managed SQLite connection with automatic commit/rollback."""
    conn = create_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_schema(db_path: Optional[Path] = None) -> None:
    """Execute schema.sql idempotently and migrate new columns safely if needed."""
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    with get_db(db_path) as conn:
        conn.executescript(schema_sql)
        cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(admin_users)").fetchall()
        }
        if "mobile" not in cols:
            conn.execute("ALTER TABLE admin_users ADD COLUMN mobile TEXT NOT NULL DEFAULT ''")
        if "district_id" not in cols:
            conn.execute("ALTER TABLE admin_users ADD COLUMN district_id INTEGER")


def create_database_backup(db_path: Optional[Path] = None) -> Path:
    """Create a consistent hot backup using SQLite online backup API."""
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_file = BACKUP_DIR / f"smart_krishi_backup_{timestamp}.db"
    with get_db(db_path) as src_conn:
        dst_conn = sqlite3.connect(str(backup_file))
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
    return backup_file
