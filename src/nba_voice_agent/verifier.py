"""Numeric Grounding Verifier, Voice Style Sanitizer, and Streaming Sentence Splitter."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any, Literal

from nba_voice_agent.schemas import GroundingCheckResult, ToolCallRecord

# Keys whose string representations contain IDs/timestamps rather than statistical values
_IGNORED_STRING_KEYS: frozenset[str] = frozenset(
    {"id", "game_id", "player_id", "doc_id", "turn_id", "session_id", "game_date", "timestamp_utc"}
)

# Contextual / non-stat numeric spans to mask before grounding checks
_CONTEXTUAL_MASK_PATTERNS: list[re.Pattern[str]] = [
    # Team name 76ers
    re.compile(r"\b76ers\b", re.IGNORECASE),
    # ISO dates and NBA season strings like 2025-26 or 2024-2025
    re.compile(r"\b\d{4}-\d{2}-\d{2}\b"),
    re.compile(r"\b20\d{2}-\d{2,4}\b"),
    # Quarter / period / OT markers
    re.compile(r"\b(?:Q[1-4]|OT[1-4]|[1-4](?:st|nd|rd|th|er|do|to|º|°))\b", re.IGNORECASE),
    # Three-point phrasing ("tiros de 3", "3 puntos", "3-point", "3pt", "3P") without masking splits like "2 de 3"
    re.compile(
        r"\b(?:(?:tiros?|tiro|linea|línea|triples?|lanzamientos?|rango|zona)\s+de\s+3(?:\s+puntos)?|"
        r"(?<!\d\s)de\s+3\s+puntos|3\s+puntos|3-point(?:er|ers)?|3pt|3p)\b",
        re.IGNORECASE,
    ),
    # Top-N, window counts, briefing durations, four factors, per-100 possessions
    re.compile(r"\btop\s+\d+\b", re.IGNORECASE),
    re.compile(r"\b(?:ultimos|últimos|last|past)\s+\d+\b", re.IGNORECASE),
    re.compile(
        r"\b\d+\s+(?:segundos|seconds|minutos\s+de\s+resumen|partidos|games|factores|factors|"
        r"posesiones|possessions|horas|hours|dias|días|days|semanas|weeks)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\b(?:per|por|cada)\s+100\b", re.IGNORECASE),
    # Clock timestamps like 1:24 or 0:42 (checked via PBP strings or contextual time)
    re.compile(r"\b\d{1,2}:\d{2}\b"),
]

# Extract numbers: preserves sign only when not a separator between digits (e.g., 124-121, 5-10)
_NUMBER_TOKEN_RE = re.compile(r"(?<![0-9A-Za-z])([+-]?\d+(?:\.\d+)?)(%)?")
# Score/split separator normalization so "124-121" or "5-10" yields positive 124, 121, 5, 10
_PAIR_DASH_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*[-–/]\s*(\d+(?:\.\d+)?)\b")

# Voice style issue detectors
_MD_TABLE_RE = re.compile(r"\|[-:\s]+\|")
_MD_HEADER_RE = re.compile(r"(?m)^\s*#{1,6}\s+")
_MD_BULLET_RE = re.compile(r"(?m)^\s*(?:[-*•]|\d+\.)\s+")
_URL_RE = re.compile(r"https?://|www\.", re.IGNORECASE)

# Abbreviations protected during sentence boundary splitting
_ABBREVIATIONS: tuple[str, ...] = (
    "Jr.",
    "Sr.",
    "St.",
    "Dr.",
    "Mr.",
    "Mrs.",
    "Ms.",
    "vs.",
    "Vs.",
    "No.",
    "Inc.",
    "etc.",
    "ej.",
    "aprox.",
    "approx.",
    "min.",
    "pts.",
    "reb.",
    "ast.",
    "avg.",
    "pct.",
    "U.S.",
    "L.A.",
    "N.Y.",
    "a.m.",
    "p.m.",
)

_SCORE_DASH_RE = re.compile(r"\b([4-9]\d|1\d{2}|2\d{2})\s*[-–]\s*([4-9]\d|1\d{2}|2\d{2})\b")
_SPANISH_HINT_RE = re.compile(
    r"[áéíóúñ¿¡]|\b(?:el|la|los|las|de|del|con|por|para|puntos|rebotes|asistencias|"
    r"anoche|partido|victoria|derrota|triples|cuarto|ganaron|perdieron)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class _ExtractedNumber:
    value: float
    is_float: bool
    is_pct: bool


def _mask_contextual_numbers(text: str) -> str:
    masked = text
    for pattern in _CONTEXTUAL_MASK_PATTERNS:
        masked = pattern.sub(" ", masked)
    return masked


def _extract_answer_numbers(answer: str) -> list[_ExtractedNumber]:
    """Extract numeric stats/scores/percentages from an assistant answer."""
    masked = _mask_contextual_numbers(answer)
    # Replace score/split dashes ("124-121", "5-10", "5/10") with spaces so both are positive
    cleaned = _PAIR_DASH_RE.sub(r"\1 \2", masked)

    extracted: list[_ExtractedNumber] = []
    for match in _NUMBER_TOKEN_RE.finditer(cleaned):
        raw_num, pct_sign = match.group(1), match.group(2)
        try:
            val = float(raw_num)
        except ValueError:
            continue
        if not math.isfinite(val):
            continue
        extracted.append(
            _ExtractedNumber(
                value=val,
                is_float=("." in raw_num),
                is_pct=bool(pct_sign),
            )
        )
    return extracted


def _extract_numbers_from_string(text: str) -> list[float]:
    """Extract numbers embedded inside grounded tool output text (recaps, snippets, streaks)."""
    cleaned = _PAIR_DASH_RE.sub(r"\1 \2", text)
    nums: list[float] = []
    # Also handle streak tokens like "W5" or "L3"
    for streak_m in re.finditer(r"\b[WL](\d+)\b", cleaned):
        nums.append(float(streak_m.group(1)))
    for match in _NUMBER_TOKEN_RE.finditer(cleaned):
        try:
            val = float(match.group(1))
        except ValueError:
            continue
        if math.isfinite(val):
            nums.append(val)
    return nums


def _collect_context_numbers(obj: Any, bucket: list[float], parent_key: str = "") -> None:
    """Recursively collect numeric evidence from tool outputs."""
    if obj is None or isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        val = float(obj)
        if math.isfinite(val):
            bucket.append(val)
        return
    if isinstance(obj, str):
        if parent_key.lower() in _IGNORED_STRING_KEYS or parent_key.lower().endswith("_id"):
            return
        bucket.extend(_extract_numbers_from_string(obj))
        return
    if isinstance(obj, dict):
        # Also derive exact score margin if home_score & away_score (or team/opponent score) exist
        if isinstance(obj.get("home_score"), (int, float)) and isinstance(
            obj.get("away_score"), (int, float)
        ):
            bucket.append(abs(float(obj["home_score"]) - float(obj["away_score"])))
        if isinstance(obj.get("team_score"), (int, float)) and isinstance(
            obj.get("opponent_score"), (int, float)
        ):
            bucket.append(abs(float(obj["team_score"]) - float(obj["opponent_score"])))

        for k, v in obj.items():
            _collect_context_numbers(v, bucket, parent_key=str(k))
        return
    if isinstance(obj, (list, tuple, set)):
        for item in obj:
            _collect_context_numbers(item, bucket, parent_key=parent_key)
        return
    if hasattr(obj, "model_dump"):
        _collect_context_numbers(obj.model_dump(), bucket, parent_key=parent_key)


def _is_number_grounded(item: _ExtractedNumber, context_nums: list[float]) -> bool:
    """Check whether an extracted number matches grounded context within strict tolerances."""
    val = item.value
    float_tol = max(0.15, 0.015 * abs(val))

    for ctx in context_nums:
        if item.is_float or item.is_pct:
            if abs(val - ctx) <= float_tol:
                return True
        else:
            # Strict integer match (allow 0.05 for rounded floats)
            if abs(val - ctx) <= 0.05:
                return True

        # Ratio <-> percentage conversion (e.g., 0.684 <-> 68.4 or 68%)
        if 0.0 <= abs(ctx) <= 1.5:
            ctx_as_pct = ctx * 100.0
            pct_tol = max(0.15, 0.015 * abs(val)) if (item.is_float or item.is_pct) else 0.05
            if abs(val - ctx_as_pct) <= pct_tol:
                return True
        if abs(ctx) > 1.0 and item.is_float and abs(val) <= 1.5:
            ctx_as_ratio = ctx / 100.0
            if abs(val - ctx_as_ratio) <= 0.015:
                return True

    return False


def _check_voice_style(answer: str, max_spoken_words: int) -> list[str]:
    issues: list[str] = []
    if _MD_TABLE_RE.search(answer):
        issues.append("markdown_table")
    if _MD_HEADER_RE.search(answer):
        issues.append("markdown_header")
    if _MD_BULLET_RE.search(answer):
        issues.append("bullet_list")
    if "**" in answer or "`" in answer:
        issues.append("markdown_emphasis")
    if _URL_RE.search(answer):
        issues.append("contains_url")
    word_count = len(answer.split())
    if word_count > max_spoken_words:
        issues.append(f"too_long:{word_count}>{max_spoken_words}")
    return issues


def verify_grounding(
    answer: str,
    tool_calls: list[ToolCallRecord],
    extra_context_numbers: list[float] | None = None,
    max_spoken_words: int = 160,
) -> GroundingCheckResult:
    """Verify every stat/score/percentage in an answer against tool outputs and check voice style."""
    extracted = _extract_answer_numbers(answer)
    context_numbers: list[float] = []

    for call in tool_calls:
        if call.success:
            _collect_context_numbers(call.output, context_numbers)
    if extra_context_numbers:
        for num in extra_context_numbers:
            if math.isfinite(float(num)):
                context_numbers.append(float(num))

    checked: list[float] = []
    unverified: list[float] = []
    for item in extracted:
        checked.append(item.value)
        if not _is_number_grounded(item, context_numbers):
            unverified.append(item.value)

    voice_issues = _check_voice_style(answer, max_spoken_words=max_spoken_words)
    passed = len(unverified) == 0

    if passed and not voice_issues:
        summary = f"Grounded: {len(checked)}/{len(checked)} numbers verified; voice style OK."
    elif passed:
        summary = (
            f"Grounded: {len(checked)}/{len(checked)} numbers verified; "
            f"voice style issues: {', '.join(voice_issues)}."
        )
    else:
        summary = (
            f"Unverified numbers detected ({len(unverified)}/{len(checked)}): {unverified}."
        )
        if voice_issues:
            summary += f" Voice style issues: {', '.join(voice_issues)}."

    return GroundingCheckResult(
        passed=passed,
        checked_numbers=checked,
        unverified_numbers=unverified,
        voice_style_issues=voice_issues,
        summary=summary,
    )


def sanitize_for_voice(text: str, language: Literal["es", "en"] | None = None) -> str:
    """Strip markdown artifacts and normalize score dashes for natural TTS pronunciation."""
    if not text:
        return ""

    lang = language
    if lang is None:
        lang = "es" if _SPANISH_HINT_RE.search(text) else "en"

    cleaned = text
    # Convert markdown links [label](url) -> label
    cleaned = re.sub(r"\[([^\]]+)\]\((?:https?://|www\.)[^)]+\)", r"\1", cleaned)
    # Remove bare URLs
    cleaned = re.sub(r"https?://\S+|www\.\S+", "", cleaned)
    # Remove markdown table separator rows
    cleaned = re.sub(r"(?m)^\s*\|?[-:\s|]+\|[-:\s|]*$", "", cleaned)
    # Flatten remaining pipes
    cleaned = cleaned.replace("|", ", ")

    # Process line-by-line to strip headings and bullet/list markers cleanly
    lines: list[str] = []
    for raw_line in cleaned.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        line = re.sub(r"^#{1,6}\s+", "", line)
        line = re.sub(r"^(?:[-*•]|\d+\.)\s+", "", line)
        line = line.replace("**", "").replace("__", "").replace("`", "").replace("~~", "")
        line = line.strip()
        if not line:
            continue
        if lines and not re.search(r"[.!?…:]$", lines[-1]):
            lines[-1] = f"{lines[-1]}."
        lines.append(line)

    result = " ".join(lines)
    # Remove stray emphasis asterisks around words (*word* -> word)
    result = re.sub(r"\*([^*]+)\*", r"\1", result)

    # Normalize NBA score dashes (e.g., 124-121 -> "124 a 121" or "124 to 121")
    connector = " a " if lang == "es" else " to "
    result = _SCORE_DASH_RE.sub(rf"\1{connector}\2", result)

    # Collapse whitespace and clean duplicate punctuation
    result = re.sub(r"\s+([,.;:!?])", r"\1", result)
    result = re.sub(r"\s{2,}", " ", result).strip()
    return result


def split_into_sentences(text: str) -> list[str]:
    """Split text into clean spoken sentences respecting decimals and common abbreviations."""
    normalized = " ".join(text.split())
    if not normalized:
        return []

    # Protect decimals (e.g., 68.4, 114.2) and common abbreviations before splitting
    placeholder = "<DOT>"
    protected = re.sub(r"(?<=\d)\.(?=\d)", placeholder, normalized)

    for abbr in _ABBREVIATIONS:
        safe = abbr.replace(".", placeholder)
        protected = re.sub(
            rf"(?<!\w){re.escape(abbr)}(?!\w)",
            safe,
            protected,
        )

    # Split after sentence-ending punctuation followed by whitespace (supports Spanish ¿ / ¡)
    raw_parts = re.split(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÑ0-9¡¿\"'(])", protected)

    sentences: list[str] = []
    for part in raw_parts:
        restored = part.replace(placeholder, ".").strip()
        if restored:
            sentences.append(restored)
    return sentences
