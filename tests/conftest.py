"""Pytest fixtures providing an isolated SQLite database and FastAPI TestClient."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from database.db import bump_cache_version
from database.seed_data import seed_database


@pytest.fixture()
def isolated_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db_file = tmp_path / "test_smart_krishi.db"
    monkeypatch.setenv("SMART_KRISHI_DB_PATH", str(db_file))
    seed_database(db_path=db_file)
    bump_cache_version()
    return db_file


@pytest.fixture()
def client(isolated_db: Path) -> TestClient:
    from app import create_app

    app = create_app()
    with TestClient(app) as tc:
        yield tc
