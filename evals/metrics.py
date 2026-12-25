"""Deterministic, zero-LLM-judge evaluation metrics for nba-voice-agent."""

from __future__ import annotations

import math
import re
import unicodedata

from nba_voice_agent.entities import TEAM_FULL_NAMES
from nba_voice_agent.schemas import (
    EvalCase,
    EvalCaseResult,
    EvalSuiteSummary,
    TurnResponse,
)

# Number parsing patterns
_SPANISH_DECIMAL_RE = re.compile(r"(?<![0-9A-Za-z])([+-]?\d{1,3}),(\d{1,2})(?![0-9])")
_PAIR_DASH_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*[-–/]\s*(\d+(?:\.\d+)?)\b")
_NUMBER_TOKEN_RE = re.compile(r"(?<![0-9A-Za-z])([+-]?\d+(?:\.\d+)?)(%)?")
_STREAK_TOKEN_RE = re.compile(r"\b[WL](\d+)\b")

# Voice style compliance patterns
_MD_TABLE_RE = re.compile(r"\|[-:\s]+\|")
_MD_HEADER_RE = re.compile(r"(?m)^\s*#{1,6}\s+")
_MD_BULLET_RE = re.compile(r"(?m)^\s*(?:[-*•]|\d+\.)\s+")
_URL_RE = re.compile(r"https?://|www\.", re.IGNORECASE)


