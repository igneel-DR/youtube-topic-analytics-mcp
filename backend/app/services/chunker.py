"""Zero-gap, zero-overlap chapter-aware and time-window chunking service."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.mcp.payload_cleaner import clean_compact_text


@dataclass(slots=True)
class TranscriptSegment:
    start_sec: float
    end_sec: float
    text: str


@dataclass(slots=True)
class VideoChunk:
    chunk_index: int
    start_sec: float
    end_sec: float
    chapter_title: str | None
    transcript_text: str
    compact_text: str

    @property
    def duration_sec(self) -> float:
        return self.end_sec - self.start_sec


def _normalize_chapters(
    chapters: list[dict[str, Any]] | None,
    duration_sec: float,
    min_chapter_sec: float,
    max_chunk_sec: float,
) -> list[tuple[float, float, str | None]] | None:
    """Validate, clamp, merge tiny chapters, and split oversized chapters."""
    if not chapters or duration_sec <= 0:
        return None

    raw_ranges: list[tuple[float, float, str | None]] = []
    for ch in chapters:
        start = max(0.0, float(ch.get("start_time", 0.0)))
        end_raw = ch.get("end_time")
        end = min(duration_sec, float(end_raw)) if end_raw is not None else duration_sec
        if start >= duration_sec or end <= start:
            continue
        title = str(ch.get("title", "")).strip() or None
        raw_ranges.append((start, end, title))

    if not raw_ranges:
        return None

    raw_ranges.sort(key=lambda r: r[0])

    # Enforce strict zero-gap, zero-overlap coverage from 0 to duration_sec
    contiguous: list[tuple[float, float, str | None]] = []
    cursor = 0.0
    for idx, (start, end, title) in enumerate(raw_ranges):
        seg_start = cursor
        seg_end = duration_sec if idx == len(raw_ranges) - 1 else max(cursor, min(end, duration_sec))
        if seg_end <= seg_start:
            continue
        contiguous.append((seg_start, seg_end, title))
        cursor = seg_end

    if not contiguous:
        return None

    if contiguous[-1][1] < duration_sec:
        s, _, t = contiguous[-1]
        contiguous[-1] = (s, duration_sec, t)

    # Merge tiny chapters (< min_chapter_sec) into neighbors
    merged: list[tuple[float, float, str | None]] = []
    for start, end, title in contiguous:
        if merged and (end - start) < min_chapter_sec:
            ps, _, pt = merged[-1]
            merged[-1] = (ps, end, pt or title)
        elif merged and (merged[-1][1] - merged[-1][0]) < min_chapter_sec:
            ps, _, pt = merged[-1]
            merged[-1] = (ps, end, title or pt)
        else:
            merged.append((start, end, title))

    # Split oversized chapters (> max_chunk_sec) evenly into 5–8 min windows
    final_ranges: list[tuple[float, float, str | None]] = []
    for start, end, title in merged:
        span = end - start
        if span <= max_chunk_sec:
            final_ranges.append((start, end, title))
            continue
        parts = int((span + max_chunk_sec - 1e-6) // max_chunk_sec)
        parts = max(2, parts)
        step = span / parts
        for i in range(parts):
            ps = start + i * step
            pe = end if i == parts - 1 else start + (i + 1) * step
            part_title = f"{title} (Part {i + 1}/{parts})" if title else None
            final_ranges.append((ps, pe, part_title))

    return final_ranges


def _build_time_windows(
    segments: list[TranscriptSegment],
    duration_sec: float,
    min_chunk_sec: float,
    target_chunk_sec: float,
    max_chunk_sec: float,
) -> list[tuple[float, float, str | None]]:
    """Build contiguous 5–8 min windows snapped to transcript segment boundaries."""
    if duration_sec <= max_chunk_sec:
        return [(0.0, duration_sec, None)]

    boundaries: list[float] = [0.0]
    for seg in segments:
        last_boundary = boundaries[-1]
        remaining = duration_sec - seg.end_sec
        elapsed = seg.end_sec - last_boundary

        if remaining <= min_chunk_sec * 0.6:
            # Avoid creating a tiny trailing chunk
            continue

        if elapsed >= target_chunk_sec or (
            elapsed >= min_chunk_sec and seg.text.rstrip().endswith((".", "?", "!", "؟"))
        ):
            boundaries.append(min(seg.end_sec, duration_sec))
        elif elapsed >= max_chunk_sec:
            boundaries.append(min(seg.end_sec, duration_sec))

    # Fallback if transcript segments were too sparse to create boundaries
    if len(boundaries) == 1:
        parts = max(2, int((duration_sec + target_chunk_sec - 1) // target_chunk_sec))
        step = duration_sec / parts
        return [(i * step, duration_sec if i == parts - 1 else (i + 1) * step, None) for i in range(parts)]

    boundaries.append(duration_sec)

    # Deduplicate and merge any undersized final tail
    clean_bounds: list[float] = [boundaries[0]]
    for b in boundaries[1:]:
        if b > clean_bounds[-1] + 1e-3:
            clean_bounds.append(b)
    if len(clean_bounds) > 2 and (clean_bounds[-1] - clean_bounds[-2]) < min_chunk_sec * 0.4:
        clean_bounds.pop(-2)

    return [(clean_bounds[i], clean_bounds[i + 1], None) for i in range(len(clean_bounds) - 1)]


def chunk_transcript(
    segments: list[TranscriptSegment],
    video_duration_sec: float,
    chapters: list[dict[str, Any]] | None = None,
    min_chunk_sec: float = 300.0,
    target_chunk_sec: float = 390.0,
    max_chunk_sec: float = 480.0,
    min_chapter_sec: float = 60.0,
) -> list[VideoChunk]:
    """
    Partition a video transcript into contiguous, zero-gap, zero-overlap chunks.

    Guarantees:
      - chunks[0].start_sec == 0.0
      - chunks[i+1].start_sec == chunks[i].end_sec
      - chunks[-1].end_sec == video_duration_sec
      - sum(c.duration_sec for c in chunks) == video_duration_sec
    """
    if video_duration_sec <= 0:
        if not segments:
            return []
        video_duration_sec = max(s.end_sec for s in segments)
    if video_duration_sec <= 0:
        return []

    sorted_segments = sorted(segments, key=lambda s: (s.start_sec, s.end_sec))

    windows = _normalize_chapters(
        chapters=chapters,
        duration_sec=video_duration_sec,
        min_chapter_sec=min_chapter_sec,
        max_chunk_sec=max_chunk_sec,
    )
    if windows is None:
        windows = _build_time_windows(
            segments=sorted_segments,
            duration_sec=video_duration_sec,
            min_chunk_sec=min_chunk_sec,
            target_chunk_sec=target_chunk_sec,
            max_chunk_sec=max_chunk_sec,
        )

    chunks: list[VideoChunk] = []
    for idx, (win_start, win_end, ch_title) in enumerate(windows):
        # Assign each segment by midpoint so every cue belongs to exactly one chunk
        win_texts: list[str] = []
        for seg in sorted_segments:
            mid = (seg.start_sec + seg.end_sec) * 0.5
            is_last = idx == len(windows) - 1
            if (win_start <= mid < win_end) or (is_last and win_start <= mid <= win_end):
                text = seg.text.strip()
                if text:
                    win_texts.append(text)

        full_text = " ".join(win_texts).strip()
        if ch_title and full_text:
            full_text_display = f"[{ch_title}] {full_text}"
        elif ch_title:
            full_text_display = f"[{ch_title}]"
        else:
            full_text_display = full_text or "(No speech detected in this segment)"

        compact = clean_compact_text(full_text_display) or "(No speech detected)"
        chunks.append(
            VideoChunk(
                chunk_index=idx,
                start_sec=round(win_start, 3),
                end_sec=round(win_end, 3),
                chapter_title=ch_title,
                transcript_text=full_text_display,
                compact_text=compact,
            )
        )

    # Snap exact float endpoints to guarantee invariant to machine precision
    if chunks:
        chunks[0].start_sec = 0.0
        for i in range(1, len(chunks)):
            chunks[i].start_sec = chunks[i - 1].end_sec
        chunks[-1].end_sec = float(video_duration_sec)

    return chunks
