"""Verify all 8 MCP tools: idempotency, strict Pass 2 validation, and resumption."""

from __future__ import annotations

from pathlib import Path

from app.mcp.server import (
    get_all_raw_topics,
    get_next_pass1_batch,
    get_next_pass2_batch,
    get_pipeline_status,
    save_master_taxonomy,
    save_pass1_batch,
    save_pass2_batch,
)
from app.schemas.mcp_tools import MasterTaxonomy, Pass1Result, Pass2Result, TaxonomyCategory


def test_full_mcp_lifecycle_and_strict_validation(seeded_db: Path) -> None:
    # 1. Cold-start status
    st = get_pipeline_status()
    assert st["channel_id"] == "ch_test"
    assert st["chunks"]["pending"] == 10

    # 2. Pass 1 batch fetch & save
    batch1 = get_next_pass1_batch(limit=15)
    assert batch1["remaining_chunks"] == 10
    assert len(batch1["chunks"]) == 10

    p1_results = [
        Pass1Result(
            chunk_id=c["chunk_id"],
            raw_topic="Startups" if "Topic A" in c["transcript_text"] else "Artificial Intelligence",
            sub_topics=["Funding"] if "Topic A" in c["transcript_text"] else ["LLMs"],
            summary="Detailed segment discussion for testing Pass 1 extraction.",
        )
        for c in batch1["chunks"]
    ]
    receipt1 = save_pass1_batch(p1_results)
    assert receipt1["saved_count"] == 10
    assert receipt1["remaining_in_stage"] == 0

    # Idempotency check: re-saving same batch succeeds cleanly
    receipt1_dup = save_pass1_batch(p1_results[:2])
    assert receipt1_dup["saved_count"] == 2

    # 3. Raw topics rollup (time-weighted: 50% / 50%!)
    rollup = get_all_raw_topics()
    assert rollup["unique_raw_topics"] == 2
    assert rollup["raw_topics"][0]["share_percent"] == 50.0
    assert rollup["raw_topics"][1]["share_percent"] == 50.0

    # 4. Pass 2 before locking taxonomy must return actionable error
    blocked = get_next_pass2_batch(limit=10)
    assert "error" in blocked

    # 5. Save & lock Master Taxonomy
    tax = MasterTaxonomy(
        categories=[
            TaxonomyCategory(
                topic_key="startups_business",
                display_name="Startups & Business",
                description="Venture building, fundraising, and business strategy.",
                inclusion_criteria="Chunks focused on startups, funding, or growth.",
                sub_topics=["Funding", "Strategy"],
                raw_topic_aliases=["Startups"],
            ),
            TaxonomyCategory(
                topic_key="ai_engineering",
                display_name="AI & Engineering",
                description="Machine learning, LLMs, and technical architecture.",
                inclusion_criteria="Chunks focused on AI, models, or software engineering.",
                sub_topics=["LLMs", "Architecture"],
                raw_topic_aliases=["Artificial Intelligence"],
            ),
        ],
        lock=True,
    )
    saved_tax = save_master_taxonomy(tax)
    assert saved_tax["status"] == "locked"
    assert saved_tax["topic_count"] == 2

    # 6. Fetch Pass 2 batch
    batch2 = get_next_pass2_batch(limit=20)
    assert batch2["remaining_chunks"] == 10
    assert len(batch2["allowed_topics"]) == 2

    # 7. Reject out-of-taxonomy key while accepting valid keys
    bad_chunk_id = batch2["chunks"][0]["chunk_id"]
    mixed_results = [
        Pass2Result(
            chunk_id=bad_chunk_id,
            master_topic="hallucinated_topic",
            sub_topic="Other",
            confidence=0.9,
        )
    ]
    for c in batch2["chunks"][1:]:
        is_startup = "Topic A" in c["transcript_text"]
        mixed_results.append(
            Pass2Result(
                chunk_id=c["chunk_id"],
                master_topic="startups_business" if is_startup else "ai_engineering",
                sub_topic="Funding" if is_startup else "LLMs",
                confidence=0.95,
            )
        )
    receipt2 = save_pass2_batch(mixed_results)
    assert receipt2["saved_count"] == 9
    assert receipt2["rejected_count"] == 1
    assert receipt2["remaining_in_stage"] == 1

    # 8. Fix the single remaining chunk (simulates session resumption!)
    rem_batch = get_next_pass2_batch(limit=20)
    assert len(rem_batch["chunks"]) == 1
    fixed = save_pass2_batch(
        [
            Pass2Result(
                chunk_id=bad_chunk_id,
                master_topic="startups_business",
                sub_topic="Funding",
                confidence=0.91,
            )
        ]
    )
    assert fixed["saved_count"] == 1
    assert fixed["remaining_in_stage"] == 0

    final_status = get_pipeline_status()
    assert final_status["pipeline_status"] == "completed"
    assert final_status["chunks"]["pass2_done"] == 10
