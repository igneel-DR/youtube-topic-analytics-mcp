"""Master Taxonomy management service: raw rollup, save, edit, merge, and lock."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from app.db.repositories import log_pipeline_event, refresh_channel_status, resolve_channel_id
from app.schemas.mcp_tools import MasterTaxonomy

# Accessible, high-contrast qualitative palette for up to 20 Master Topics
TOPIC_PALETTE = [
    "#6366f1", "#10b981", "#f59e0b", "#ec4899", "#06b6d4",
    "#8b5cf6", "#ef4444", "#14b8a6", "#f97316", "#3b82f6",
    "#84cc16", "#a855f7", "#eab308", "#0ea5e9", "#f43f5e",
    "#22c55e", "#d946ef", "#64748b", "#fb7185", "#2dd4bf",
]


def get_raw_topic_rollup(
    conn: sqlite3.Connection,
    channel_id: str | None = None,
) -> dict[str, Any]:
    """Aggregate Pass 1 raw_topic entries weighted strictly by chunk duration in seconds."""
    resolved_id = resolve_channel_id(conn, channel_id)
    if not resolved_id:
        return {"channel_id": None, "total_duration_sec": 0.0, "unique_raw_topics": 0, "raw_topics": []}

    rows = conn.execute(
        """
        SELECT
            p1.raw_topic,
            COUNT(*) AS chunk_count,
            SUM(c.duration_sec) AS total_duration_sec
        FROM pass1_results p1
        JOIN chunks c ON c.id = p1.chunk_id
        WHERE c.channel_id = ?
        GROUP BY p1.raw_topic
        ORDER BY total_duration_sec DESC, chunk_count DESC
        """,
        (resolved_id,),
    ).fetchall()

    total_dur = sum(float(r["total_duration_sec"] or 0.0) for r in rows)
    items = []
    for r in rows:
        dur = float(r["total_duration_sec"] or 0.0)
        pct = (dur / total_dur * 100.0) if total_dur > 0 else 0.0
        items.append(
            {
                "raw_topic": str(r["raw_topic"]),
                "chunk_count": int(r["chunk_count"]),
                "duration_sec": round(dur, 1),
                "duration_minutes": round(dur / 60.0, 2),
                "share_percent": round(pct, 2),
            }
        )

    return {
        "channel_id": resolved_id,
        "total_duration_sec": round(total_dur, 1),
        "total_duration_hours": round(total_dur / 3600.0, 2),
        "unique_raw_topics": len(items),
        "raw_topics": items,
    }


def save_master_taxonomy(
    conn: sqlite3.Connection,
    taxonomy: MasterTaxonomy,
    channel_id: str | None = None,
    source_engine: str = "mcp_agent",
) -> dict[str, Any]:
    """Version, persist, and optionally lock a standardized Master Taxonomy."""
    resolved_id = resolve_channel_id(conn, channel_id)
    if not resolved_id:
        raise ValueError("No channel found in SQLite. Call ingest_channel first.")

    ver_row = conn.execute(
        "SELECT COALESCE(MAX(version), 0) AS max_ver FROM taxonomies WHERE channel_id = ?",
        (resolved_id,),
    ).fetchone()
    next_version = int(ver_row["max_ver"]) + 1
    new_status = "locked" if taxonomy.lock else "draft"

    # Supersede older locked/draft taxonomies if locking a new version
    if taxonomy.lock:
        conn.execute(
            """
            UPDATE taxonomies
            SET status = 'superseded'
            WHERE channel_id = ? AND status IN ('draft', 'locked')
            """,
            (resolved_id,),
        )

    cursor = conn.execute(
        """
        INSERT INTO taxonomies (channel_id, version, status, notes, source_engine, locked_at)
        VALUES (?, ?, ?, ?, ?, CASE WHEN ? = 'locked' THEN strftime('%Y-%m-%dT%H:%M:%fZ', 'now') ELSE NULL END)
        """,
        (resolved_id, next_version, new_status, taxonomy.notes, source_engine, new_status),
    )
    taxonomy_id = int(cursor.lastrowid)

    topic_rows = []
    for idx, cat in enumerate(taxonomy.categories):
        color = cat.color_hex or TOPIC_PALETTE[idx % len(TOPIC_PALETTE)]
        topic_rows.append(
            (
                taxonomy_id,
                cat.topic_key,
                cat.display_name,
                cat.description,
                cat.inclusion_criteria,
                cat.exclusion_criteria,
                json.dumps(cat.sub_topics, ensure_ascii=False),
                json.dumps(cat.raw_topic_aliases, ensure_ascii=False),
                color,
                idx,
            )
        )

    conn.executemany(
        """
        INSERT INTO taxonomy_topics (
            taxonomy_id, topic_key, display_name, description,
            inclusion_criteria, exclusion_criteria, sub_topics_json,
            raw_topic_aliases, color_hex, sort_order
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        topic_rows,
    )

    if taxonomy.lock:
        conn.execute(
            "UPDATE channels SET active_taxonomy_id = ? WHERE id = ?",
            (taxonomy_id, resolved_id),
        )

    refresh_channel_status(conn, resolved_id)
    log_pipeline_event(
        conn,
        event_type="taxonomy_saved",
        message=(
            f"Saved Master Taxonomy v{next_version} ({len(taxonomy.categories)} topics, "
            f"status={new_status})."
        ),
        channel_id=resolved_id,
    )
    conn.commit()

    return {
        "channel_id": resolved_id,
        "taxonomy_id": taxonomy_id,
        "version": next_version,
        "status": new_status,
        "topic_count": len(taxonomy.categories),
        "topic_keys": [c.topic_key for c in taxonomy.categories],
    }


