"""Unit and edge-case tests for Module 2: Data Preprocessing."""

from app.core.enums import SpeakerRole
from app.schemas.conversation import TranscriptTurnInput
from app.utils.text_preprocessing import (
    compute_content_hash,
    detect_language_basic,
    normalize_text,
    preprocess_transcript,
)


def test_normalize_text_unicode_and_control_chars():
    raw = "Agent:\x00  Hello\u2002\u2002world!\r\nCustomer:\tThank   you."
    cleaned = normalize_text(raw)
    assert "\x00" not in cleaned
    assert "Hello world!" in cleaned
    assert "Customer: Thank you." in cleaned


def test_segment_raw_transcript_speakers():
    raw = (
        "Agent: Hello, this is a recorded line.\n"
        "Caller: Hi there.\n"
        "[Assistant]: How can I help?"
    )
    res = preprocess_transcript(raw, agent_id="bot-1")
    assert res.is_valid is True
    assert len(res.turns) == 3
    assert res.turns[0].speaker == SpeakerRole.AGENT
    assert res.turns[1].speaker == SpeakerRole.CUSTOMER
    assert res.turns[2].speaker == SpeakerRole.AGENT
    assert res.detected_language == "en"


def test_empty_and_punctuation_only_transcripts_rejected():
    for bad in ["", "   \n\t  ", "!!! ??? ...", "\x00\x07"]:
        res = preprocess_transcript(bad, agent_id="bot-1")
        assert res.is_valid is False
        assert res.rejection_reason


def test_oversized_transcript_rejected():
    huge = "Agent: Hello world. " * 200
    res = preprocess_transcript(huge, agent_id="bot-1", max_chars=200)
    assert res.is_valid is False
    assert "maximum allowed length" in (res.rejection_reason or "")


def test_structured_turn_input_preprocessing():
    turns = [
        TranscriptTurnInput(speaker="Rep", text="Welcome to Yubi support.", timestamp_offset_sec=0.0),
        TranscriptTurnInput(speaker="Customer", text="Check my balance please.", timestamp_offset_sec=4.5),
    ]
    res = preprocess_transcript(turns, agent_id="bot-2")
    assert res.is_valid is True
    assert len(res.turns) == 2
    assert res.turns[0].speaker == SpeakerRole.AGENT
    assert res.turns[1].speaker == SpeakerRole.CUSTOMER


def test_content_hash_determinism():
    h1 = compute_content_hash("bot-1", "Agent: Hello")
    h2 = compute_content_hash("BOT-1", "Agent: Hello")
    h3 = compute_content_hash("bot-2", "Agent: Hello")
    assert h1 == h2
    assert h1 != h3


def test_non_latin_language_detection():
    assert detect_language_basic("नमस्ते यह एक परीक्षण संवाद है") == "non_latin"
