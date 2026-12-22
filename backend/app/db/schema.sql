-- =====================================================================
-- YouTube Channel Topic Analytics — Canonical SQLite Schema (WAL Mode)
-- Shared concurrently by FastMCP Server and FastAPI Dashboard Server.
-- =====================================================================

CREATE TABLE IF NOT EXISTS channels (
    id                  TEXT PRIMARY KEY,
    url                 TEXT NOT NULL UNIQUE,
    name                TEXT,
    handle              TEXT,
    is_active           INTEGER NOT NULL DEFAULT 1,
    pipeline_status     TEXT NOT NULL DEFAULT 'idle'
                        CHECK (pipeline_status IN (
                            'idle',
                            'ingesting',
                            'paused_rate_limit',
                            'pass1_in_progress',
                            'awaiting_taxonomy',
                            'taxonomy_locked',
                            'pass2_in_progress',
                            'completed',
                            'failed'
                        )),
    active_taxonomy_id  INTEGER,
    total_videos_found  INTEGER NOT NULL DEFAULT 0,
    last_error          TEXT,
    created_at          TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at          TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE TABLE IF NOT EXISTS videos (
    id                      TEXT PRIMARY KEY,
    channel_id              TEXT NOT NULL,
    title                   TEXT NOT NULL,
    url                     TEXT NOT NULL,
    published_at            TEXT,
    duration_sec            REAL NOT NULL CHECK (duration_sec >= 0),
    detected_language       TEXT,
    transcript_source       TEXT
                            CHECK (transcript_source IS NULL OR transcript_source IN (
                                'manual_sub', 'auto_sub', 'stt_faster_whisper',
                                'stt_groq', 'stt_openai'
                            )),
    chapters_json           TEXT,
    status                  TEXT NOT NULL DEFAULT 'discovered'
                            CHECK (status IN (
                                'discovered',
                                'pending',
                                'transcribed',
                                'chunked',
                                'pass1_done',
                                'pass2_done',
                                'failed',
                                'skipped'
                            )),
    retry_count             INTEGER NOT NULL DEFAULT 0,
    error_message           TEXT,
    created_at              TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at              TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    FOREIGN KEY (channel_id) REFERENCES channels(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_videos_channel_status
    ON videos(channel_id, status);
CREATE INDEX IF NOT EXISTS idx_videos_channel_published
    ON videos(channel_id, published_at);

CREATE TABLE IF NOT EXISTS transcript_segments (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id    TEXT NOT NULL,
    seq_idx     INTEGER NOT NULL,
    start_sec   REAL NOT NULL CHECK (start_sec >= 0),
    end_sec     REAL NOT NULL CHECK (end_sec >= start_sec),
    text        TEXT NOT NULL,
    UNIQUE (video_id, seq_idx),
    FOREIGN KEY (video_id) REFERENCES videos(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_transcript_segments_video
    ON transcript_segments(video_id, seq_idx);

CREATE TABLE IF NOT EXISTS chunks (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id        TEXT NOT NULL,
    channel_id      TEXT NOT NULL,
    chunk_index     INTEGER NOT NULL,
    start_sec       REAL NOT NULL CHECK (start_sec >= 0),
    end_sec         REAL NOT NULL CHECK (end_sec > start_sec),
    duration_sec    REAL GENERATED ALWAYS AS (end_sec - start_sec) STORED,
    chapter_title   TEXT,
    transcript_text TEXT NOT NULL,
    compact_text    TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'pass1_done', 'pass2_done', 'failed')),
    retry_count     INTEGER NOT NULL DEFAULT 0,
    error_message   TEXT,
    updated_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    UNIQUE (video_id, chunk_index),
    FOREIGN KEY (video_id) REFERENCES videos(id) ON DELETE CASCADE,
    FOREIGN KEY (channel_id) REFERENCES channels(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_chunks_channel_status_id
    ON chunks(channel_id, status, id);
CREATE INDEX IF NOT EXISTS idx_chunks_video
    ON chunks(video_id, chunk_index);

CREATE TABLE IF NOT EXISTS pass1_results (
    chunk_id        INTEGER PRIMARY KEY,
    raw_topic       TEXT NOT NULL,
    sub_topics_json TEXT NOT NULL,
    summary         TEXT NOT NULL,
    source_engine   TEXT NOT NULL DEFAULT 'mcp_agent',
    created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    FOREIGN KEY (chunk_id) REFERENCES chunks(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_pass1_raw_topic
    ON pass1_results(raw_topic);

CREATE TABLE IF NOT EXISTS taxonomies (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    channel_id      TEXT NOT NULL,
    version         INTEGER NOT NULL,
    status          TEXT NOT NULL DEFAULT 'draft'
                    CHECK (status IN ('draft', 'locked', 'superseded')),
    notes           TEXT,
    source_engine   TEXT NOT NULL DEFAULT 'mcp_agent',
    created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    locked_at       TEXT,
    UNIQUE (channel_id, version),
    FOREIGN KEY (channel_id) REFERENCES channels(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS taxonomy_topics (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    taxonomy_id         INTEGER NOT NULL,
    topic_key           TEXT NOT NULL,
    display_name        TEXT NOT NULL,
    description         TEXT NOT NULL,
    inclusion_criteria  TEXT NOT NULL,
    exclusion_criteria  TEXT NOT NULL DEFAULT '',
    sub_topics_json     TEXT NOT NULL,
    raw_topic_aliases   TEXT NOT NULL DEFAULT '[]',
    color_hex           TEXT NOT NULL DEFAULT '#6366f1',
    sort_order          INTEGER NOT NULL DEFAULT 0,
    UNIQUE (taxonomy_id, topic_key),
    FOREIGN KEY (taxonomy_id) REFERENCES taxonomies(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_taxonomy_topics_tax
    ON taxonomy_topics(taxonomy_id, sort_order);

CREATE TABLE IF NOT EXISTS pass2_results (
    chunk_id            INTEGER PRIMARY KEY,
    taxonomy_id         INTEGER NOT NULL,
    master_topic_key    TEXT NOT NULL,
    sub_topic           TEXT NOT NULL,
    confidence          REAL NOT NULL CHECK (confidence >= 0.0 AND confidence <= 1.0),
    rationale           TEXT,
    source_engine       TEXT NOT NULL DEFAULT 'mcp_agent',
    created_at          TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    FOREIGN KEY (chunk_id) REFERENCES chunks(id) ON DELETE CASCADE,
    FOREIGN KEY (taxonomy_id) REFERENCES taxonomies(id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_pass2_taxonomy_topic
    ON pass2_results(taxonomy_id, master_topic_key, sub_topic);

CREATE TABLE IF NOT EXISTS pipeline_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    channel_id  TEXT,
    level       TEXT NOT NULL DEFAULT 'INFO' CHECK (level IN ('INFO', 'WARNING', 'ERROR')),
    event_type  TEXT NOT NULL,
    message     TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_pipeline_events_id
    ON pipeline_events(id DESC);
