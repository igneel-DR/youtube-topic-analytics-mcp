"""Shared synchronous repository helpers for SQLite state transitions & event logging."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from app.schemas.mcp_tools import PipelineStatusResponse


def log_pipeline_event(
    conn: sqlite3.Connection,
    event_type: str,
    message: str,
    channel_id: str | None = None,
    level: str = "INFO",
) -> None:
    """Append an event row used by FastAPI's cross-process SSE watcher."""
    conn.execute(
        """
        INSERT INTO pipeline_events (channel_id, level, event_type, message)
        VALUES (?, ?, ?, ?)
        """,
        (channel_id, level, event_type, message[:1000]),
    )


def resolve_channel_id(conn: sqlite3.Connection, channel_id: str | None = None) -> str | None:
    """Return explicit channel_id or the most recently active channel."""
    if channel_id:
        row = conn.execute("SELECT id FROM channels WHERE id = ?", (channel_id,)).fetchone()
        return str(row["id"]) if row else None
    row = conn.execute(
        """
        SELECT id FROM channels
        ORDER BY is_active DESC, updated_at DESC
        LIMIT 1
        """
    ).fetchone()
    return str(row["id"]) if row else None


def upsert_channel(
    conn: sqlite3.Connection,
    channel_id: str,
    url: str,
    name: str | None = None,
    handle: str | None = None,
    pipeline_status: str = "ingesting",
) -> None:
    """Insert or update a channel and mark it active."""
    conn.execute("UPDATE channels SET is_active = 0 WHERE id != ?", (channel_id,))
    conn.execute(
        """
        INSERT INTO channels (id, url, name, handle, is_active, pipeline_status, updated_at)
        VALUES (?, ?, ?, ?, 1, ?, strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
        ON CONFLICT(id) DO UPDATE SET
            url = excluded.url,
            name = COALESCE(excluded.name, channels.name),
            handle = COALESCE(excluded.handle, channels.handle),
            is_active = 1,
            pipeline_status = excluded.pipeline_status,
            updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
        """,
        (channel_id, url, name, handle, pipeline_status),
    )


def upsert_video(
    conn: sqlite3.Connection,
    *,
    video_id: str,
    channel_id: str,
    title: str,
    url: str,
    published_at: str | None,
    duration_sec: float,
    chapters: list[dict[str, Any]] | None = None,
    status: str = "pending",
) -> None:
    """Idempotently upsert video metadata without downgrading completed states."""
    chapters_json = json.dumps(chapters, ensure_ascii=False) if chapters else None
    conn.execute(
        """
        INSERT INTO videos (
            id, channel_id, title, url, published_at, duration_sec, chapters_json, status
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            title = excluded.title,
            published_at = COALESCE(excluded.published_at, videos.published_at),
            duration_sec = CASE WHEN excluded.duration_sec > 0 THEN excluded.duration_sec ELSE videos.duration_sec END,
            chapters_json = COALESCE(excluded.chapters_json, videos.chapters_json),
            updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
        """,
        (video_id, channel_id, title, url, published_at, max(0.0, duration_sec), chapters_json, status),
    )


def refresh_video_status_from_chunks(conn: sqlite3.Connection, video_id: str) -> None:
    """Promote parent video status once all of its chunks reach pass1_done or pass2_done."""
    rows = conn.execute(
        "SELECT status, COUNT(*) AS cnt FROM chunks WHERE video_id = ? GROUP BY status",
        (video_id,),
    ).fetchall()
    if not rows:
        return
    counts = {str(r["status"]): int(r["cnt"]) for r in rows}
    total = sum(counts.values())
    if counts.get("pass2_done", 0) == total:
        new_status = "pass2_done"
    elif counts.get("pass1_done", 0) + counts.get("pass2_done", 0) == total:
        new_status = "pass1_done"
    else:
        return
    conn.execute(
        """
        UPDATE videos
        SET status = ?, updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
        WHERE id = ? AND status != ?
        """,
        (new_status, video_id, new_status),
    )


def refresh_channel_status(conn: sqlite3.Connection, channel_id: str) -> str:
    """Compute and persist accurate channel-level pipeline_status from DB state."""
    chunk_rows = conn.execute(
        "SELECT status, COUNT(*) AS cnt FROM chunks WHERE channel_id = ? GROUP BY status",
        (channel_id,),
    ).fetchall()
    c_counts = {str(r["status"]): int(r["cnt"]) for r in chunk_rows}
    total_chunks = sum(c_counts.values())

    tax_row = conn.execute(
        """
        SELECT t.status
        FROM channels ch
        LEFT JOIN taxonomies t ON t.id = ch.active_taxonomy_id
        WHERE ch.id = ?
        """,
        (channel_id,),
    ).fetchone()
    tax_status = str(tax_row["status"]) if tax_row and tax_row["status"] else "none"

    if total_chunks == 0:
        status = "idle"
    elif c_counts.get("pass2_done", 0) == total_chunks:
        status = "completed"
    elif tax_status == "locked" and c_counts.get("pass2_done", 0) > 0:
        status = "pass2_in_progress"
    elif tax_status == "locked":
        status = "taxonomy_locked"
    elif c_counts.get("pending", 0) == 0 and c_counts.get("pass1_done", 0) > 0:
        status = "awaiting_taxonomy"
    elif c_counts.get("pass1_done", 0) > 0:
        status = "pass1_in_progress"
    else:
        status = "idle"

    conn.execute(
        """
        UPDATE channels
        SET pipeline_status = ?, updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
        WHERE id = ?
        """,
        (status, channel_id),
    )
    return status


