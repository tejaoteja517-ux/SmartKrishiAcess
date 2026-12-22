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
        _migrate_daily_crop_prices_key(conn)


def _migrate_daily_crop_prices_key(conn: sqlite3.Connection) -> None:
    """Remove unit from the daily price uniqueness key and consolidate existing duplicates."""
    table_exists = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'daily_crop_prices'"
    ).fetchone()
    if not table_exists:
        return

    has_unit_in_unique_key = False
    for index_row in conn.execute("PRAGMA index_list(daily_crop_prices)").fetchall():
        if not index_row["unique"]:
            continue
        index_name = str(index_row["name"]).replace('"', '""')
        columns = {
            row["name"]
            for row in conn.execute(f'PRAGMA index_info("{index_name}")').fetchall()
        }
        if "unit" in columns:
            has_unit_in_unique_key = True
            break

    if not has_unit_in_unique_key:
        return

    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute(
        """
        DELETE FROM daily_crop_prices
        WHERE id NOT IN (
            SELECT id
            FROM (
                SELECT id,
                       ROW_NUMBER() OVER (
                           PARTITION BY crop_id, apmc_id, price_date
                           ORDER BY updated_at DESC, id DESC
                       ) AS duplicate_rank
                FROM daily_crop_prices
            )
            WHERE duplicate_rank = 1
        )
        """
    )
    conn.execute("DROP TABLE IF EXISTS daily_crop_prices_migration")
    conn.execute(
        """
        CREATE TABLE daily_crop_prices_migration (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            crop_id INTEGER NOT NULL,
            district_id INTEGER NOT NULL,
            apmc_id INTEGER NOT NULL,
            min_price REAL NOT NULL CHECK (min_price >= 0),
            max_price REAL NOT NULL CHECK (max_price >= min_price),
            modal_price REAL NOT NULL CHECK (modal_price >= min_price AND modal_price <= max_price),
            unit TEXT NOT NULL DEFAULT 'Quintal',
            price_date TEXT NOT NULL,
            source_id INTEGER,
            source_label TEXT NOT NULL DEFAULT 'Demo Sample Dataset',
            is_sample_data INTEGER NOT NULL DEFAULT 1,
            updated_by_admin_id INTEGER,
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (crop_id) REFERENCES crops(id) ON DELETE CASCADE,
            FOREIGN KEY (district_id) REFERENCES districts(id) ON DELETE RESTRICT,
            FOREIGN KEY (apmc_id) REFERENCES apmc_markets(id) ON DELETE RESTRICT,
            FOREIGN KEY (source_id) REFERENCES data_sources(id) ON DELETE SET NULL,
            FOREIGN KEY (updated_by_admin_id) REFERENCES admin_users(id) ON DELETE SET NULL,
            UNIQUE (crop_id, apmc_id, price_date)
        )
        """
    )
    conn.execute(
        """
        INSERT INTO daily_crop_prices_migration (
            id, crop_id, district_id, apmc_id, min_price, max_price, modal_price, unit,
            price_date, source_id, source_label, is_sample_data, updated_by_admin_id,
            created_at, updated_at
        )
        SELECT id, crop_id, district_id, apmc_id, min_price, max_price, modal_price, unit,
               price_date, source_id, source_label, is_sample_data, updated_by_admin_id,
               created_at, updated_at
        FROM daily_crop_prices
        """
    )
    conn.execute("DROP TABLE daily_crop_prices")
    conn.execute("ALTER TABLE daily_crop_prices_migration RENAME TO daily_crop_prices")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_prices_crop_district_date "
        "ON daily_crop_prices(crop_id, district_id, price_date DESC)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_prices_apmc_date "
        "ON daily_crop_prices(apmc_id, price_date DESC)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_prices_date_crop "
        "ON daily_crop_prices(price_date DESC, crop_id)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_prices_district_date "
        "ON daily_crop_prices(district_id, price_date DESC)"
    )
    conn.execute("PRAGMA foreign_keys = ON")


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
