"""Every test gets its own empty database and document folder (no mock users: NO_MOCK_DB)."""

from __future__ import annotations

import pytest

import db


@pytest.fixture(autouse=True)
def fresh_database(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    monkeypatch.setenv("DOCUMENTS_DIR", str(tmp_path / "documents"))
    monkeypatch.setenv("NO_MOCK_DB", "1")
    db.reset()
    yield
    db.reset()
