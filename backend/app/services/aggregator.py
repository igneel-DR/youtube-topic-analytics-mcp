"""Exact time-weighted analytics aggregation engine."""

from __future__ import annotations

import math
import sqlite3
from collections import defaultdict
from typing import Any

from app.db.repositories import resolve_channel_id
from app.schemas.api import (
    EvidenceItemDTO,
    EvidencePageDTO,
    OverviewAnalyticsDTO,
    SubTopicItem,
    TimelinePointDTO,
    TopicDistributionItem,
)


def _compute_shannon_diversity(proportions: list[float]) -> float:
    """Normalized Shannon entropy H / ln(K) scaled to [0, 100]."""
    positive = [p for p in proportions if p > 0.0]
    k = len(positive)
    if k <= 1:
        return 0.0
    entropy = -sum(p * math.log(p) for p in positive)
    return round((entropy / math.log(k)) * 100.0, 1)


def get_overview_analytics(
    conn: sqlite3.Connection,
    channel_id: str | None = None,
) -> OverviewAnalyticsDTO:
    """
    Compute exact time-weighted topic distribution strictly by seconds:
      Topic_Percentage = (SUM(chunk_duration_sec for Topic X) / SUM(all analyzed chunk duration_sec)) * 100
    """
    resolved_id = resolve_channel_id(conn, channel_id)
    if not resolved_id:
        return OverviewAnalyticsDTO(
            channel_id="",
            total_videos_found=0,
            total_videos_analyzed=0,
            total_chunks_analyzed=0,
            total_duration_sec=0.0,
            total_hours_processed=0.0,
            dominant_topic=None,
            topic_diversity_score=0.0,
            distribution=[],
        )

    ch = conn.execute(
        "SELECT total_videos_found, active_taxonomy_id FROM channels WHERE id = ?",
        (resolved_id,),
    ).fetchone()
    total_videos_found = int(ch["total_videos_found"]) if ch else 0
    taxonomy_id = ch["active_taxonomy_id"] if ch else None

    if not taxonomy_id:
        return OverviewAnalyticsDTO(
            channel_id=resolved_id,
            total_videos_found=total_videos_found,
            total_videos_analyzed=0,
            total_chunks_analyzed=0,
            total_duration_sec=0.0,
            total_hours_processed=0.0,
            dominant_topic=None,
            topic_diversity_score=0.0,
            distribution=[],
        )

    totals_row = conn.execute(
        """
        SELECT
            COUNT(*) AS chunk_count,
            COUNT(DISTINCT c.video_id) AS video_count,
            COALESCE(SUM(c.duration_sec), 0.0) AS total_sec
        FROM pass2_results p2
        JOIN chunks c ON c.id = p2.chunk_id
        WHERE c.channel_id = ? AND p2.taxonomy_id = ?
        """,
        (resolved_id, taxonomy_id),
    ).fetchone()

    total_chunks = int(totals_row["chunk_count"] or 0)
    total_videos_analyzed = int(totals_row["video_count"] or 0)
    total_sec = float(totals_row["total_sec"] or 0.0)

    if total_sec <= 0.0:
        return OverviewAnalyticsDTO(
            channel_id=resolved_id,
            total_videos_found=total_videos_found,
            total_videos_analyzed=0,
            total_chunks_analyzed=0,
            total_duration_sec=0.0,
            total_hours_processed=0.0,
            dominant_topic=None,
            topic_diversity_score=0.0,
            distribution=[],
        )

    rows = conn.execute(
        """
        SELECT
            p2.master_topic_key AS topic_key,
            COALESCE(tt.display_name, p2.master_topic_key) AS display_name,
            COALESCE(tt.color_hex, '#6366f1') AS color_hex,
            SUM(c.duration_sec) AS duration_sec,
            COUNT(*) AS chunk_count,
            COUNT(DISTINCT c.video_id) AS video_count,
            AVG(p2.confidence) AS avg_confidence
        FROM pass2_results p2
        JOIN chunks c ON c.id = p2.chunk_id
        LEFT JOIN taxonomy_topics tt
            ON tt.taxonomy_id = p2.taxonomy_id AND tt.topic_key = p2.master_topic_key
        WHERE c.channel_id = ? AND p2.taxonomy_id = ?
        GROUP BY p2.master_topic_key
        ORDER BY duration_sec DESC
        """,
        (resolved_id, taxonomy_id),
    ).fetchall()

    distribution: list[TopicDistributionItem] = []
    proportions: list[float] = []
    for r in rows:
        dur = float(r["duration_sec"] or 0.0)
        prop = dur / total_sec
        proportions.append(prop)
        distribution.append(
            TopicDistributionItem(
                topic_key=str(r["topic_key"]),
                display_name=str(r["display_name"]),
                color_hex=str(r["color_hex"]),
                duration_sec=round(dur, 2),
                duration_hours=round(dur / 3600.0, 2),
                percentage=round(prop * 100.0, 2),
                chunk_count=int(r["chunk_count"]),
                video_count=int(r["video_count"]),
                avg_confidence=round(float(r["avg_confidence"] or 0.0), 3),
            )
        )

    return OverviewAnalyticsDTO(
        channel_id=resolved_id,
        total_videos_found=total_videos_found,
        total_videos_analyzed=total_videos_analyzed,
        total_chunks_analyzed=total_chunks,
        total_duration_sec=round(total_sec, 2),
        total_hours_processed=round(total_sec / 3600.0, 2),
        dominant_topic=distribution[0] if distribution else None,
        topic_diversity_score=_compute_shannon_diversity(proportions),
        distribution=distribution,
    )