def get_active_taxonomy(
    conn: sqlite3.Connection,
    channel_id: str | None = None,
    require_locked: bool = False,
) -> dict[str, Any] | None:
    """Fetch the active (or latest draft) Master Taxonomy and its categories."""
    resolved_id = resolve_channel_id(conn, channel_id)
    if not resolved_id:
        return None

    t_row = None
    if require_locked:
        t_row = conn.execute(
            """
            SELECT t.* FROM taxonomies t
            JOIN channels c ON c.active_taxonomy_id = t.id
            WHERE c.id = ? AND t.status = 'locked'
            """,
            (resolved_id,),
        ).fetchone()
    else:
        t_row = conn.execute(
            """
            SELECT * FROM taxonomies
            WHERE channel_id = ?
            ORDER BY CASE WHEN status = 'locked' THEN 0 WHEN status = 'draft' THEN 1 ELSE 2 END,
                     version DESC
            LIMIT 1
            """,
            (resolved_id,),
        ).fetchone()

    if not t_row:
        return None

    cat_rows = conn.execute(
        "SELECT * FROM taxonomy_topics WHERE taxonomy_id = ? ORDER BY sort_order ASC, id ASC",
        (t_row["id"],),
    ).fetchall()

    categories = [
        {
            "topic_key": str(r["topic_key"]),
            "display_name": str(r["display_name"]),
            "description": str(r["description"]),
            "inclusion_criteria": str(r["inclusion_criteria"]),
            "exclusion_criteria": str(r["exclusion_criteria"]),
            "sub_topics": json.loads(r["sub_topics_json"]),
            "raw_topic_aliases": json.loads(r["raw_topic_aliases"]),
            "color_hex": str(r["color_hex"]),
            "sort_order": int(r["sort_order"]),
        }
        for r in cat_rows
    ]

    return {
        "taxonomy_id": int(t_row["id"]),
        "channel_id": resolved_id,
        "version": int(t_row["version"]),
        "status": str(t_row["status"]),
        "notes": str(t_row["notes"] or ""),
        "source_engine": str(t_row["source_engine"]),
        "created_at": str(t_row["created_at"]),
        "locked_at": t_row["locked_at"],
        "categories": categories,
    }


def merge_taxonomy_topics(
    conn: sqlite3.Connection,
    channel_id: str,
    source_topic_key: str,
    target_topic_key: str,
) -> dict[str, Any]:
    """Merge source_topic_key into target_topic_key and migrate any Pass 2 rows cleanly."""
    if source_topic_key == target_topic_key:
        raise ValueError("Cannot merge a topic into itself.")

    tax = get_active_taxonomy(conn, channel_id=channel_id, require_locked=False)
    if not tax:
        raise ValueError("No taxonomy found to merge.")

    tax_id = tax["taxonomy_id"]
    src = conn.execute(
        "SELECT * FROM taxonomy_topics WHERE taxonomy_id = ? AND topic_key = ?",
        (tax_id, source_topic_key),
    ).fetchone()
    tgt = conn.execute(
        "SELECT * FROM taxonomy_topics WHERE taxonomy_id = ? AND topic_key = ?",
        (tax_id, target_topic_key),
    ).fetchone()
    if not src or not tgt:
        raise ValueError("Source or target topic_key not found in active taxonomy.")

    # Combine unique sub_topics and raw_topic_aliases
    merged_subs = list(dict.fromkeys(json.loads(tgt["sub_topics_json"]) + json.loads(src["sub_topics_json"])))
    merged_aliases = list(
        dict.fromkeys(json.loads(tgt["raw_topic_aliases"]) + json.loads(src["raw_topic_aliases"]))
    )

    conn.execute(
        """
        UPDATE taxonomy_topics
        SET sub_topics_json = ?, raw_topic_aliases = ?
        WHERE id = ?
        """,
        (json.dumps(merged_subs, ensure_ascii=False), json.dumps(merged_aliases, ensure_ascii=False), tgt["id"]),
    )
    # Re-point any existing Pass 2 classifications to the target topic
    conn.execute(
        """
        UPDATE pass2_results
        SET master_topic_key = ?
        WHERE taxonomy_id = ? AND master_topic_key = ?
        """,
        (target_topic_key, tax_id, source_topic_key),
    )
    conn.execute("DELETE FROM taxonomy_topics WHERE id = ?", (src["id"],))
    log_pipeline_event(
        conn,
        event_type="taxonomy_saved",
        message=f"Merged taxonomy topic '{source_topic_key}' into '{target_topic_key}'.",
        channel_id=channel_id,
    )
    conn.commit()
    return get_active_taxonomy(conn, channel_id=channel_id, require_locked=False) or {}
