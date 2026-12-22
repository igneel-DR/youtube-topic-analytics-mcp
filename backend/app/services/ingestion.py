"""Two-stage rate-limit resilient YouTube channel ingestion pipeline.

Stage 1 — Fast Flat Discovery (`extract_flat=True`):
    Fetches all 200+ video IDs, titles, and durations in a few paginated requests
    and immediately persists them in SQLite with status `discovered`.

Stage 2 — Throttled Subtitle Extraction (one video at a time):
    Iterates strictly over SQLite rows with status `discovered`, using randomized
    human-like delays (`sleep_interval=6`, `max_sleep_interval=15`,
    `sleep_interval_subtitles=5`), optional browser cookies (`YT_COOKIES_BROWSER`
    or `YT_COOKIES_FILE`), and `skip_download=True`. Detects HTTP 429 / Too Many
    Requests and cleanly pauses or waits out a cooldown without losing progress.
"""

from __future__ import annotations

import hashlib
import logging
import random
import time
from pathlib import Path
from typing import Any

from app.config import Settings
from app.db.database import get_sync_connection
from app.db.repositories import log_pipeline_event, upsert_channel, upsert_video
from app.services.chunker import chunk_transcript
from app.services.transcriber import (
    YouTubeRateLimitError,
    fetch_video_transcript,
    is_rate_limit_error,
)

logger = logging.getLogger(__name__)


def _normalize_channel_url(channel_url: str) -> str:
    url = channel_url.strip().rstrip("/")
    if not url.endswith(("/videos", "/streams", "/shorts")):
        return f"{url}/videos"
    return url


def _format_upload_date(raw_date: str | None) -> str | None:
    if not raw_date:
        return None
    s = str(raw_date).strip()
    if len(s) == 8 and s.isdigit():
        return f"{s[0:4]}-{s[4:6]}-{s[6:8]}"
    return s[:10] if len(s) >= 10 else s


def _derive_channel_id(info: dict[str, Any], channel_url: str) -> str:
    if info.get("channel_id"):
        return str(info["channel_id"])
    if info.get("id"):
        return str(info["id"])
    return "ch_" + hashlib.sha256(channel_url.encode("utf-8")).hexdigest()[:12]


def _apply_cookie_opts(opts: dict[str, Any], settings: Settings) -> None:
    """Attach optional browser cookies or cookies.txt file to yt-dlp options."""
    cookies_file = settings.effective_cookies_file
    cookies_browser = settings.effective_cookies_browser
    if cookies_file:
        opts["cookiefile"] = str(cookies_file)
    elif cookies_browser:
        opts["cookiesfrombrowser"] = (cookies_browser,)


