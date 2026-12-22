"""Payload cleaning utilities keeping MCP batch contexts compact and clean."""

from __future__ import annotations

import re

_TIMESTAMP_PATTERN = re.compile(
    r"\[?\b\d{1,2}:\d{2}(?::\d{2})?(?:[.,]\d{1,3})?\s*(?:-->\s*\d{1,2}:\d{2}(?::\d{2})?(?:[.,]\d{1,3})?)?\]?"
)
_TAG_PATTERN = re.compile(r"<[^>]+>")
_MULTI_SPACE = re.compile(r"[ \t\r\n]+")
_BRACKET_NOISE = re.compile(r"\[(?:music|applause|laughter|silence|cheering)\]", re.IGNORECASE)


def clean_compact_text(text: str) -> str:
    """
    Strip HTML/VTT tags, inline timestamps, repetitive audio cues, and excessive
    whitespace so AI Agents receive maximum semantic density per token.
    Preserves Arabic, Moroccan Darija, French, and English Unicode text verbatim.
    """
    if not text:
        return ""
    cleaned = _TAG_PATTERN.sub(" ", text)
    cleaned = _TIMESTAMP_PATTERN.sub(" ", cleaned)
    cleaned = _BRACKET_NOISE.sub(" ", cleaned)
    cleaned = cleaned.replace("\u200f", "").replace("\u200e", "").replace("\ufeff", "")
    cleaned = _MULTI_SPACE.sub(" ", cleaned).strip()
    return cleaned
