"""Cross-process WAL-mode SQLite watcher broadcasting real-time SSE updates."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from app.db.database import get_sync_connection
from app.db.repositories import get_pipeline_status_snapshot

logger = logging.getLogger(__name__)


class SQLiteEventBroadcaster:
    """
    Polls SQLite `PRAGMA data_version` and `pipeline_events` cursor so writes made by
    the standalone FastMCP server process trigger instant SSE pushes to the React UI.
    """

    def __init__(self, db_path: Path, poll_interval_sec: float = 1.0) -> None:
        self._db_path = db_path
        self._poll_interval = poll_interval_sec
        self._subscribers: set[asyncio.Queue[tuple[str, dict[str, Any]]]] = set()
        self._task: asyncio.Task[None] | None = None
        self._last_data_version: int = -1
        self._last_event_id: int = 0

    async def start(self) -> None:
        if self._task is not None:
            return
        with get_sync_connection(self._db_path) as conn:
            row = conn.execute("SELECT COALESCE(MAX(id), 0) AS max_id FROM pipeline_events").fetchone()
            self._last_event_id = int(row["max_id"]) if row else 0
            dv_row = conn.execute("PRAGMA data_version;").fetchone()
            self._last_data_version = int(dv_row[0]) if dv_row else 0
        self._task = asyncio.create_task(self._watch_loop())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    def _publish(self, event_name: str, payload: dict[str, Any]) -> None:
        for queue in list(self._subscribers):
            if queue.full():
                try:
                    queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            queue.put_nowait((event_name, payload))

    async def _watch_loop(self) -> None:
        while True:
            try:
                await asyncio.sleep(self._poll_interval)
                if not self._subscribers:
                    continue

                with get_sync_connection(self._db_path) as conn:
                    dv_row = conn.execute("PRAGMA data_version;").fetchone()
                    current_dv = int(dv_row[0]) if dv_row else 0

                    event_rows = conn.execute(
                        """
                        SELECT id, channel_id, level, event_type, message, created_at
                        FROM pipeline_events
                        WHERE id > ?
                        ORDER BY id ASC
                        LIMIT 50
                        """,
                        (self._last_event_id,),
                    ).fetchall()

                    if event_rows or current_dv != self._last_data_version:
                        self._last_data_version = current_dv
                        for r in event_rows:
                            self._last_event_id = max(self._last_event_id, int(r["id"]))
                            self._publish(
                                "pipeline_event",
                                {
                                    "id": int(r["id"]),
                                    "channel_id": r["channel_id"],
                                    "level": str(r["level"]),
                                    "event_type": str(r["event_type"]),
                                    "message": str(r["message"]),
                                    "created_at": str(r["created_at"]),
                                },
                            )
                        snapshot = get_pipeline_status_snapshot(conn).model_dump()
                        self._publish("status_update", snapshot)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.debug("SSE watcher poll error: %s", exc)

    async def stream(self, channel_id: str | None = None) -> AsyncIterator[str]:
        queue: asyncio.Queue[tuple[str, dict[str, Any]]] = asyncio.Queue(maxsize=100)
        self._subscribers.add(queue)
        try:
            # Send immediate snapshot on connect
            with get_sync_connection(self._db_path) as conn:
                snapshot = get_pipeline_status_snapshot(conn, channel_id=channel_id).model_dump()
            yield f"event: status_update\ndata: {json.dumps(snapshot, ensure_ascii=False)}\n\n"

            while True:
                try:
                    event_name, data = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield f"event: {event_name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
                except asyncio.TimeoutError:
                    # Heartbeat keeps proxy/browser connections open
                    yield ": keepalive\n\n"
        finally:
            self._subscribers.discard(queue)
