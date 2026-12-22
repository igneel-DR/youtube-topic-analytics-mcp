"""Shared pytest fixtures using an isolated temporary WAL-mode SQLite database."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.config import get_settings
from app.db.database import get_sync_connection, init_db_sync


@pytest.fixture()
def temp_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db_file = tmp_path / "test_topic_analytics.db"
    monkeypatch.setenv("SQLITE_DB_PATH", str(db_file))
    monkeypatch.setenv("TMP_AUDIO_DIR", str(tmp_path / "tmp_audio"))
    get_settings.cache_clear()
    init_db_sync(db_file)
    yield db_file
    get_settings.cache_clear()


@pytest.fixture()
def seeded_db(temp_db: Path) -> Path:
    """Seed one channel with 10 videos & chunks designed to expose video-count bias."""
    with get_sync_connection(temp_db) as conn:
        conn.execute(
            """
            INSERT INTO channels (id, url, name, handle, is_active, pipeline_status, total_videos_found)
            VALUES ('ch_test', 'https://www.youtube.com/@test', 'Test Channel', '@test', 1, 'idle', 10)
            """
        )
        # 9 short videos (10 min = 600s each) = 5400s total
        for i in range(9):
            vid = f"short_{i:02d}"
            conn.execute(
                """
                INSERT INTO videos (id, channel_id, title, url, published_at, duration_sec, status)
                VALUES (?, 'ch_test', ?, ?, '2025-01-15', 600, 'chunked')
                """,
                (vid, f"Short Video {i}", f"https://www.youtube.com/watch?v={vid}"),
            )
            conn.execute(
                """
                INSERT INTO chunks (video_id, channel_id, chunk_index, start_sec, end_sec, transcript_text, compact_text, status)
                VALUES (?, 'ch_test', 0, 0, 600, 'Discussion about Topic A startups and funding.', 'Discussion about Topic A startups and funding.', 'pending')
                """,
                (vid,),
            )

        # 1 long video (90 min = 5400s) = 5400s total
        conn.execute(
            """
            INSERT INTO videos (id, channel_id, title, url, published_at, duration_sec, status)
            VALUES ('long_00', 'ch_test', 'Deep Dive AI', 'https://www.youtube.com/watch?v=long_00', '2025-02-10', 5400, 'chunked')
            """
        )
        conn.execute(
            """
            INSERT INTO chunks (video_id, channel_id, chunk_index, start_sec, end_sec, transcript_text, compact_text, status)
            VALUES ('long_00', 'ch_test', 0, 0, 5400, 'Deep technical dive into AI architectures.', 'Deep technical dive into AI architectures.', 'pending')
            """
        )
        conn.commit()
    return temp_db
