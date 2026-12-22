"""Zero-API-Key FastMCP Server exposing stateless, batch-oriented analytics tools."""

from __future__ import annotations

import json
import logging
from typing import Any

from mcp.server.fastmcp import FastMCP
from pydantic import ValidationError

from app.config import get_settings
from app.db.database import get_sync_connection, init_db_sync
from app.db.repositories import (
    get_pipeline_status_snapshot,
    log_pipeline_event,
    refresh_channel_status,
    refresh_video_status_from_chunks,
    resolve_channel_id,
)
from app.schemas.mcp_tools import (
    BatchSaveReceipt,
    MasterTaxonomy,
    Pass1BatchItem,
    Pass1Result,
    Pass2BatchItem,
    Pass2BatchResponse,
    Pass2Result,
    PipelineStatusResponse,
)
from app.services.ingestion import ingest_youtube_channel
from app.services.taxonomy import (
    get_active_taxonomy,
    get_raw_topic_rollup,
    save_master_taxonomy as persist_master_taxonomy,
)

logger = logging.getLogger(__name__)

mcp = FastMCP(
    "youtube-topic-analytics",
    instructions=(
        "Zero-API-Key YouTube Channel Topic Analytics Server. "
        "Workflow: 1) ingest_channel(url) -> 2) Loop get_next_pass1_batch + save_pass1_batch "
        "until remaining_chunks == 0 -> 3) get_all_raw_topics -> synthesize 10-20 mutually exclusive "
        "Master Topics -> save_master_taxonomy -> 4) Loop get_next_pass2_batch + save_pass2_batch "
        "until remaining_chunks == 0. Always call get_pipeline_status() first when resuming."
    ),
)


def _ensure_db() -> Any:
    settings = get_settings()
    db_path = settings.resolved_db_path()
    init_db_sync(db_path)
    return settings, db_path


@mcp.tool()
def ingest_channel(channel_url: str, max_videos: int | None = None) -> dict[str, Any]:
    """
    Fetch YouTube channel metadata via yt-dlp, extract subtitles (EN/AR/Darija/FR),
    fall back to temporary audio + faster-whisper only if subtitles are missing (deleting
    temp audio immediately), and split transcripts into zero-gap 5–8 minute chunks in SQLite.
    Idempotent: already-chunked videos are skipped on re-runs.
    """
    settings, db_path = _ensure_db()
    return ingest_youtube_channel(
        channel_url=channel_url,
        settings=settings,
        db_path=db_path,
        max_videos=max_videos,
    )


@mcp.tool()
def get_pipeline_status(channel_id: str | None = None) -> dict[str, Any]:
    """
    Return exact counts of videos and chunks per state (pending, pass1_done, pass2_done,
    failed, skipped), current Master Taxonomy status, and next_recommended_action.
    Safe to call at the start of any new session to resume seamlessly.
    """
    _, db_path = _ensure_db()
    with get_sync_connection(db_path) as conn:
        status: PipelineStatusResponse = get_pipeline_status_snapshot(conn, channel_id=channel_id)
        return status.model_dump()


@mcp.tool()
def get_next_pass1_batch(limit: int = 15, channel_id: str | None = None) -> dict[str, Any]:
    """
    Fetch the next batch of unclassified ('pending') chunks with compact transcript_text
    (timestamps & redundant whitespace stripped) for bulk Pass 1 open topic extraction.
    """
    _, db_path = _ensure_db()
    safe_limit = max(1, min(int(limit), 40))

    with get_sync_connection(db_path) as conn:
        resolved_id = resolve_channel_id(conn, channel_id)
        if not resolved_id:
            return {"channel_id": None, "remaining_chunks": 0, "chunks": []}

        rem_row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM chunks WHERE channel_id = ? AND status = 'pending'",
            (resolved_id,),
        ).fetchone()
        remaining = int(rem_row["cnt"]) if rem_row else 0

        rows = conn.execute(
            """
            SELECT c.id AS chunk_id, v.title AS video_title, c.duration_sec, c.compact_text
            FROM chunks c
            JOIN videos v ON v.id = c.video_id
            WHERE c.channel_id = ? AND c.status = 'pending'
            ORDER BY c.id ASC
            LIMIT ?
            """,
            (resolved_id, safe_limit),
        ).fetchall()

        chunks = [
            Pass1BatchItem(
                chunk_id=int(r["chunk_id"]),
                video_title=str(r["video_title"]),
                duration_sec=round(float(r["duration_sec"]), 1),
                transcript_text=str(r["compact_text"]),
            ).model_dump()
            for r in rows
        ]
        return {
            "channel_id": resolved_id,
            "remaining_chunks": remaining,
            "batch_size": len(chunks),
            "chunks": chunks,
        }