def _normalize_text(text: str) -> str:
    """Lowercase and strip diacritics for accent-insensitive ES/EN matching."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    ascii_only = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", ascii_only).strip()


# Precompute reverse team lookup and answer-surface variants per canonical 3-letter team code
_TEAM_NAME_TO_CODE: dict[str, str] = {
    _normalize_text(full_name): code for code, full_name in TEAM_FULL_NAMES.items()
}

_TEAM_ANSWER_VARIANTS: dict[str, tuple[str, ...]] = {}
for _code, _full_name in TEAM_FULL_NAMES.items():
    _norm_full = _normalize_text(_full_name)
    _parts = _norm_full.split()
    _variants = [_code.lower(), _norm_full]
    if _code == "POR":
        _variants.extend(["trail blazers", "blazers"])
    elif len(_parts) >= 2:
        _variants.append(_parts[-1])
    if _code == "PHI":
        _variants.append("sixers")
    elif _code == "DAL":
        _variants.append("mavs")
    elif _code == "CLE":
        _variants.append("cavs")
    elif _code == "MIN":
        _variants.append("wolves")
    _TEAM_ANSWER_VARIANTS[_code] = tuple(dict.fromkeys(_variants))


def _extract_numbers(text: str) -> list[tuple[float, bool]]:
    """Extract (value, is_pct) numeric tokens from an answer string."""
    if not text:
        return []
    # Normalize Spanish comma decimals (e.g., "68,4%" -> "68.4%")
    normalized = _SPANISH_DECIMAL_RE.sub(r"\1.\2", text)
    # Split score/split/run pairs (e.g., "124-121", "11-2", "5/10") into positive tokens
    normalized = _PAIR_DASH_RE.sub(r"\1 \2", normalized)

    extracted: list[tuple[float, bool]] = []
    for match in _NUMBER_TOKEN_RE.finditer(normalized):
        raw_num, pct_sign = match.group(1), match.group(2)
        try:
            val = float(raw_num)
        except ValueError:
            continue
        if math.isfinite(val):
            extracted.append((val, bool(pct_sign)))

    for streak_m in _STREAK_TOKEN_RE.finditer(text):
        extracted.append((float(streak_m.group(1)), False))

    return extracted


def _contains_phrase(norm_text: str, phrase: str) -> bool:
    """Word-boundary substring match on normalized text."""
    norm_phrase = _normalize_text(phrase)
    if not norm_phrase:
        return False
    return bool(re.search(rf"(?<!\w){re.escape(norm_phrase)}(?!\w)", norm_text))


def _check_voice_style_ok(answer: str, max_spoken_words: int) -> bool:
    """Deterministically verify spoken-style compliance and word budget."""
    stripped = answer.strip()
    if not stripped:
        return False
    if _MD_TABLE_RE.search(stripped):
        return False
    if _MD_HEADER_RE.search(stripped):
        return False
    if _MD_BULLET_RE.search(stripped):
        return False
    if "**" in stripped or "`" in stripped:
        return False
    if _URL_RE.search(stripped):
        return False
    word_count = len(stripped.split())
    return 0 < word_count <= max_spoken_words


def _percentile(values: list[float], pct: float) -> float:
    """Compute linear-interpolated percentile matching numpy.percentile."""
    if not values:
        return 0.0
    ordered = sorted(float(v) for v in values)
    if len(ordered) == 1:
        return round(ordered[0], 2)
    rank = (pct / 100.0) * (len(ordered) - 1)
    lo = int(math.floor(rank))
    hi = int(math.ceil(rank))
    if lo == hi:
        return round(ordered[lo], 2)
    weight = rank - lo
    return round(ordered[lo] * (1.0 - weight) + ordered[hi] * weight, 2)


def score_tool_selection(
    expected_tools: list[str],
    actual_tools: list[str],
    should_abstain: bool,
) -> float:
    """Score tool-routing accuracy in [0.0, 1.0].

    - When ``expected_tools`` is empty and ``should_abstain`` is True, returns 1.0 only if
      no unnecessary tools were called.
    - When ``expected_tools`` is non-empty, returns full recall when at most one complementary
      tool was called alongside the expected set, and F1 if excessive tools were spammed.
    """
    exp = {t.strip() for t in expected_tools if t and t.strip()}
    act = {t.strip() for t in actual_tools if t and t.strip()}

    if not exp:
        if should_abstain:
            return 1.0 if not act else 0.0
        return 1.0

    if not act:
        return 0.0

    hits = len(exp & act)
    if hits == 0:
        return 0.0

    recall = hits / len(exp)
    if len(act) <= len(exp) + 1:
        return round(recall, 4)

    precision = hits / len(act)
    f1 = (2.0 * precision * recall) / (precision + recall)
    return round(f1, 4)


def score_entity_resolution(
    expected_entities: list[str],
    resolved_teams: list[str],
    resolved_players: list[str],
    answer: str,
) -> float:
    """Score canonical entity resolution accuracy in [0.0, 1.0].

    Grants 1.0 per expected entity found in ``resolved_teams`` or ``resolved_players``,
    or 0.5 partial credit if absent from resolved entities but canonically surfaced in ``answer``.
    """
    if not expected_entities:
        return 1.0

    norm_teams = {t.strip().upper() for t in resolved_teams if t and t.strip()}
    norm_players = {_normalize_text(p) for p in resolved_players if p and p.strip()}
    norm_answer = _normalize_text(answer)

    total = 0.0
    for entity in expected_entities:
        raw_upper = entity.strip().upper()
        norm_ent = _normalize_text(entity)

        # Canonical team code check (direct 3-letter code or full team name)
        team_code: str | None = None
        if raw_upper in TEAM_FULL_NAMES:
            team_code = raw_upper
        elif norm_ent in _TEAM_NAME_TO_CODE:
            team_code = _TEAM_NAME_TO_CODE[norm_ent]

        if team_code is not None:
            if team_code in norm_teams:
                total += 1.0
                continue
            if any(_contains_phrase(norm_answer, v) for v in _TEAM_ANSWER_VARIANTS[team_code]):
                total += 0.5
            continue

        # Canonical player name check
        if norm_ent in norm_players:
            total += 1.0
            continue
        if _contains_phrase(norm_answer, entity):
            total += 0.5

    return round(total / len(expected_entities), 4)


def score_numeric_recall(expected_numbers: list[float], answer: str) -> float:
    """Score recall of expected numbers in an answer string in [0.0, 1.0].

    - Integers require exact match (within 0.05 tolerance for formatting like ``32.0`` vs ``32``).
    - Floats and percentages allow 1.5% relative tolerance (0.15 floor for percentages/ratings,
      0.015 floor for unit-scale ratios) plus automatic ratio <-> percentage conversion
      (e.g., ``0.684`` <-> ``68.4%``).
    """
    if not expected_numbers:
        return 1.0

    candidates = _extract_numbers(answer)
    if not candidates:
        return 0.0

    matched = 0
    for raw_exp in expected_numbers:
        exp = float(raw_exp)
        is_exp_int = exp.is_integer()
        found = False

        for cand_val, _is_pct in candidates:
            if is_exp_int:
                # Exact integer match
                if abs(cand_val - exp) <= 0.05:
                    found = True
                    break
                # Ratio -> percentage match for whole percentages (e.g. 0.60 <-> 60%)
                if 0.0 < abs(cand_val) <= 1.5 and abs(cand_val * 100.0 - exp) <= 0.5:
                    found = True
                    break
            else:
                if abs(exp) <= 1.5:
                    ratio_tol = max(0.015, 0.015 * abs(exp))
                    if abs(cand_val - exp) <= ratio_tol:
                        found = True
                        break
                    # Expected is a ratio (e.g. 0.238) and answer reports percentage (23.8%)
                    exp_as_pct = exp * 100.0
                    pct_tol = max(0.15, 0.015 * abs(exp_as_pct))
                    if abs(cand_val - exp_as_pct) <= pct_tol:
                        found = True
                        break
                else:
                    float_tol = max(0.15, 0.015 * abs(exp))
                    if abs(cand_val - exp) <= float_tol:
                        found = True
                        break
                    # Expected is a percentage (e.g. 68.4) and answer reports ratio (0.684)
                    if 0.0 < abs(cand_val) <= 1.5:
                        cand_as_pct = cand_val * 100.0
                        if abs(cand_as_pct - exp) <= float_tol:
                            found = True
                            break

        if found:
            matched += 1

    return round(matched / len(expected_numbers), 4)


def _score_substring_recall(expected_substrings: list[str], answer: str) -> float:
    """Accent- and case-insensitive recall for qualitative expected substrings."""
    if not expected_substrings:
        return 1.0
    norm_answer = _normalize_text(answer)
    if not norm_answer:
        return 0.0
    hits = sum(1 for sub in expected_substrings if _normalize_text(sub) in norm_answer)
    return round(hits / len(expected_substrings), 4)


def compute_abstention_f1(y_true: list[bool], y_pred: list[bool]) -> float:
    """Compute binary F1 score for abstention detection (positive class = should abstain)."""
    if len(y_true) != len(y_pred):
        raise ValueError(
            f"y_true and y_pred must have the same length ({len(y_true)} != {len(y_pred)})."
        )

    tp = sum(1 for t, p in zip(y_true, y_pred) if t and p)
    fp = sum(1 for t, p in zip(y_true, y_pred) if (not t) and p)
    fn = sum(1 for t, p in zip(y_true, y_pred) if t and (not p))

    if tp == 0 and fp == 0 and fn == 0:
        return 1.0
    if tp == 0:
        return 0.0

    precision = tp / (tp + fp)
    recall = tp / (tp + fn)
    return round((2.0 * precision * recall) / (precision + recall), 4)


def evaluate_case_result(case: EvalCase, final_response: TurnResponse) -> EvalCaseResult:
    """Deterministically evaluate a single EvalCase against the agent's final TurnResponse."""
    trace = final_response.trace
    tools_called = [tc.tool_name for tc in trace.tool_calls]

    tool_acc = score_tool_selection(
        expected_tools=case.expected_tools,
        actual_tools=tools_called,
        should_abstain=case.should_abstain,
    )
    entity_acc = score_entity_resolution(
        expected_entities=case.expected_entities,
        resolved_teams=trace.resolved_entities.teams,
        resolved_players=trace.resolved_entities.players,
        answer=final_response.answer,
    )

    if case.expected_numbers:
        numeric_acc = score_numeric_recall(case.expected_numbers, final_response.answer)
    elif case.should_abstain:
        numeric_acc = 1.0 if final_response.abstained else 0.0
    elif case.expected_substrings:
        numeric_acc = _score_substring_recall(case.expected_substrings, final_response.answer)
    else:
        numeric_acc = 1.0

    abstention_correct = bool(final_response.abstained) == bool(case.should_abstain)
    voice_ok = _check_voice_style_ok(
        final_response.answer,
        max_spoken_words=case.max_spoken_words,
    )

    return EvalCaseResult(
        case_id=case.case_id,
        category=case.category,
        tool_accuracy=tool_acc,
        entity_accuracy=entity_acc,
        numeric_accuracy=numeric_acc,
        grounding_passed=bool(trace.grounding.passed),
        abstention_correct=abstention_correct,
        voice_style_ok=voice_ok,
        ttfa_ms=round(float(trace.latency.ttfa_ms), 2),
        total_ms=round(float(trace.latency.total_ms), 2),
        answer=final_response.answer,
        tools_called=tools_called,
    )


