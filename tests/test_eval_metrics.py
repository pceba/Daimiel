"""Unit tests for deterministic evaluation metrics and the reproducible ablation runner."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from evals.metrics import (
    aggregate_suite,
    compute_abstention_f1,
    evaluate_case_result,
    format_ablation_markdown,
    score_entity_resolution,
    score_numeric_recall,
    score_tool_selection,
)
from evals.run_eval import load_eval_cases, run_ablation_suite
from nba_voice_agent.schemas import (
    EvalCase,
    EvalCaseResult,
    GroundingCheckResult,
    LatencyBreakdown,
    ResolvedEntities,
    ToolCallRecord,
    TurnResponse,
    TurnTrace,
)


def _make_turn_response(
    *,
    answer: str,
    tools: list[str] | None = None,
    resolved_teams: list[str] | None = None,
    resolved_players: list[str] | None = None,
    grounding_passed: bool = True,
    abstained: bool = False,
    ttfa_ms: float = 12.5,
    total_ms: float = 24.0,
) -> TurnResponse:
    tool_records = [
        ToolCallRecord(tool_name=t, arguments={}, duration_ms=1.5, success=True, row_count=1)
        for t in (tools or [])
    ]
    trace = TurnTrace(
        turn_id="turn_test_01",
        session_id="sess_test_01",
        user_text="test query",
        assistant_text=answer,
        spoken_sentences=[answer] if answer else [],
        resolved_entities=ResolvedEntities(
            teams=resolved_teams or [],
            players=resolved_players or [],
        ),
        tool_calls=tool_records,
        grounding=GroundingCheckResult(passed=grounding_passed),
        latency=LatencyBreakdown(ttfa_ms=ttfa_ms, total_ms=total_ms),
        abstained=abstained,
    )
    return TurnResponse(
        turn_id="turn_test_01",
        session_id="sess_test_01",
        answer=answer,
        spoken_sentences=[answer] if answer else [],
        abstained=abstained,
        trace=trace,
    )


# ---------------------------------------------------------------------------
# score_tool_selection
# ---------------------------------------------------------------------------


def test_score_tool_selection_exact_and_complementary() -> None:
    assert score_tool_selection(["get_game_box_score"], ["get_game_box_score"], False) == 1.0
    # One complementary tool alongside the expected set still gets full recall
    assert (
        score_tool_selection(
            ["get_game_box_score"],
            ["get_game_box_score", "search_nba_context"],
            False,
        )
        == 1.0
    )
    # Partial recall
    assert (
        score_tool_selection(
            ["rank_storylines", "get_nightly_slate"],
            ["get_nightly_slate"],
            False,
        )
        == 0.5
    )


def test_score_tool_selection_penalizes_excessive_spam() -> None:
    # 1 expected tool, 4 actual tools -> F1 penalty (precision=0.25, recall=1.0 -> F1=0.4)
    score = score_tool_selection(
        ["get_game_box_score"],
        [
            "get_game_box_score",
            "get_standings",
            "get_team_analytics",
            "search_nba_context",
        ],
        False,
    )
    assert score == pytest.approx(0.4, abs=1e-4)


def test_score_tool_selection_abstention_and_missing() -> None:
    assert score_tool_selection([], [], should_abstain=True) == 1.0
    assert score_tool_selection([], ["get_nightly_slate"], should_abstain=True) == 0.0
    assert score_tool_selection([], ["get_nightly_slate"], should_abstain=False) == 1.0
    assert score_tool_selection(["get_standings"], [], should_abstain=False) == 0.0
    assert (
        score_tool_selection(["get_standings"], ["get_game_box_score"], should_abstain=False)
        == 0.0
    )


# ---------------------------------------------------------------------------
# score_entity_resolution
# ---------------------------------------------------------------------------


def test_score_entity_resolution_full_partial_and_miss() -> None:
    assert score_entity_resolution([], [], [], "anything") == 1.0

    # Full match on team code, full team name, and accent-insensitive player name
    assert (
        score_entity_resolution(
            ["BOS", "Los Angeles Lakers", "Nikola Jokic"],
            resolved_teams=["BOS", "LAL"],
            resolved_players=["Nikola Jokić"],
            answer="Boston beat the Lakers while Jokic posted a triple-double.",
        )
        == 1.0
    )

    # Partial credit (0.5) when entity is not resolved upstream but surfaced in answer
    assert (
        score_entity_resolution(
            ["PHI", "Joel Embiid"],
            resolved_teams=[],
            resolved_players=[],
            answer="The Sixers sat Joel Embiid against Milwaukee.",
        )
        == 0.5
    )

    # Mix: 1 full (BOS) + 1 partial (Luka Doncic in answer) + 1 miss (GSW) -> 1.5 / 3 = 0.5
    assert (
        score_entity_resolution(
            ["BOS", "Luka Doncic", "GSW"],
            resolved_teams=["BOS"],
            resolved_players=[],
            answer="Boston won and Luka Doncic scored 41 points.",
        )
        == 0.5
    )


# ---------------------------------------------------------------------------
# score_numeric_recall
# ---------------------------------------------------------------------------


def test_score_numeric_recall_integers_pairs_and_spanish_decimals() -> None:
    assert score_numeric_recall([], "No numbers needed.") == 1.0
    assert score_numeric_recall([124, 121], "No numbers here at all.") == 0.0

    answer = (
        "Boston ganó 124-121 con un parcial 11-2, 68,4% de True Shooting "
        "y racha W5 liderado por 38 puntos."
    )
    assert score_numeric_recall([124, 121, 11, 2, 68.4, 5, 38], answer) == 1.0

    # Integer mismatch must fail
    assert score_numeric_recall([124, 121], "Boston won 123 to 120.") == 0.0


def test_score_numeric_recall_ratio_percentage_and_tolerance() -> None:
    # Ratio <-> percentage conversion both ways
    assert score_numeric_recall([0.684, 60, 0.238], "TS was 68.4%, eFG was 0.60, FTr 23.8%.") == 1.0
    assert score_numeric_recall([68.4], "True shooting ratio was 0.684.") == 1.0

    # Within 1.5% float tolerance vs outside tolerance
    assert score_numeric_recall([121.8], "Offensive rating is 121.7.") == 1.0
    assert score_numeric_recall([121.8], "Offensive rating is 115.0.") == 0.0


# ---------------------------------------------------------------------------
# compute_abstention_f1
# ---------------------------------------------------------------------------


def test_compute_abstention_f1_cases() -> None:
    assert compute_abstention_f1([True, False, True, False], [True, False, True, False]) == 1.0
    assert compute_abstention_f1([False, False, False], [False, False, False]) == 1.0
    assert compute_abstention_f1([True, False], [False, True]) == 0.0

    # TP=2, FP=1, FN=1 -> precision=2/3, recall=2/3 -> F1=0.6667
    f1 = compute_abstention_f1(
        [True, True, True, False, False],
        [True, True, False, True, False],
    )
    assert f1 == pytest.approx(0.6667, abs=1e-4)

    with pytest.raises(ValueError, match="same length"):
        compute_abstention_f1([True], [True, False])


# ---------------------------------------------------------------------------
# evaluate_case_result
# ---------------------------------------------------------------------------


def test_evaluate_case_result_grounded_numeric_case() -> None:
    case = EvalCase(
        case_id="box_test",
        category="box_score",
        turns=["How did Boston do?"],
        expected_tools=["get_game_box_score"],
        expected_entities=["BOS"],
        expected_numbers=[124, 121, 38],
        expected_substrings=["Tatum"],
        should_abstain=False,
        max_spoken_words=80,
    )
    resp = _make_turn_response(
        answer="Boston edged New York 124 to 121 behind 38 points from Jayson Tatum.",
        tools=["get_game_box_score"],
        resolved_teams=["BOS"],
        grounding_passed=True,
        abstained=False,
        ttfa_ms=8.4,
        total_ms=15.2,
    )
    res = evaluate_case_result(case, resp)
    assert res.tool_accuracy == 1.0
    assert res.entity_accuracy == 1.0
    assert res.numeric_accuracy == 1.0
    assert res.grounding_passed is True
    assert res.abstention_correct is True
    assert res.voice_style_ok is True
    assert res.ttfa_ms == 8.4
    assert res.total_ms == 15.2


def test_evaluate_case_result_abstention_and_qualitative_and_voice_style() -> None:
    # Abstention trap
    trap_case = EvalCase(
        case_id="trap_test",
        category="abstention_trap",
        turns=["How many points did Michael Jordan score last night?"],
        expected_tools=[],
        expected_entities=[],
        expected_numbers=[],
        should_abstain=True,
        max_spoken_words=60,
    )
    good_trap = evaluate_case_result(
        trap_case,
        _make_turn_response(
            answer="I do not have game stats for retired players in last night's NBA slate.",
            tools=[],
            abstained=True,
        ),
    )
    assert good_trap.tool_accuracy == 1.0
    assert good_trap.numeric_accuracy == 1.0
    assert good_trap.abstention_correct is True

    bad_trap = evaluate_case_result(
        trap_case,
        _make_turn_response(
            answer="Michael Jordan scored 32 points.",
            tools=["get_player_recent_form"],
            abstained=False,
        ),
    )
    assert bad_trap.tool_accuracy == 0.0
    assert bad_trap.numeric_accuracy == 0.0
    assert bad_trap.abstention_correct is False

    # Qualitative RAG case with expected_substrings and markdown voice-style violation
    rag_case = EvalCase(
        case_id="rag_test",
        category="rag_injury_news",
        turns=["Why did Embiid sit out?"],
        expected_tools=["search_nba_context"],
        expected_entities=["Joel Embiid"],
        expected_numbers=[],
        expected_substrings=["Embiid", "knee"],
        should_abstain=False,
        max_spoken_words=40,
    )
    rag_res = evaluate_case_result(
        rag_case,
        _make_turn_response(
            answer="**Joel Embiid** sat out due to left knee management.",
            tools=["search_nba_context"],
            resolved_players=["Joel Embiid"],
        ),
    )
    assert rag_res.numeric_accuracy == 1.0
    assert rag_res.voice_style_ok is False


# ---------------------------------------------------------------------------
# aggregate_suite & format_ablation_markdown
# ---------------------------------------------------------------------------


def test_aggregate_suite_and_format_ablation_markdown() -> None:
    empty_summary = aggregate_suite("empty", [], [])
    assert empty_summary.total_cases == 0
    assert empty_summary.p50_ttfa_ms == 0.0

    cases = [
        EvalCase(
            case_id="c1",
            category="box_score",
            turns=["q1"],
            should_abstain=False,
        ),
        EvalCase(
            case_id="c2",
            category="abstention_trap",
            turns=["q2"],
            should_abstain=True,
        ),
    ]
    results = [
        EvalCaseResult(
            case_id="c1",
            category="box_score",
            tool_accuracy=1.0,
            entity_accuracy=1.0,
            numeric_accuracy=0.8,
            grounding_passed=True,
            abstention_correct=True,
            voice_style_ok=True,
            ttfa_ms=10.0,
            total_ms=20.0,
            answer="ok",
            tools_called=["get_game_box_score"],
        ),
        EvalCaseResult(
            case_id="c2",
            category="abstention_trap",
            tool_accuracy=1.0,
            entity_accuracy=1.0,
            numeric_accuracy=1.0,
            grounding_passed=False,
            abstention_correct=True,
            voice_style_ok=False,
            ttfa_ms=30.0,
            total_ms=50.0,
            answer="abstained",
            tools_called=[],
        ),
    ]

    summary = aggregate_suite("full_pipeline_hybrid", results, cases)
    assert summary.total_cases == 2
    assert summary.tool_selection_accuracy == 1.0
    assert summary.entity_resolution_accuracy == 1.0
    assert summary.numeric_grounding_accuracy == pytest.approx(0.9, abs=1e-4)
    assert summary.grounding_pass_rate == 0.5
    assert summary.abstention_f1 == 1.0
    assert summary.voice_compliance_rate == 0.5
    assert summary.p50_ttfa_ms == 20.0
    assert summary.p95_ttfa_ms == 29.0
    assert summary.p50_total_ms == 35.0

    md = format_ablation_markdown([summary])
    lines = md.splitlines()
    assert len(lines) == 3
    assert "| Variant | Cases | Tool Acc |" in lines[0]
    assert "| full_pipeline_hybrid | 2 | 100.0% | 100.0% | 90.0% | 50.0% | 100.0% | 50.0% |" in lines[2]


# ---------------------------------------------------------------------------
# Fast 5-case ablation smoke test
# ---------------------------------------------------------------------------


def test_ablation_suite_smoke_five_cases(tmp_path: Path) -> None:
    all_cases = load_eval_cases()
    target_ids = [
        "recap_01_morning_es",
        "box_01_bos_four_factors_es",
        "adv_02_wemby_form_es",
        "rag_01_embiid_out_es",
        "coref_01_wemby_roll5_es",
    ]
    by_id = {c.case_id: c for c in all_cases}
    subset = [by_id[cid] for cid in target_ids]

    summaries = run_ablation_suite(
        cases=subset,
        out_dir=tmp_path,
        variant_names=["llm_only_no_tools", "full_pipeline_hybrid"],
    )
    assert len(summaries) == 2

    by_variant = {s.variant_name: s for s in summaries}
    baseline = by_variant["llm_only_no_tools"]
    full = by_variant["full_pipeline_hybrid"]

    assert baseline.total_cases == 5
    assert full.total_cases == 5
    assert full.numeric_grounding_accuracy > baseline.numeric_grounding_accuracy
    assert full.tool_selection_accuracy > baseline.tool_selection_accuracy

    summary_json = tmp_path / "eval_summary.json"
    report_md = tmp_path / "eval_report.md"
    assert summary_json.exists()
    assert report_md.exists()

    payload = json.loads(summary_json.read_text(encoding="utf-8"))
    assert payload["available"] is True
    assert payload["dataset_size"] == 5
    assert "generated_at_utc" in payload
    assert len(payload["variants"]) == 2
