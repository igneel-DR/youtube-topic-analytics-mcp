"""Verify exact time-weighted percentage math defeats video-count bias."""

from __future__ import annotations

from pathlib import Path

from app.db.database import get_sync_connection
from app.mcp.server import (
    get_next_pass1_batch,
    get_next_pass2_batch,
    save_master_taxonomy,
    save_pass1_batch,
    save_pass2_batch,
)
from app.schemas.mcp_tools import MasterTaxonomy, Pass1Result, Pass2Result, TaxonomyCategory
from app.services.aggregator import get_overview_analytics, search_evidence_segments


def test_time_weighted_50_50_not_90_10(seeded_db: Path) -> None:
    """9 short videos (10m each) vs 1 long video (90m) MUST yield 50.0% / 50.0%."""
    b1 = get_next_pass1_batch(limit=20)
    save_pass1_batch(
        [
            Pass1Result(
                chunk_id=c["chunk_id"],
                raw_topic="Startups" if "Topic A" in c["transcript_text"] else "AI",
                sub_topics=["General"],
                summary="Test summary for time-weighting verification.",
            )
            for c in b1["chunks"]
        ]
    )
    save_master_taxonomy(
        MasterTaxonomy(
            categories=[
                TaxonomyCategory(
                    topic_key="startups",
                    display_name="Startups",
                    description="Business and startups discussion.",
                    inclusion_criteria="Startups and funding segments.",
                    sub_topics=["General"],
                ),
                TaxonomyCategory(
                    topic_key="ai",
                    display_name="AI",
                    description="Artificial intelligence discussion.",
                    inclusion_criteria="AI and machine learning segments.",
                    sub_topics=["General"],
                ),
            ],
            lock=True,
        )
    )
    b2 = get_next_pass2_batch(limit=20)
    save_pass2_batch(
        [
            Pass2Result(
                chunk_id=c["chunk_id"],
                master_topic="startups" if "Topic A" in c["transcript_text"] else "ai",
                sub_topic="General",
                confidence=0.9,
            )
            for c in b2["chunks"]
        ]
    )

    with get_sync_connection(seeded_db) as conn:
        overview = get_overview_analytics(conn)
        assert overview.total_videos_analyzed == 10
        assert overview.total_duration_sec == 10800.0
        assert overview.total_hours_processed == 3.0
        assert len(overview.distribution) == 2
        assert overview.distribution[0].percentage == 50.0
        assert overview.distribution[1].percentage == 50.0
        # Perfect 50/50 split -> normalized Shannon entropy = 100.0
        assert overview.topic_diversity_score == 100.0

        evidence = search_evidence_segments(conn, topic_key="ai")
        assert evidence.total == 1
        assert evidence.items[0].youtube_url == "https://youtu.be/long_00?t=0"
