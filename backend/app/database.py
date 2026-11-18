"""Database engines.

Two separate SQLite stores:
* sentinel.db   - application records. Contains MASKED content only.
* pii_vault.db  - restricted store with raw emails and original->placeholder mappings.
                  Never queried by API list/detail endpoints and never sent to models.
"""
from __future__ import annotations

import os
import stat
from contextlib import contextmanager
from typing import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import settings


class Base(DeclarativeBase):
    pass


class VaultBase(DeclarativeBase):
    pass


def _make_engine(url: str):
    kwargs = {}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    engine = create_engine(url, future=True, **kwargs)

    if url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _pragma(dbapi_conn, _):  # pragma: no cover - trivial
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("PRAGMA foreign_keys=ON")
            cur.close()

    return engine


engine = _make_engine(settings.database_url)
vault_engine = _make_engine(settings.vault_database_url)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, future=True)
VaultSessionLocal = sessionmaker(bind=vault_engine, expire_on_commit=False, future=True)


def _restrict_vault_file() -> None:
    url = settings.vault_database_url
    if url.startswith("sqlite:///"):
        path = url.replace("sqlite:///", "", 1)
        if os.path.exists(path):
            try:  # best effort; on Windows this only toggles read-only bits
                os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
            except OSError:
                pass


def init_db() -> None:
    from . import models  # noqa: F401  (register tables)

    Base.metadata.create_all(engine)
    VaultBase.metadata.create_all(vault_engine)
    _restrict_vault_file()


def reset_db() -> None:
    from . import models  # noqa: F401

    Base.metadata.drop_all(engine)
    VaultBase.metadata.drop_all(vault_engine)
    init_db()


@contextmanager
def session_scope() -> Iterator[Session]:
    s = SessionLocal()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


@contextmanager
def vault_scope() -> Iterator[Session]:
    s = VaultSessionLocal()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


def get_db() -> Iterator[Session]:
    s = SessionLocal()
    try:
        yield s
    finally:
        s.close()