def get_subtopic_breakdown(
    conn: sqlite3.Connection,
    topic_key: str,
    channel_id: str | None = None,
) -> list[SubTopicItem]:
    """Return exact time-weighted sub-topic breakdown for a selected Master Topic."""
    resolved_id = resolve_channel_id(conn, channel_id)
    if not resolved_id:
        return []

    ch = conn.execute("SELECT active_taxonomy_id FROM channels WHERE id = ?", (resolved_id,)).fetchone()
    if not ch or not ch["active_taxonomy_id"]:
        return []
    tax_id = ch["active_taxonomy_id"]

    channel_total_row = conn.execute(
        """
        SELECT COALESCE(SUM(c.duration_sec), 0.0) AS total_sec
        FROM pass2_results p2 JOIN chunks c ON c.id = p2.chunk_id
        WHERE c.channel_id = ? AND p2.taxonomy_id = ?
        """,
        (resolved_id, tax_id),
    ).fetchone()
    channel_total = float(channel_total_row["total_sec"] or 0.0)

    rows = conn.execute(
        """
        SELECT
            p2.sub_topic,
            SUM(c.duration_sec) AS duration_sec,
            COUNT(*) AS chunk_count
        FROM pass2_results p2
        JOIN chunks c ON c.id = p2.chunk_id
        WHERE c.channel_id = ? AND p2.taxonomy_id = ? AND p2.master_topic_key = ?
        GROUP BY p2.sub_topic
        ORDER BY duration_sec DESC
        """,
        (resolved_id, tax_id, topic_key),
    ).fetchall()

    topic_total = sum(float(r["duration_sec"] or 0.0) for r in rows)
    result: list[SubTopicItem] = []
    for r in rows:
        dur = float(r["duration_sec"] or 0.0)
        result.append(
            SubTopicItem(
                sub_topic=str(r["sub_topic"]),
                duration_sec=round(dur, 2),
                duration_hours=round(dur / 3600.0, 2),
                percentage_of_topic=round((dur / topic_total * 100.0) if topic_total > 0 else 0.0, 2),
                percentage_of_channel=round((dur / channel_total * 100.0) if channel_total > 0 else 0.0, 2),
                chunk_count=int(r["chunk_count"]),
            )
        )
    return result


def get_topic_timeline(
    conn: sqlite3.Connection,
    granularity: str = "month",
    channel_id: str | None = None,
) -> list[TimelinePointDTO]:
    """Compute time-weighted topic percentage evolution across publish months or years."""
    resolved_id = resolve_channel_id(conn, channel_id)
    if not resolved_id:
        return []

    ch = conn.execute("SELECT active_taxonomy_id FROM channels WHERE id = ?", (resolved_id,)).fetchone()
    if not ch or not ch["active_taxonomy_id"]:
        return []
    tax_id = ch["active_taxonomy_id"]

    period_expr = "substr(v.published_at, 1, 4)" if granularity == "year" else "substr(v.published_at, 1, 7)"

    rows = conn.execute(
        f"""
        SELECT
            {period_expr} AS period,
            p2.master_topic_key AS topic_key,
            SUM(c.duration_sec) AS duration_sec
        FROM pass2_results p2
        JOIN chunks c ON c.id = p2.chunk_id
        JOIN videos v ON v.id = c.video_id
        WHERE c.channel_id = ? AND p2.taxonomy_id = ? AND v.published_at IS NOT NULL
        GROUP BY period, p2.master_topic_key
        ORDER BY period ASC
        """,
        (resolved_id, tax_id),
    ).fetchall()

    by_period: dict[str, dict[str, float]] = defaultdict(dict)
    for r in rows:
        period = str(r["period"])
        if not period or period == "None":
            continue
        by_period[period][str(r["topic_key"])] = float(r["duration_sec"] or 0.0)

    timeline: list[TimelinePointDTO] = []
    for period in sorted(by_period.keys()):
        topic_durs = by_period[period]
        total_sec = sum(topic_durs.values())
        if total_sec <= 0:
            continue
        timeline.append(
            TimelinePointDTO(
                period=period,
                total_duration_sec=round(total_sec, 1),
                topics={k: round(v / total_sec * 100.0, 2) for k, v in topic_durs.items()},
                topic_hours={k: round(v / 3600.0, 2) for k, v in topic_durs.items()},
            )
        )
    return timeline


