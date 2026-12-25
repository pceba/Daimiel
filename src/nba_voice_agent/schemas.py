"""Strict Pydantic domain, tool, agent, voice, telemetry, and eval schemas."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# NBA Domain Models
# ---------------------------------------------------------------------------


class GameSummary(BaseModel):
    game_id: str
    game_date: str  # YYYY-MM-DD
    home_team: str
    away_team: str
    home_team_name: str
    away_team_name: str
    home_score: int
    away_score: int
    status: str = "FINAL"
    overtime_periods: int = 0
    lead_changes: int = 0
    largest_lead: int = 0
    winner: str = ""
    margin: int = 0
    is_close_game: bool = False
    is_upset: bool = False
    excitement_index: float = 0.0
    headline: str = ""


class PlayerBoxScore(BaseModel):
    game_id: str
    game_date: str
    player_id: str
    player_name: str
    team: str
    opponent: str
    is_starter: bool = True
    minutes: float = 0.0
    points: int = 0
    rebounds: int = 0
    assists: int = 0
    steals: int = 0
    blocks: int = 0
    turnovers: int = 0
    fgm: int = 0
    fga: int = 0
    fg3m: int = 0
    fg3a: int = 0
    ftm: int = 0
    fta: int = 0
    oreb: int = 0
    dreb: int = 0
    plus_minus: int = 0
    ts_pct: float = 0.0
    efg_pct: float = 0.0
    game_score: float = 0.0


class TeamAnalytics(BaseModel):
    team: str
    team_name: str
    conference: Literal["East", "West"]
    wins: int
    losses: int
    win_pct: float
    conf_rank: int
    ortg: float
    drtg: float
    net_rtg: float
    pace: float
    efg_pct: float
    tov_pct: float
    orb_pct: float
    ftr: float
    last_10: str
    streak: str
    games_behind: float = 0.0
    home_record: str = ""
    away_record: str = ""
    playoff_zone: Literal["PLAYOFFS", "PLAY_IN", "LOTTERY"] = "PLAYOFFS"


class SeasonLeader(BaseModel):
    category: str  # points, rebounds, assists, steals, blocks, three_pointers, fg_pct, fg3_pct, per
    rank: int
    player_id: str
    player_name: str
    team: str
    stat_value: float
    display_value: str
    headshot_url: str = ""


class UpcomingGame(BaseModel):
    game_id: str
    game_date: str  # YYYY-MM-DD
    tipoff_label: str = ""
    home_team: str
    away_team: str
    home_team_name: str
    away_team_name: str
    broadcast: str = ""


class BriefingChapter(BaseModel):
    chapter_id: Literal["favorites", "top_game", "watchlist", "around_league"]
    title: str
    script: str
    sentences: list[str] = Field(default_factory=list)
    teams: list[str] = Field(default_factory=list)
    players: list[str] = Field(default_factory=list)
    start_sentence_index: int = 0


class UserProfile(BaseModel):
    favorite_teams: list[str] = Field(default_factory=lambda: ["BOS", "LAL", "DEN"])
    watchlist_players: list[str] = Field(
        default_factory=lambda: [
            "Luka Doncic",
            "Victor Wembanyama",
            "Nikola Jokic",
            "Jayson Tatum",
        ]
    )
    briefing_tone: Literal["express", "radio", "analytic"] = "radio"
    language: Literal["es", "en"] = "es"


class PlayByPlayEvent(BaseModel):
    game_id: str
    sequence: int
    period: int
    clock: str
    team: str
    player_name: str = ""
    description: str
    home_score: int
    away_score: int
    is_scoring_play: bool = False
    is_clutch: bool = False


class FourFactorsComparison(BaseModel):
    game_id: str
    team: str
    opponent: str
    team_score: int
    opponent_score: int
    team_efg_pct: float
    opp_efg_pct: float
    team_tov_pct: float
    opp_tov_pct: float
    team_orb_pct: float
    opp_orb_pct: float
    team_ftr: float
    opp_ftr: float
    decisive_factor: str


class StorylineItem(BaseModel):
    rank: int
    game_id: str
    matchup: str
    score_line: str
    excitement_index: float
    favorite_boost: bool
    tags: list[str] = Field(default_factory=list)
    top_performer: str
    one_liner: str


# ---------------------------------------------------------------------------
# Hybrid RAG Models
# ---------------------------------------------------------------------------


class CorpusDocument(BaseModel):
    doc_id: str
    doc_type: Literal["recap", "injury", "news"]
    game_date: str
    teams: list[str] = Field(default_factory=list)
    players: list[str] = Field(default_factory=list)
    title: str
    text: str
    source: str = "espn"


class RetrievalHit(BaseModel):
    doc_id: str
    doc_type: str
    title: str
    snippet: str
    teams: list[str] = Field(default_factory=list)
    players: list[str] = Field(default_factory=list)
    bm25_score: float = 0.0
    dense_score: float = 0.0
    rrf_score: float = 0.0


# ---------------------------------------------------------------------------
# Entity Resolution, Tools, Grounding & Voice Agent Models
# ---------------------------------------------------------------------------


class ResolvedEntities(BaseModel):
    teams: list[str] = Field(default_factory=list)
    players: list[str] = Field(default_factory=list)
    date_ref: str | None = None
    used_coreference: bool = False
    raw_matches: dict[str, str] = Field(default_factory=dict)


class ToolCallRecord(BaseModel):
    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    duration_ms: float = 0.0
    success: bool = True
    row_count: int = 0
    output: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None


class GroundingCheckResult(BaseModel):
    passed: bool
    checked_numbers: list[float] = Field(default_factory=list)
    unverified_numbers: list[float] = Field(default_factory=list)
    voice_style_issues: list[str] = Field(default_factory=list)
    summary: str = ""


class LatencyBreakdown(BaseModel):
    vad_ms: float = 0.0
    stt_ms: float = 0.0
    entity_resolve_ms: float = 0.0
    tools_ms: float = 0.0
    llm_ttft_ms: float = 0.0
    llm_total_ms: float = 0.0
    verifier_ms: float = 0.0
    tts_first_chunk_ms: float = 0.0
    ttfa_ms: float = 0.0
    total_ms: float = 0.0


class UnitEconomics(BaseModel):
    actual_cost_usd: float = 0.0
    projected_openai_1k_turns_usd: float = 0.0
    projected_elevenlabs_1k_turns_usd: float = 0.0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    tts_characters: int = 0


class TurnTrace(BaseModel):
    turn_id: str
    session_id: str
    timestamp_utc: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat()
    )
    user_text: str
    assistant_text: str
    spoken_sentences: list[str] = Field(default_factory=list)
    interrupted_at_sentence: int | None = None
    provider_llm: str = "mock"
    provider_stt: str = "mock"
    provider_tts: str = "mock"
    resolved_entities: ResolvedEntities = Field(default_factory=ResolvedEntities)
    tool_calls: list[ToolCallRecord] = Field(default_factory=list)
    grounding: GroundingCheckResult = Field(
        default_factory=lambda: GroundingCheckResult(passed=True)
    )
    latency: LatencyBreakdown = Field(default_factory=LatencyBreakdown)
    economics: UnitEconomics = Field(default_factory=UnitEconomics)
    abstained: bool = False


class TurnResponse(BaseModel):
    turn_id: str
    session_id: str
    answer: str
    spoken_sentences: list[str]
    citations: list[str] = Field(default_factory=list)
    abstained: bool = False
    audio_b64: str | None = None
    audio_mime: str | None = None
    trace: TurnTrace


class MorningBriefing(BaseModel):
    briefing_date: str
    language: Literal["es", "en"]
    favorite_teams: list[str]
    watchlist_players: list[str] = Field(default_factory=list)
    tone: Literal["express", "radio", "analytic"] = "radio"
    storylines: list[StorylineItem]
    chapters: list[BriefingChapter] = Field(default_factory=list)
    script: str
    sentences: list[str]
    generated_at_utc: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat()
    )
    audio_path: str | None = None
    grounding: GroundingCheckResult = Field(
        default_factory=lambda: GroundingCheckResult(passed=True)
    )


# ---------------------------------------------------------------------------
# Evaluation Models
# ---------------------------------------------------------------------------


class EvalCase(BaseModel):
    case_id: str
    category: Literal[
        "slate_recap",
        "box_score",
        "advanced_analytics",
        "clutch_pbp",
        "rag_injury_news",
        "multi_turn_coref",
        "abstention_trap",
    ]
    turns: list[str]
    expected_tools: list[str] = Field(default_factory=list)
    expected_entities: list[str] = Field(default_factory=list)
    expected_numbers: list[float] = Field(default_factory=list)
    expected_substrings: list[str] = Field(default_factory=list)
    should_abstain: bool = False
    max_spoken_words: int = 120


class EvalCaseResult(BaseModel):
    case_id: str
    category: str
    tool_accuracy: float
    entity_accuracy: float
    numeric_accuracy: float
    grounding_passed: bool
    abstention_correct: bool
    voice_style_ok: bool
    ttfa_ms: float
    total_ms: float
    answer: str
    tools_called: list[str] = Field(default_factory=list)


class EvalSuiteSummary(BaseModel):
    variant_name: str
    total_cases: int
    tool_selection_accuracy: float
    entity_resolution_accuracy: float
    numeric_grounding_accuracy: float
    grounding_pass_rate: float
    abstention_f1: float
    voice_compliance_rate: float
    p50_ttfa_ms: float
    p95_ttfa_ms: float
    p50_total_ms: float
    cases: list[EvalCaseResult] = Field(default_factory=list)
