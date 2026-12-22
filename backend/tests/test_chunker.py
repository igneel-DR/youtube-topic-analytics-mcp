"""Verify zero-gap, zero-overlap chunking invariants and chapter splitting/merging."""

from __future__ import annotations

import pytest

from app.services.chunker import TranscriptSegment, chunk_transcript


def test_time_window_chunking_zero_gap_zero_overlap() -> None:
    duration = 5400.0  # 90 min
    segments = [
        TranscriptSegment(start_sec=float(i * 30), end_sec=float((i + 1) * 30), text=f"Segment {i}.")
        for i in range(180)
    ]
    chunks = chunk_transcript(segments, video_duration_sec=duration)

    assert len(chunks) >= 10
    assert chunks[0].start_sec == 0.0
    assert chunks[-1].end_sec == pytest.approx(duration, abs=1e-6)
    for i in range(1, len(chunks)):
        assert chunks[i].start_sec == pytest.approx(chunks[i - 1].end_sec, abs=1e-6)
    assert sum(c.duration_sec for c in chunks) == pytest.approx(duration, abs=1e-6)


def test_chapter_splitting_and_tiny_merge() -> None:
    duration = 1800.0  # 30 min
    chapters = [
        {"start_time": 0, "end_time": 25, "title": "Intro"},      # tiny (< 60s), should merge
        {"start_time": 25, "end_time": 1200, "title": "Main"},    # oversized (> 480s), should split
        {"start_time": 1200, "end_time": 1800, "title": "Q&A"},   # oversized (> 480s), should split
    ]
    segments = [
        TranscriptSegment(start_sec=0.0, end_sec=10.0, text="Salam labas."),
        TranscriptSegment(start_sec=600.0, end_sec=610.0, text="Discussing architecture."),
        TranscriptSegment(start_sec=1500.0, end_sec=1510.0, text="Answering questions."),
    ]
    chunks = chunk_transcript(segments, video_duration_sec=duration, chapters=chapters)

    assert chunks[0].start_sec == 0.0
    assert chunks[-1].end_sec == pytest.approx(duration, abs=1e-6)
    assert sum(c.duration_sec for c in chunks) == pytest.approx(duration, abs=1e-6)
    assert all(c.duration_sec <= 480.0 + 1e-3 for c in chunks)