def search_evidence_segments(
    conn: sqlite3.Connection,
    *,
    channel_id: str | None = None,
    topic_key: str | None = None,
    sub_topic: str | None = None,
    query: str | None = None,
    page: int = 1,
    page_size: int = 25,
) -> EvidencePageDTO:
    """Return searchable, paginated classified segments with direct YouTube timestamp links."""
    resolved_id = resolve_channel_id(conn, channel_id)
    if not resolved_id:
        return EvidencePageDTO(total=0, page=page, page_size=page_size, items=[])

    ch = conn.execute("SELECT active_taxonomy_id FROM channels WHERE id = ?", (resolved_id,)).fetchone()
    if not ch or not ch["active_taxonomy_id"]:
        return EvidencePageDTO(total=0, page=page, page_size=page_size, items=[])
    tax_id = ch["active_taxonomy_id"]

    where = ["c.channel_id = ?", "p2.taxonomy_id = ?"]
    params: list[Any] = [resolved_id, tax_id]

    if topic_key:
        where.append("p2.master_topic_key = ?")
        params.append(topic_key)
    if sub_topic:
        where.append("p2.sub_topic = ?")
        params.append(sub_topic)
    if query and query.strip():
        like = f"%{query.strip()}%"
        where.append(
            "(v.title LIKE ? OR c.compact_text LIKE ? OR p2.sub_topic LIKE ? "
            "OR COALESCE(p1.summary, '') LIKE ? OR COALESCE(p2.rationale, '') LIKE ?)"
        )
        params.extend([like, like, like, like, like])

    where_sql = " AND ".join(where)
    count_row = conn.execute(
        f"""
        SELECT COUNT(*) AS cnt
        FROM pass2_results p2
        JOIN chunks c ON c.id = p2.chunk_id
        JOIN videos v ON v.id = c.video_id
        LEFT JOIN pass1_results p1 ON p1.chunk_id = c.id
        WHERE {where_sql}
        """,
        params,
    ).fetchone()
    total = int(count_row["cnt"] or 0)

    safe_page = max(1, page)
    safe_size = max(1, min(page_size, 100))
    offset = (safe_page - 1) * safe_size

    rows = conn.execute(
        f"""
        SELECT
            c.id AS chunk_id,
            c.video_id,
            v.title AS video_title,
            v.published_at,
            c.start_sec,
            c.end_sec,
            c.duration_sec,
            c.compact_text,
            p2.master_topic_key,
            COALESCE(tt.display_name, p2.master_topic_key) AS master_topic_name,
            COALESCE(tt.color_hex, '#6366f1') AS topic_color,
            p2.sub_topic,
            p2.confidence,
            p2.rationale,
            p1.summary
        FROM pass2_results p2
        JOIN chunks c ON c.id = p2.chunk_id
        JOIN videos v ON v.id = c.video_id
        LEFT JOIN pass1_results p1 ON p1.chunk_id = c.id
        LEFT JOIN taxonomy_topics tt
            ON tt.taxonomy_id = p2.taxonomy_id AND tt.topic_key = p2.master_topic_key
        WHERE {where_sql}
        ORDER BY v.published_at DESC, c.start_sec ASC
        LIMIT ? OFFSET ?
        """,
        [*params, safe_size, offset],
    ).fetchall()

    items: list[EvidenceItemDTO] = []
    for r in rows:
        vid = str(r["video_id"])
        start_int = int(float(r["start_sec"]))
        text = str(r["compact_text"])
        excerpt = text if len(text) <= 220 else text[:217] + "..."
        items.append(
            EvidenceItemDTO(
                chunk_id=int(r["chunk_id"]),
                video_id=vid,
                video_title=str(r["video_title"]),
                published_at=r["published_at"],
                start_sec=round(float(r["start_sec"]), 1),
                end_sec=round(float(r["end_sec"]), 1),
                duration_sec=round(float(r["duration_sec"]), 1),
                master_topic_key=str(r["master_topic_key"]),
                master_topic_name=str(r["master_topic_name"]),
                topic_color=str(r["topic_color"]),
                sub_topic=str(r["sub_topic"]),
                confidence=round(float(r["confidence"]), 3),
                rationale=r["rationale"],
                summary=r["summary"],
                youtube_url=f"https://youtu.be/{vid}?t={start_int}",
                excerpt=excerpt,
            )
        )

    return EvidencePageDTO(total=total, page=safe_page, page_size=safe_size, items=items)
