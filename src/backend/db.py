"""Database connection and document storage.

DATABASE_URL (default: SQLite in storage/css.db next to this file) and DOCUMENTS_DIR
(default: storage/documents) are read when first used, so tests can point them at a
temporary folder and call reset(). The tables are created on first use; there are no
migrations yet, so a changed table needs a fresh database. Then the mock users of
mock_data.py are added, unless NO_MOCK_DB is set.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated

from fastapi import Depends
from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlmodel import Session, SQLModel, create_engine

import models  # noqa: F401  (registers the tables with SQLModel.metadata)

STORAGE_DIR = Path(__file__).parent / "storage"

_engine: Engine | None = None


def engine() -> Engine:
    global _engine
    if _engine is None:
        url = os.environ.get("DATABASE_URL") or f"sqlite:///{STORAGE_DIR / 'css.db'}"
        sqlite = url.startswith("sqlite:///")
        if sqlite:
            Path(url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
        _engine = create_engine(url, connect_args={"check_same_thread": False} if sqlite else {})
        if sqlite:
            # SQLite checks foreign keys only when asked, per connection.
            event.listen(_engine, "connect", lambda connection, _: connection.execute("PRAGMA foreign_keys=ON"))
        SQLModel.metadata.create_all(_engine)
        import mock_data  # here, not at the top: it imports modules that import db

        if mock_data.enabled():
            mock_data.seed(_engine)
    return _engine


def reset() -> None:
    """Forgets the engine, so the next use reads DATABASE_URL again (tests)."""
    global _engine
    if _engine is not None:
        _engine.dispose()
    _engine = None


def get_session() -> Iterator[Session]:
    with Session(engine()) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]


def documents_dir() -> Path:
    return Path(os.environ.get("DOCUMENTS_DIR") or STORAGE_DIR / "documents")