def aggregate_suite(
    variant_name: str,
    case_results: list[EvalCaseResult],
    cases: list[EvalCase],
) -> EvalSuiteSummary:
    """Aggregate per-case evaluation results into a single EvalSuiteSummary."""
    n = len(case_results)
    if n == 0:
        return EvalSuiteSummary(
            variant_name=variant_name,
            total_cases=0,
            tool_selection_accuracy=0.0,
            entity_resolution_accuracy=0.0,
            numeric_grounding_accuracy=0.0,
            grounding_pass_rate=0.0,
            abstention_f1=0.0,
            voice_compliance_rate=0.0,
            p50_ttfa_ms=0.0,
            p95_ttfa_ms=0.0,
            p50_total_ms=0.0,
            cases=[],
        )

    case_by_id = {c.case_id: c for c in cases}
    y_true: list[bool] = []
    y_pred: list[bool] = []
    for res in case_results:
        case = case_by_id.get(res.case_id)
        truth = bool(case.should_abstain) if case is not None else False
        pred = truth if res.abstention_correct else (not truth)
        y_true.append(truth)
        y_pred.append(pred)

    ttfa_vals = [float(r.ttfa_ms) for r in case_results]
    total_vals = [float(r.total_ms) for r in case_results]

    return EvalSuiteSummary(
        variant_name=variant_name,
        total_cases=n,
        tool_selection_accuracy=round(sum(r.tool_accuracy for r in case_results) / n, 4),
        entity_resolution_accuracy=round(sum(r.entity_accuracy for r in case_results) / n, 4),
        numeric_grounding_accuracy=round(sum(r.numeric_accuracy for r in case_results) / n, 4),
        grounding_pass_rate=round(sum(1.0 for r in case_results if r.grounding_passed) / n, 4),
        abstention_f1=compute_abstention_f1(y_true, y_pred),
        voice_compliance_rate=round(sum(1.0 for r in case_results if r.voice_style_ok) / n, 4),
        p50_ttfa_ms=_percentile(ttfa_vals, 50.0),
        p95_ttfa_ms=_percentile(ttfa_vals, 95.0),
        p50_total_ms=_percentile(total_vals, 50.0),
        cases=list(case_results),
    )


def format_ablation_markdown(summaries: list[EvalSuiteSummary]) -> str:
    """Format an ablation benchmark comparison table in GitHub-Flavored Markdown."""
    header = (
        "| Variant | Cases | Tool Acc | Entity Acc | Numeric Recall | "
        "Grounding Pass | Abstention F1 | Voice OK | P50 TTFA (ms) | P95 TTFA (ms) | P50 Total (ms) |"
    )
    divider = (
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"
    )
    lines = [header, divider]

    for s in summaries:
        lines.append(
            f"| {s.variant_name} "
            f"| {s.total_cases} "
            f"| {s.tool_selection_accuracy * 100:.1f}% "
            f"| {s.entity_resolution_accuracy * 100:.1f}% "
            f"| {s.numeric_grounding_accuracy * 100:.1f}% "
            f"| {s.grounding_pass_rate * 100:.1f}% "
            f"| {s.abstention_f1 * 100:.1f}% "
            f"| {s.voice_compliance_rate * 100:.1f}% "
            f"| {s.p50_ttfa_ms:.1f} "
            f"| {s.p95_ttfa_ms:.1f} "
            f"| {s.p50_total_ms:.1f} |"
        )

    return "\n".join(lines)
