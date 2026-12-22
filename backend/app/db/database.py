"""Sync and Async SQLite connection managers configured for concurrent WAL mode."""

from __future__ import annotations

import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Iterator

if TYPE_CHECKING:
    import aiosqlite

_SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"

_PRAGMAS = (
    "PRAGMA journal_mode = WAL;",
    "PRAGMA synchronous = NORMAL;",
    "PRAGMA foreign_keys = ON;",
    "PRAGMA busy_timeout = 10000;",
)


def _read_schema_sql() -> str:
    return _SCHEMA_PATH.read_text(encoding="utf-8")


def init_db_sync(db_path: Path) -> None:
    """Create database file, enable WAL mode, and apply canonical schema."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=10.0)
    try:
        for pragma in _PRAGMAS:
            conn.execute(pragma)
        conn.executescript(_read_schema_sql())
        conn.commit()
    finally:
        conn.close()


@contextmanager
def get_sync_connection(db_path: Path) -> Iterator[sqlite3.Connection]:
    """Yield a WAL-configured synchronous sqlite3 connection."""
    conn = sqlite3.connect(str(db_path), timeout=10.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        for pragma in _PRAGMAS:
            conn.execute(pragma)
        yield conn
    finally:
        conn.close()


async def init_db_async(db_path: Path) -> None:
    """Initialize schema asynchronously via aiosqlite."""
    import aiosqlite

    db_path.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(str(db_path), timeout=10.0) as conn:
        for pragma in _PRAGMAS:
            await conn.execute(pragma)
        await conn.executescript(_read_schema_sql())
        await conn.commit()


@asynccontextmanager
async def get_async_connection(db_path: Path) -> AsyncIterator[aiosqlite.Connection]:
    """Yield a WAL-configured asynchronous aiosqlite connection."""
    import aiosqlite

    conn = await aiosqlite.connect(str(db_path), timeout=10.0)
    conn.row_factory = aiosqlite.Row
    try:
        for pragma in _PRAGMAS:
            await conn.execute(pragma)
        yield conn
    finally:
        await conn.close()
