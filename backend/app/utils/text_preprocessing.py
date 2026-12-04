"""Module 2: Transcript preprocessing, normalization, segmentation, and language checks."""

import hashlib
import re
import unicodedata
from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Union

from app.core.enums import SpeakerRole
from app.schemas.conversation import NormalizedTurnSchema, TranscriptTurnInput


# Common English function words for lightweight deterministic language detection.
_ENGLISH_STOPWORDS = frozenset(
    {
        "the", "is", "are", "was", "were", "you", "your", "i", "we", "our",
        "can", "will", "not", "for", "with", "this", "that", "have", "has",
        "from", "please", "thank", "account", "loan", "call", "help", "to", "and",
    }
)

_SPEAKER_LINE_RE = re.compile(
    r"^\s*(?:\[(?P<bracket_speaker>[^\]]{1,40})\]|(?P<colon_speaker>[A-Za-z][A-Za-z0-9 _-]{0,30}))\s*[:\-]\s*(?P<utterance>.+?)\s*$"
)

_AGENT_LABELS = frozenset(
    {"agent", "ai", "bot", "assistant", "voicebot", "rep", "representative", "advisor", "support", "ivr"}
)
_CUSTOMER_LABELS = frozenset(
    {"customer", "user", "caller", "client", "borrower", "speaker", "human", "member", "applicant"}
)
_SYSTEM_LABELS = frozenset({"system", "sys", "notice", "disclaimer"})

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_MULTI_SPACE_RE = re.compile(r"[ \t]+")


@dataclass
class PreprocessingResult:
    """Output produced by transcript preprocessing."""

    is_valid: bool
    raw_transcript: str
    normalized_text: str
    turns: List[NormalizedTurnSchema] = field(default_factory=list)
    detected_language: str = "unknown"
    char_count: int = 0
    word_count: int = 0
    content_hash: str = ""
    rejection_reason: Optional[str] = None


def normalize_text(text: str) -> str:
    """Apply Unicode NFKC normalization, strip unsafe control chars, and tidy spacing."""
    normalized = unicodedata.normalize("NFKC", text)
    normalized = normalized.replace("\r\n", "\n").replace("\r", "\n")
    normalized = _CONTROL_CHARS_RE.sub("", normalized)
    lines = [_MULTI_SPACE_RE.sub(" ", line).strip() for line in normalized.split("\n")]
    return "\n".join(line for line in lines if line)


def map_speaker_role(raw_speaker: Optional[str]) -> SpeakerRole:
    """Normalize a raw speaker label into a canonical SpeakerRole."""
    if not raw_speaker:
        return SpeakerRole.UNKNOWN
    token = re.sub(r"[^a-z]", "", raw_speaker.lower())
    if token in _AGENT_LABELS or token.startswith("agent") or token.startswith("bot"):
        return SpeakerRole.AGENT
    if token in _CUSTOMER_LABELS or token.startswith("cust") or token.startswith("user") or token.startswith("caller"):
        return SpeakerRole.CUSTOMER
    if token in _SYSTEM_LABELS:
        return SpeakerRole.SYSTEM
    return SpeakerRole.UNKNOWN


def detect_language_basic(text: str) -> str:
    """Lightweight deterministic language heuristic (no external API/weights)."""
    if not text.strip():
        return "unknown"
    alpha_chars = [ch for ch in text if ch.isalpha()]
    if not alpha_chars:
        return "unknown"
    latin_count = sum(1 for ch in alpha_chars if "LATIN" in unicodedata.name(ch, ""))
    latin_ratio = latin_count / len(alpha_chars)
    if latin_ratio < 0.5:
        return "non_latin"
    tokens = re.findall(r"[a-zA-Z]+", text.lower())
    if not tokens:
        return "unknown"
    sw_hits = sum(1 for tok in tokens if tok in _ENGLISH_STOPWORDS)
    if sw_hits >= 1 or len(tokens) <= 3:
        return "en"
    return "latin_other"