@mcp.tool()
def save_pass1_batch(results: list[Pass1Result], channel_id: str | None = None) -> dict[str, Any]:
    """
    Validate and idempotently persist Pass 1 raw topics, sub-topics, and summaries to SQLite,
    marking each saved chunk 'pass1_done'. Safe to retry across chat sessions.
    """
    _, db_path = _ensure_db()
    saved = 0
    errors: list[dict[str, Any]] = []
    touched_videos: set[str] = set()

    with get_sync_connection(db_path) as conn:
        resolved_id = resolve_channel_id(conn, channel_id)
        if not resolved_id:
            return BatchSaveReceipt(
                saved_count=0,
                rejected_count=len(results),
                errors=[{"error": "No active channel found in SQLite."}],
                remaining_in_stage=0,
            ).model_dump()

        for raw_item in results:
            try:
                item = raw_item if isinstance(raw_item, Pass1Result) else Pass1Result.model_validate(raw_item)
            except ValidationError as exc:
                errors.append({"item": str(raw_item)[:120], "error": str(exc)})
                continue

            chunk_row = conn.execute(
                "SELECT id, video_id FROM chunks WHERE id = ? AND channel_id = ?",
                (item.chunk_id, resolved_id),
            ).fetchone()
            if not chunk_row:
                errors.append({"chunk_id": item.chunk_id, "error": "Chunk not found for active channel."})
                continue

            conn.execute(
                """
                INSERT INTO pass1_results (chunk_id, raw_topic, sub_topics_json, summary, source_engine)
                VALUES (?, ?, ?, ?, 'mcp_agent')
                ON CONFLICT(chunk_id) DO UPDATE SET
                    raw_topic = excluded.raw_topic,
                    sub_topics_json = excluded.sub_topics_json,
                    summary = excluded.summary,
                    source_engine = 'mcp_agent'
                """,
                (
                    item.chunk_id,
                    item.raw_topic,
                    json.dumps(item.sub_topics, ensure_ascii=False),
                    item.summary,
                ),
            )
            conn.execute(
                """
                UPDATE chunks
                SET status = CASE WHEN status = 'pass2_done' THEN 'pass2_done' ELSE 'pass1_done' END,
                    error_message = NULL,
                    updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                WHERE id = ?
                """,
                (item.chunk_id,),
            )
            touched_videos.add(str(chunk_row["video_id"]))
            saved += 1

        for vid in touched_videos:
            refresh_video_status_from_chunks(conn, vid)

        refresh_channel_status(conn, resolved_id)
        rem_row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM chunks WHERE channel_id = ? AND status = 'pending'",
            (resolved_id,),
        ).fetchone()
        remaining = int(rem_row["cnt"]) if rem_row else 0

        if saved > 0:
            log_pipeline_event(
                conn,
                event_type="pass1_saved",
                message=f"Saved {saved} Pass 1 classifications ({remaining} pending chunks remaining).",
                channel_id=resolved_id,
            )
        conn.commit()

    return BatchSaveReceipt(
        saved_count=saved,
        rejected_count=len(errors),
        errors=errors,
        remaining_in_stage=remaining,
    ).model_dump()


@mcp.tool()
def get_all_raw_topics(channel_id: str | None = None) -> dict[str, Any]:
    """
    Return aggregated Pass 1 raw_topic labels with chunk count, duration (seconds & minutes),
    and time-weighted share percentage so the Agent can synthesize 10–20 Master Topics.
    """
    _, db_path = _ensure_db()
    with get_sync_connection(db_path) as conn:
        return get_raw_topic_rollup(conn, channel_id=channel_id)


@mcp.tool()
def save_master_taxonomy(taxonomy: MasterTaxonomy, channel_id: str | None = None) -> dict[str, Any]:
    """
    Save and optionally lock (default lock=True) the standardized Master Taxonomy in SQLite
    for dashboard review and strict Pass 2 classification.
    """
    _, db_path = _ensure_db()
    parsed = taxonomy if isinstance(taxonomy, MasterTaxonomy) else MasterTaxonomy.model_validate(taxonomy)
    with get_sync_connection(db_path) as conn:
        return persist_master_taxonomy(conn, parsed, channel_id=channel_id, source_engine="mcp_agent")


@mcp.tool()
def get_next_pass2_batch(limit: int = 20, channel_id: str | None = None) -> dict[str, Any]:
    """
    Fetch up to `limit` chunks awaiting Pass 2 classification ('pass1_done') alongside the
    locked Master Taxonomy keys (returned once at the top level to save Agent context tokens).
    """
    _, db_path = _ensure_db()
    safe_limit = max(1, min(int(limit), 50))

    with get_sync_connection(db_path) as conn:
        resolved_id = resolve_channel_id(conn, channel_id)
        if not resolved_id:
            return {"error": "No active channel found in SQLite."}

        tax = get_active_taxonomy(conn, channel_id=resolved_id, require_locked=True)
        if not tax:
            return {
                "error": (
                    "No locked Master Taxonomy found. Call get_all_raw_topics(), synthesize "
                    "10–20 categories, and call save_master_taxonomy(lock=True) first."
                )
            }

        rem_row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM chunks WHERE channel_id = ? AND status = 'pass1_done'",
            (resolved_id,),
        ).fetchone()
        remaining = int(rem_row["cnt"]) if rem_row else 0

        rows = conn.execute(
            """
            SELECT c.id AS chunk_id, v.title AS video_title, c.duration_sec, c.compact_text
            FROM chunks c
            JOIN videos v ON v.id = c.video_id
            WHERE c.channel_id = ? AND c.status = 'pass1_done'
            ORDER BY c.id ASC
            LIMIT ?
            """,
            (resolved_id, safe_limit),
        ).fetchall()

        allowed_topics = [
            {
                "topic_key": cat["topic_key"],
                "display_name": cat["display_name"],
                "inclusion_criteria": cat["inclusion_criteria"],
                "sub_topics": cat["sub_topics"],
            }
            for cat in tax["categories"]
        ]
        chunks = [
            Pass2BatchItem(
                chunk_id=int(r["chunk_id"]),
                video_title=str(r["video_title"]),
                duration_sec=round(float(r["duration_sec"]), 1),
                transcript_text=str(r["compact_text"]),
            )
            for r in rows
        ]
        return Pass2BatchResponse(
            taxonomy_id=int(tax["taxonomy_id"]),
            allowed_topics=allowed_topics,
            remaining_chunks=remaining,
            chunks=chunks,
        ).model_dump()