def discover_channel_videos(
    channel_url: str,
    settings: Settings,
    db_path: Path,
    max_videos: int | None = None,
) -> tuple[str, str | None, int]:
    """
    Stage 1 — Fast Flat Discovery using `extract_flat=True`.
    Persists all newly discovered videos into SQLite with status `discovered`.
    Existing videos in later states (`chunked`, `pass1_done`, `pass2_done`, etc.)
    are never downgraded.
    """
    import yt_dlp

    normalized_url = _normalize_channel_url(channel_url)
    flat_opts: dict[str, Any] = {
        "extract_flat": True,
        "skip_download": True,
        "quiet": True,
        "no_warnings": True,
        "ignoreerrors": True,
    }
    _apply_cookie_opts(flat_opts, settings)
    if max_videos:
        flat_opts["playlistend"] = max_videos

    logger.info("Stage 1: Fast flat discovery from %s", normalized_url)
    with yt_dlp.YoutubeDL(flat_opts) as ydl:
        channel_info = ydl.extract_info(normalized_url, download=False)

    if not channel_info:
        raise ValueError(f"Could not extract metadata for channel URL: {channel_url}")

    channel_id = _derive_channel_id(channel_info, channel_url)
    channel_name = (
        channel_info.get("channel") or channel_info.get("uploader") or channel_info.get("title")
    )
    channel_handle = channel_info.get("uploader_id")
    raw_entries = [e for e in (channel_info.get("entries") or []) if e and e.get("id")]
    if max_videos:
        raw_entries = raw_entries[:max_videos]

    with get_sync_connection(db_path) as conn:
        upsert_channel(
            conn,
            channel_id=channel_id,
            url=channel_url.strip(),
            name=channel_name,
            handle=channel_handle,
            pipeline_status="ingesting",
        )
        for entry in raw_entries:
            video_id = str(entry["id"])
            video_url = entry.get("url") or f"https://www.youtube.com/watch?v={video_id}"
            if not str(video_url).startswith("http"):
                video_url = f"https://www.youtube.com/watch?v={video_id}"
            upsert_video(
                conn,
                video_id=video_id,
                channel_id=channel_id,
                title=str(entry.get("title") or video_id),
                url=video_url,
                published_at=_format_upload_date(entry.get("upload_date")),
                duration_sec=float(entry.get("duration") or 0.0),
                chapters=None,
                status="discovered",
            )
        conn.execute(
            "UPDATE channels SET total_videos_found = ? WHERE id = ?",
            (len(raw_entries), channel_id),
        )
        log_pipeline_event(
            conn,
            event_type="ingest_progress",
            message=(
                f"Stage 1 complete: {len(raw_entries)} videos discovered for "
                f"'{channel_name or channel_id}' (stored with status='discovered')."
            ),
            channel_id=channel_id,
        )
        conn.commit()

    return channel_id, channel_name, len(raw_entries)


def _build_stage2_ydl_opts(settings: Settings) -> dict[str, Any]:
    """Configure yt-dlp for gentle, single-video subtitle/metadata extraction."""
    opts: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "ignoreerrors": False,
        "skip_download": True,
        "writesubtitles": False,
        "writeautomaticsub": False,
        "sleep_interval": settings.yt_sleep_interval,
        "max_sleep_interval": max(settings.yt_max_sleep_interval, settings.yt_sleep_interval),
        "sleep_interval_subtitles": settings.yt_sleep_interval_subtitles,
    }
    _apply_cookie_opts(opts, settings)
    return opts