def compute_content_hash(agent_id: str, normalized_text: str) -> str:
    """Compute a deterministic SHA-256 fingerprint for duplicate detection."""
    payload = f"{agent_id.strip().lower()}::{normalized_text}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def preprocess_transcript(
    transcript: Union[str, Sequence[TranscriptTurnInput]],
    agent_id: str,
    max_chars: int = 100_000,
) -> PreprocessingResult:
    """Validate, normalize, segment, and fingerprint a conversation transcript."""
    if isinstance(transcript, str):
        raw_transcript = transcript
        normalized_text = normalize_text(transcript)
        turns = _segment_raw_transcript(normalized_text)
    elif isinstance(transcript, Sequence):
        raw_parts: List[str] = []
        turns = []
        norm_lines: List[str] = []
        for idx, item in enumerate(transcript):
            cleaned_utterance = normalize_text(item.text)
            raw_parts.append(f"{item.speaker}: {item.text}")
            if not cleaned_utterance:
                continue
            role = map_speaker_role(item.speaker)
            turns.append(
                NormalizedTurnSchema(
                    turn_index=len(turns),
                    speaker=role,
                    raw_speaker=item.speaker.strip(),
                    text=cleaned_utterance,
                    timestamp_offset_sec=item.timestamp_offset_sec,
                )
            )
            norm_lines.append(f"{item.speaker.strip()}: {cleaned_utterance}")
        raw_transcript = "\n".join(raw_parts)
        normalized_text = "\n".join(norm_lines)
    else:
        return PreprocessingResult(
            is_valid=False,
            raw_transcript=str(transcript),
            normalized_text="",
            rejection_reason="Unsupported transcript format; expected string or list of turns.",
        )

    if not normalized_text or not normalized_text.strip():
        return PreprocessingResult(
            is_valid=False,
            raw_transcript=raw_transcript,
            normalized_text="",
            rejection_reason="Empty or whitespace-only transcript.",
        )

    if len(normalized_text) > max_chars:
        return PreprocessingResult(
            is_valid=False,
            raw_transcript=raw_transcript[:max_chars],
            normalized_text=normalized_text[:max_chars],
            rejection_reason=f"Transcript exceeds maximum allowed length of {max_chars} characters.",
        )

    if not turns:
        turns = [
            NormalizedTurnSchema(
                turn_index=0,
                speaker=SpeakerRole.UNKNOWN,
                raw_speaker=None,
                text=normalized_text,
            )
        ]

    word_count = len(re.findall(r"\S+", normalized_text))
    alnum_count = sum(1 for ch in normalized_text if ch.isalnum())
    if alnum_count < 2:
        return PreprocessingResult(
            is_valid=False,
            raw_transcript=raw_transcript,
            normalized_text=normalized_text,
            rejection_reason="Transcript contains no meaningful alphanumeric content.",
        )

    return PreprocessingResult(
        is_valid=True,
        raw_transcript=raw_transcript,
        normalized_text=normalized_text,
        turns=turns,
        detected_language=detect_language_basic(normalized_text),
        char_count=len(normalized_text),
        word_count=word_count,
        content_hash=compute_content_hash(agent_id=agent_id, normalized_text=normalized_text),
    )


def _segment_raw_transcript(normalized_text: str) -> List[NormalizedTurnSchema]:
    """Split a normalized multi-line transcript into speaker-attributed turns."""
    turns: List[NormalizedTurnSchema] = []
    for line in normalized_text.split("\n"):
        line = line.strip()
        if not line:
            continue
        match = _SPEAKER_LINE_RE.match(line)
        if match:
            raw_speaker = (match.group("bracket_speaker") or match.group("colon_speaker") or "").strip()
            utterance = match.group("utterance").strip()
            role = map_speaker_role(raw_speaker)
            # Only treat prefix as speaker label if recognized OR bracketed; otherwise preserve whole line
            if role != SpeakerRole.UNKNOWN or match.group("bracket_speaker"):
                turns.append(
                    NormalizedTurnSchema(
                        turn_index=len(turns),
                        speaker=role,
                        raw_speaker=raw_speaker,
                        text=utterance,
                    )
                )
                continue

        if turns and turns[-1].speaker == SpeakerRole.UNKNOWN and not match:
            turns[-1].text = f"{turns[-1].text} {line}".strip()
        else:
            turns.append(
                NormalizedTurnSchema(
                    turn_index=len(turns),
                    speaker=SpeakerRole.UNKNOWN,
                    raw_speaker=None,
                    text=line,
                )
            )
    return turns