def get_pipeline_status_snapshot(
    conn: sqlite3.Connection,
    channel_id: str | None = None,
) -> PipelineStatusResponse:
    """Build exact PipelineStatusResponse for MCP and REST endpoints."""
    resolved_id = resolve_channel_id(conn, channel_id)
    if not resolved_id:
        return PipelineStatusResponse(
            channel_id=None,
            channel_name=None,
            channel_url=None,
            pipeline_status="idle",
            videos={"discovered": 0, "pending": 0, "transcribed": 0, "chunked": 0, "pass1_done": 0, "pass2_done": 0, "failed": 0, "skipped": 0},
            chunks={"pending": 0, "pass1_done": 0, "pass2_done": 0, "failed": 0},
            taxonomy_status="none",
            taxonomy_topic_count=0,
            next_recommended_action="Call ingest_channel(channel_url) to ingest a YouTube channel.",
        )

    ch = conn.execute("SELECT * FROM channels WHERE id = ?", (resolved_id,)).fetchone()
    video_counts = {
        "discovered": 0,
        "pending": 0,
        "transcribed": 0,
        "chunked": 0,
        "pass1_done": 0,
        "pass2_done": 0,
        "failed": 0,
        "skipped": 0,
    }
    for row in conn.execute(
        "SELECT status, COUNT(*) AS cnt FROM videos WHERE channel_id = ? GROUP BY status",
        (resolved_id,),
    ).fetchall():
        video_counts[str(row["status"])] = int(row["cnt"])

    chunk_counts = {"pending": 0, "pass1_done": 0, "pass2_done": 0, "failed": 0}
    for row in conn.execute(
        "SELECT status, COUNT(*) AS cnt FROM chunks WHERE channel_id = ? GROUP BY status",
        (resolved_id,),
    ).fetchall():
        chunk_counts[str(row["status"])] = int(row["cnt"])

    tax_status = "none"
    tax_topic_count = 0
    if ch["active_taxonomy_id"]:
        t_row = conn.execute(
            "SELECT id, status FROM taxonomies WHERE id = ?",
            (ch["active_taxonomy_id"],),
        ).fetchone()
        if t_row:
            tax_status = str(t_row["status"])
            cnt_row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM taxonomy_topics WHERE taxonomy_id = ?",
                (t_row["id"],),
            ).fetchone()
            tax_topic_count = int(cnt_row["cnt"]) if cnt_row else 0
    else:
        t_row = conn.execute(
            "SELECT id, status FROM taxonomies WHERE channel_id = ? ORDER BY version DESC LIMIT 1",
            (resolved_id,),
        ).fetchone()
        if t_row:
            tax_status = str(t_row["status"])
            cnt_row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM taxonomy_topics WHERE taxonomy_id = ?",
                (t_row["id"],),
            ).fetchone()
            tax_topic_count = int(cnt_row["cnt"]) if cnt_row else 0

    total_chunks = sum(chunk_counts.values())
    if total_chunks == 0:
        next_action = "No chunks found yet. Call ingest_channel(channel_url) to transcribe and chunk videos."
    elif chunk_counts["pending"] > 0:
        next_action = f"Call get_next_pass1_batch(limit=15) to classify {chunk_counts['pending']} pending chunks."
    elif tax_status != "locked":
        next_action = "Call get_all_raw_topics(), synthesize 10–20 Master Topics, then call save_master_taxonomy(...)."
    elif chunk_counts["pass1_done"] > 0:
        next_action = f"Call get_next_pass2_batch(limit=20) to strictly classify {chunk_counts['pass1_done']} remaining chunks."
    elif chunk_counts["failed"] > 0:
        next_action = f"All ready chunks processed. {chunk_counts['failed']} chunks failed and may need inspection."
    else:
        next_action = "All chunks classified! View the exact time-weighted analytics in the dashboard."

    return PipelineStatusResponse(
        channel_id=str(ch["id"]),
        channel_name=ch["name"],
        channel_url=str(ch["url"]),
        pipeline_status=str(ch["pipeline_status"]),
        videos=video_counts,
        chunks=chunk_counts,
        taxonomy_status=tax_status,
        taxonomy_topic_count=tax_topic_count,
        next_recommended_action=next_action,
    )
