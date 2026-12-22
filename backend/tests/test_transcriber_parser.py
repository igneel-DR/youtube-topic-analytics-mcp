"""Verify multilingual (EN/AR/Darija/FR) subtitle parsing & rolling VTT dedup."""

from __future__ import annotations

from app.services.transcriber import parse_vtt_or_srt


def test_rolling_vtt_dedup_multilingual() -> None:
    vtt = """WEBVTT
Kind: captions
Language: ar

00:00:00.000 --> 00:00:02.000
<c>السلام عليكم</c>

00:00:02.000 --> 00:00:04.000
السلام عليكم ورحمة الله اليوم غادي نهضرو

00:00:04.000 --> 00:00:06.000
ورحمة الله اليوم غادي نهضرو على الذكاء الاصطناعي
"""
    segs = parse_vtt_or_srt(vtt)
    joined = " ".join(s.text for s in segs)
    assert "السلام عليكم" in joined
    assert "غادي نهضرو" in joined
    assert "الذكاء الاصطناعي" in joined
    # Should not duplicate the opening phrase verbatim across rolling cues
    assert joined.count("السلام عليكم") == 1


def test_srt_french_english() -> None:
    srt = """1
00:00:01,000 --> 00:00:04,500
Bienvenue dans ce podcast sur l'intelligence artificielle.

2
00:00:05,000 --> 00:00:09,000
Today we discuss LLMs and software architecture.
"""
    segs = parse_vtt_or_srt(srt)
    assert len(segs) == 2
    assert segs[0].start_sec == 1.0
    assert "intelligence artificielle" in segs[0].text
    assert "software architecture" in segs[1].text