def ingest_youtube_channel(
    channel_url: str,
    settings: Settings,
    db_path: Path | None = None,
    max_videos: int | None = None,
    retry_failed: bool = False,
) -> dict[str, Any]:
    """
    Two-stage, resumable, rate-limit resilient YouTube channel ingestion:
      1. Fast flat discovery -> persist all video IDs/titles/durations as `discovered`.
      2. Process strictly `status='discovered'` rows one video at a time with human-like
         jittered delays and automatic HTTP 429 detection + pause/cooldown.
    """
    import yt_dlp

    target_db = db_path or settings.resolved_db_path()

    # Stage 1 — Fast flat discovery
    channel_id, channel_name, total_discovered = discover_channel_videos(
        channel_url=channel_url,
        settings=settings,
        db_path=target_db,
        max_videos=max_videos,
    )

    with get_sync_connection(target_db) as conn:
        if retry_failed:
            conn.execute(
                """
                UPDATE videos
                SET status = 'discovered',
                    updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                WHERE channel_id = ? AND status = 'failed'
                """,
                (channel_id,),
            )
            conn.commit()

        queue_rows = conn.execute(
            """
            SELECT id, title, url, duration_sec
            FROM videos
            WHERE channel_id = ? AND status = 'discovered'
            ORDER BY rowid ASC
            """,
            (channel_id,),
        ).fetchall()
        already_done_row = conn.execute(
            """
            SELECT COUNT(*) AS cnt FROM videos
            WHERE channel_id = ? AND status IN ('chunked', 'pass1_done', 'pass2_done', 'skipped')
            """,
            (channel_id,),
        ).fetchone()
        skipped_count = int(already_done_row["cnt"]) if already_done_row else 0

    ingested_count = 0
    failed_count = 0
    chunks_created = 0
    paused_on_429 = False

    ydl_opts = _build_stage2_ydl_opts(settings)
    sleep_min = settings.yt_sleep_interval
    sleep_max = max(settings.yt_max_sleep_interval, sleep_min)

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        idx = 0
        while idx < len(queue_rows):
            row = queue_rows[idx]
            video_id = str(row["id"])
            video_url = str(row["url"])
            fallback_title = str(row["title"] or video_id)

            # Human-like randomized pacing between videos (skip delay before first video)
            if idx > 0 and sleep_max > 0:
                delay = random.uniform(sleep_min, sleep_max)
                logger.info("Throttling %.1fs before video %s (%d/%d)", delay, video_id, idx + 1, len(queue_rows))
                time.sleep(delay)

            try:
                video_info = ydl.extract_info(video_url, download=False)
                if not video_info:
                    raise RuntimeError("yt-dlp returned empty video info (private or removed).")

                title = str(video_info.get("title") or fallback_title)
                duration_sec = float(video_info.get("duration") or row["duration_sec"] or 0.0)
                published_at = _format_upload_date(video_info.get("upload_date"))
                chapters = video_info.get("chapters") or None

                if duration_sec <= 0:
                    with get_sync_connection(target_db) as conn:
                        conn.execute(
                            """
                            UPDATE videos
                            SET title = ?, published_at = COALESCE(?, published_at),
                                status = 'skipped',
                                updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                            WHERE id = ?
                            """,
                            (title, published_at, video_id),
                        )
                        conn.commit()
                    skipped_count += 1
                    idx += 1
                    continue

                # Fetch subtitles (subtitle-first, raises YouTubeRateLimitError on 429)
                segments, lang, source = fetch_video_transcript(video_id, video_url, video_info, settings)
                if not segments:
                    with get_sync_connection(target_db) as conn:
                        conn.execute(
                            """
                            UPDATE videos
                            SET title = ?, published_at = COALESCE(?, published_at),
                                duration_sec = ?, status = 'failed',
                                error_message = ?,
                                updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                            WHERE id = ?
                            """,
                            (
                                title,
                                published_at,
                                duration_sec,
                                "No subtitles available and STT fallback unavailable/empty.",
                                video_id,
                            ),
                        )
                        log_pipeline_event(
                            conn,
                            event_type="error",
                            level="WARNING",
                            message=f"No transcript available for '{title}' ({video_id}).",
                            channel_id=channel_id,
                        )
                        conn.commit()
                    failed_count += 1
                    idx += 1
                    continue

                chunks = chunk_transcript(
                    segments=segments,
                    video_duration_sec=duration_sec,
                    chapters=chapters,
                    min_chunk_sec=settings.min_chunk_sec,
                    target_chunk_sec=settings.target_chunk_sec,
                    max_chunk_sec=settings.max_chunk_sec,
                    min_chapter_sec=settings.min_chapter_sec,
                )

                with get_sync_connection(target_db) as conn:
                    conn.execute("DELETE FROM transcript_segments WHERE video_id = ?", (video_id,))
                    conn.executemany(
                        """
                        INSERT INTO transcript_segments (video_id, seq_idx, start_sec, end_sec, text)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        [(video_id, i, s.start_sec, s.end_sec, s.text) for i, s in enumerate(segments)],
                    )
                    conn.execute("DELETE FROM chunks WHERE video_id = ?", (video_id,))
                    conn.executemany(
                        """
                        INSERT INTO chunks (
                            video_id, channel_id, chunk_index, start_sec, end_sec,
                            chapter_title, transcript_text, compact_text, status
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending')
                        """,
                        [
                            (
                                video_id,
                                channel_id,
                                c.chunk_index,
                                c.start_sec,
                                c.end_sec,
                                c.chapter_title,
                                c.transcript_text,
                                c.compact_text,
                            )
                            for c in chunks
                        ],
                    )
                    conn.execute(
                        """
                        UPDATE videos
                        SET title = ?, published_at = COALESCE(?, published_at),
                            duration_sec = ?, detected_language = ?, transcript_source = ?,
                            status = 'chunked', error_message = NULL,
                            updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                        WHERE id = ?
                        """,
                        (title, published_at, duration_sec, lang, source, video_id),
                    )
                    log_pipeline_event(
                        conn,
                        event_type="ingest_progress",
                        message=f"Chunked '{title}' ({len(chunks)} chunks via {source}).",
                        channel_id=channel_id,
                    )
                    conn.commit()

                ingested_count += 1
                chunks_created += len(chunks)
                idx += 1

            except Exception as exc:
                if isinstance(exc, YouTubeRateLimitError) or is_rate_limit_error(exc):
                    # Keep this exact video at status='discovered' for zero-duplication resumption
                    cooldown = settings.yt_429_cooldown_sec
                    warning_msg = (
                        f"YouTube HTTP 429 rate limit hit on '{fallback_title}' ({video_id}). "
                        f"Progress saved cleanly at status='discovered'."
                    )
                    logger.warning(warning_msg)
                    with get_sync_connection(target_db) as conn:
                        conn.execute(
                            """
                            UPDATE videos
                            SET error_message = ?,
                                updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                            WHERE id = ?
                            """,
                            ("HTTP 429 rate limit — paused cleanly for resumption.", video_id),
                        )
                        conn.execute(
                            """
                            UPDATE channels
                            SET pipeline_status = 'paused_rate_limit',
                                last_error = ?,
                                updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                            WHERE id = ?
                            """,
                            (warning_msg, channel_id),
                        )
                        log_pipeline_event(
                            conn,
                            event_type="rate_limit_pause",
                            level="WARNING",
                            message=(
                                f"{warning_msg} "
                                + (
                                    f"Cooling down {int(cooldown)}s before retrying."
                                    if settings.yt_wait_on_429
                                    else "Paused ingestion — re-run later to resume from this exact video."
                                )
                            ),
                            channel_id=channel_id,
                        )
                        conn.commit()

                    if settings.yt_wait_on_429 and cooldown > 0:
                        time.sleep(cooldown)
                        # Re-attempt the exact same video index after cooldown
                        continue

                    paused_on_429 = True
                    break

                logger.warning("Failed ingesting video %s: %s", video_id, exc)
                failed_count += 1
                with get_sync_connection(target_db) as conn:
                    conn.execute(
                        """
                        UPDATE videos
                        SET status = 'failed',
                            error_message = ?,
                            retry_count = retry_count + 1,
                            updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                        WHERE id = ?
                        """,
                        (str(exc)[:500], video_id),
                    )
                    conn.commit()
                idx += 1

    with get_sync_connection(target_db) as conn:
        if not paused_on_429:
            conn.execute(
                """
                UPDATE channels
                SET pipeline_status = CASE
                        WHEN pipeline_status = 'ingesting' THEN 'idle'
                        ELSE pipeline_status
                    END,
                    last_error = NULL,
                    updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                WHERE id = ?
                """,
                (channel_id,),
            )
            log_pipeline_event(
                conn,
                event_type="ingest_progress",
                message=(
                    f"Ingestion finished: {ingested_count} new videos chunked "
                    f"({chunks_created} chunks), {skipped_count} already done/skipped, "
                    f"{failed_count} failed."
                ),
                channel_id=channel_id,
            )
            conn.commit()

        remaining_row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM videos WHERE channel_id = ? AND status = 'discovered'",
            (channel_id,),
        ).fetchone()
        remaining_discovered = int(remaining_row["cnt"]) if remaining_row else 0

    return {
        "channel_id": channel_id,
        "channel_name": channel_name,
        "videos_discovered": total_discovered,
        "videos_ingested": ingested_count,
        "videos_skipped": skipped_count,
        "videos_failed": failed_count,
        "videos_remaining_discovered": remaining_discovered,
        "chunks_created": chunks_created,
        "paused_on_429": paused_on_429,
    }