@mcp.tool()
def save_pass2_batch(results: list[Pass2Result], channel_id: str | None = None) -> dict[str, Any]:
    """
    Strictly validate that every master_topic matches an approved topic_key in the locked
    Master Taxonomy, persist valid classifications in SQLite, and mark chunks 'pass2_done'.
    """
    _, db_path = _ensure_db()
    saved = 0
    errors: list[dict[str, Any]] = []
    touched_videos: set[str] = set()

    with get_sync_connection(db_path) as conn:
        resolved_id = resolve_channel_id(conn, channel_id)
        if not resolved_id:
            return BatchSaveReceipt(
                saved_count=0,
                rejected_count=len(results),
                errors=[{"error": "No active channel found in SQLite."}],
                remaining_in_stage=0,
            ).model_dump()

        tax = get_active_taxonomy(conn, channel_id=resolved_id, require_locked=True)
        if not tax:
            return BatchSaveReceipt(
                saved_count=0,
                rejected_count=len(results),
                errors=[{"error": "No locked Master Taxonomy exists. Lock taxonomy before Pass 2."}],
                remaining_in_stage=0,
            ).model_dump()

        taxonomy_id = int(tax["taxonomy_id"])
        allowed_keys = {str(c["topic_key"]) for c in tax["categories"]}
        allowed_sorted = sorted(allowed_keys)

        for raw_item in results:
            try:
                item = raw_item if isinstance(raw_item, Pass2Result) else Pass2Result.model_validate(raw_item)
            except ValidationError as exc:
                errors.append({"item": str(raw_item)[:120], "error": str(exc)})
                continue

            if item.master_topic not in allowed_keys:
                errors.append(
                    {
                        "chunk_id": item.chunk_id,
                        "master_topic": item.master_topic,
                        "error": f"Invalid master_topic '{item.master_topic}'. Allowed keys: {allowed_sorted}",
                    }
                )
                continue

            chunk_row = conn.execute(
                "SELECT id, video_id FROM chunks WHERE id = ? AND channel_id = ?",
                (item.chunk_id, resolved_id),
            ).fetchone()
            if not chunk_row:
                errors.append({"chunk_id": item.chunk_id, "error": "Chunk not found for active channel."})
                continue

            conn.execute(
                """
                INSERT INTO pass2_results (
                    chunk_id, taxonomy_id, master_topic_key, sub_topic, confidence, rationale, source_engine
                )
                VALUES (?, ?, ?, ?, ?, ?, 'mcp_agent')
                ON CONFLICT(chunk_id) DO UPDATE SET
                    taxonomy_id = excluded.taxonomy_id,
                    master_topic_key = excluded.master_topic_key,
                    sub_topic = excluded.sub_topic,
                    confidence = excluded.confidence,
                    rationale = excluded.rationale,
                    source_engine = 'mcp_agent'
                """,
                (
                    item.chunk_id,
                    taxonomy_id,
                    item.master_topic,
                    item.sub_topic,
                    item.confidence,
                    item.rationale,
                ),
            )
            conn.execute(
                """
                UPDATE chunks
                SET status = 'pass2_done',
                    error_message = NULL,
                    updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                WHERE id = ?
                """,
                (item.chunk_id,),
            )
            touched_videos.add(str(chunk_row["video_id"]))
            saved += 1

        for vid in touched_videos:
            refresh_video_status_from_chunks(conn, vid)

        refresh_channel_status(conn, resolved_id)
        rem_row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM chunks WHERE channel_id = ? AND status = 'pass1_done'",
            (resolved_id,),
        ).fetchone()
        remaining = int(rem_row["cnt"]) if rem_row else 0

        if saved > 0:
            log_pipeline_event(
                conn,
                event_type="pass2_saved",
                message=f"Saved {saved} Pass 2 strict classifications ({remaining} remaining).",
                channel_id=resolved_id,
            )
        conn.commit()

    return BatchSaveReceipt(
        saved_count=saved,
        rejected_count=len(errors),
        errors=errors,
        remaining_in_stage=remaining,
    ).model_dump()
