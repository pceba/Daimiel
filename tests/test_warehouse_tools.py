"""Unit and integration tests for DuckDB NBAWarehouse and NBAToolbox."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path
from typing import Any

import pytest

from nba_voice_agent.retrieval import HybridRetriever
from nba_voice_agent.tools import NBAToolbox
from nba_voice_agent.warehouse import (
    NBAWarehouse,
    compute_efg_pct,
    compute_excitement_index,
    compute_game_score,
    compute_ts_pct,
    normalize_team_code,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DB_PATH = PROJECT_ROOT / "data" / "eval_snapshot.duckdb"
CORPUS_PATH = PROJECT_ROOT / "data" / "eval_corpus.jsonl"


@pytest.fixture(scope="module")
def warehouse() -> Generator[NBAWarehouse, None, None]:
    with NBAWarehouse(DB_PATH, read_only=True) as wh:
        yield wh


@pytest.fixture(scope="module")
def toolbox(warehouse: NBAWarehouse) -> NBAToolbox:
    retriever = HybridRetriever.from_jsonl(CORPUS_PATH)
    return NBAToolbox(warehouse=warehouse, retriever=retriever)


# ---------------------------------------------------------------------------
# NBAWarehouse Analytics Tests
# ---------------------------------------------------------------------------


def test_latest_game_date_and_five_flagship_games(warehouse: NBAWarehouse) -> None:
    assert warehouse.get_latest_game_date() == "2026-12-23"

    slate = warehouse.get_nightly_slate()
    assert len(slate) == 5

    # Ordered descending by excitement_index
    indices = [g.excitement_index for g in slate]
    assert indices == sorted(indices, reverse=True)

    # Top game is BOS 124 - NYK 121 in overtime
    top_game = slate[0]
    assert top_game.game_id == "20261223_BOS_NYK"
    assert top_game.home_team == "BOS"
    assert top_game.away_team == "NYK"
    assert top_game.home_score == 124
    assert top_game.away_score == 121
    assert top_game.overtime_periods == 1
    assert top_game.winner == "BOS"


def test_four_factors_calculations_and_box_score(warehouse: NBAWarehouse) -> None:
    box = warehouse.get_game_box_score(team="BOS")
    assert box["found"] is True
    assert box["game"]["game_id"] == "20261223_BOS_NYK"
    assert len(box["home_players"]) > 0
    assert len(box["away_players"]) > 0
    assert set(box["top_performers"].keys()) == {"BOS", "NYK"}

    ff = box["four_factors"]
    assert ff is not None
    assert ff["team"] == "BOS"
    assert ff["opponent"] == "NYK"
    assert ff["team_score"] == 124
    assert ff["opponent_score"] == 121
    assert 50.0 <= ff["team_efg_pct"] <= 70.0
    assert 5.0 <= ff["team_tov_pct"] <= 20.0
    assert 10.0 <= ff["team_orb_pct"] <= 45.0
    assert 0.10 <= ff["team_ftr"] <= 0.50
    assert "edge in" in ff["decisive_factor"]


def test_stat_formula_helpers() -> None:
    assert compute_ts_pct(31, 19, 8) == pytest.approx(68.8, abs=0.2)
    assert compute_efg_pct(12, 4, 22) == pytest.approx(63.6, abs=0.1)
    assert compute_game_score(31, 12, 19, 5, 6, 3, 11, 1, 11, 1, 2) > 25.0
    assert compute_excitement_index(margin=3, overtime_periods=1, lead_changes=14) > 70.0
    assert normalize_team_code("Celtics") == "BOS"
    assert normalize_team_code("76ers") == "PHI"


def test_jokic_rolling_5_game_window_and_delta(warehouse: NBAWarehouse) -> None:
    form = warehouse.get_player_recent_form("Nikola Jokic", last_n=5)
    assert form["found"] is True
    assert form["player_name"] == "Nikola Jokic"
    assert form["team"] == "DEN"
    assert form["games_sampled"] == 5

    latest = form["latest_game"]
    assert latest["points"] == 31
    assert latest["rebounds"] == 14
    assert latest["assists"] == 11
    assert latest["ts_pct"] == pytest.approx(68.4, abs=0.1)

    # Rolling averages must match DuckDB v_player_rolling_5 view
    roll = form["rolling_averages"]
    view = form["rolling_5_view"]
    assert roll["points"] == pytest.approx(view["points"], abs=0.05)
    assert roll["rebounds"] == pytest.approx(view["rebounds"], abs=0.05)
    assert roll["assists"] == pytest.approx(view["assists"], abs=0.05)
    assert roll["ts_pct"] == pytest.approx(view["ts_pct"], abs=0.05)

    # Latest game (31 PTS) above 5-game baseline (28.4 PTS) -> positive delta & hot trend
    trend = form["trend"]
    assert trend["latest_points_delta"] == pytest.approx(2.6, abs=0.1)
    assert trend["points_zscore"] > 0.75
    assert trend["status"] == "hot"


def test_compare_players_and_missing_player(warehouse: NBAWarehouse) -> None:
    cmp = warehouse.compare_players("Nikola Jokic", "Jayson Tatum", last_n=5)
    assert cmp["found"] is True
    assert cmp["player_a"]["player_name"] == "Nikola Jokic"
    assert cmp["player_b"]["player_name"] == "Jayson Tatum"

    deltas = cmp["rolling_deltas_a_minus_b"]
    expected_pts_delta = round(
        cmp["player_a"]["rolling_averages"]["points"]
        - cmp["player_b"]["rolling_averages"]["points"],
        1,
    )
    assert deltas["points"] == pytest.approx(expected_pts_delta, abs=0.05)
    assert set(cmp["category_leaders"].keys()) == {
        "points",
        "rebounds",
        "assists",
        "ts_pct",
        "fg3_pct",
        "game_score",
    }
    assert cmp["overall_edge"] in {"Nikola Jokic", "Jayson Tatum", "TIE"}

    missing = warehouse.compare_players("Nikola Jokic", "Michael Jordan")
    assert missing["found"] is False


@pytest.mark.parametrize(
    ("team", "expected_run_team", "expected_label"),
    [
        ("BOS", "BOS", "11-2"),
        ("OKC", "OKC", "10-2"),
        ("DEN", "DEN", "10-3"),
        ("DAL", "DAL", "9-2"),
        ("MIL", "MIL", "8-2"),
    ],
)
def test_clutch_decisive_run_detection(
    warehouse: NBAWarehouse,
    team: str,
    expected_run_team: str,
    expected_label: str,
) -> None:
    pbp = warehouse.get_clutch_play_by_play(team=team)
    assert pbp["found"] is True
    assert pbp["clutch_play_count"] > 0
    assert len(pbp["plays"]) == pbp["clutch_play_count"]

    run = pbp["decisive_run"]
    assert run is not None
    assert run["team"] == expected_run_team
    assert run["run_label"] == expected_label
    assert run["net_margin"] > 0
    assert len(run["key_players"]) > 0


def test_storyline_ranking_and_favorite_team_boost(warehouse: NBAWarehouse) -> None:
    default_storylines = warehouse.rank_storylines()
    assert len(default_storylines) == 5
    assert [s.rank for s in default_storylines] == [1, 2, 3, 4, 5]
    assert default_storylines[0].matchup == "NYK @ BOS"
    assert "OT" in default_storylines[0].tags
    assert default_storylines[-1].matchup == "PHI @ MIL"
    assert "UPSET" in default_storylines[-1].tags
    assert any("TRIPLE_DOUBLE" in s.tags for s in default_storylines)

    # Favorite-team boost elevates MIL game from #5 to #2 (+12.0 boost)
    boosted = warehouse.rank_storylines(favorite_teams=["MIL"])
    mil_item = next(s for s in boosted if "MIL" in s.matchup)
    assert mil_item.favorite_boost is True
    assert "FAVORITE_TEAM" in mil_item.tags
    assert mil_item.rank < 5


def test_active_roster_names_count(warehouse: NBAWarehouse) -> None:
    roster = warehouse.get_active_roster_names()
    assert len(roster) >= 50
    assert len(roster) == len(set(roster))
    assert "Nikola Jokic" in roster
    assert "Jayson Tatum" in roster
    assert "Victor Wembanyama" in roster


def test_standings_east_and_west(warehouse: NBAWarehouse) -> None:
    east = warehouse.get_standings("East")
    west = warehouse.get_standings("West")
    all_teams = warehouse.get_standings()

    assert len(east) >= 5
    assert len(west) >= 5
    assert len(all_teams) == len(east) + len(west)
    assert all(t.conference == "East" for t in east)
    assert all(t.conference == "West" for t in west)
    assert [t.conf_rank for t in east] == sorted(t.conf_rank for t in east)
    assert [t.conf_rank for t in west] == sorted(t.conf_rank for t in west)


def test_team_analytics_lookup(warehouse: NBAWarehouse) -> None:
    bos = warehouse.get_team_analytics("Celtics")
    assert bos is not None
    assert bos.team == "BOS"
    assert bos.net_rtg == pytest.approx(bos.ortg - bos.drtg, abs=0.2)
    assert warehouse.get_team_analytics("ZZZ") is None


# ---------------------------------------------------------------------------
# NBAToolbox Schema & Dispatcher Tests
# ---------------------------------------------------------------------------


def test_openai_tool_schemas_with_and_without_rag(toolbox: NBAToolbox) -> None:
    all_schemas = toolbox.get_openai_tool_schemas(include_rag=True)
    no_rag_schemas = toolbox.get_openai_tool_schemas(include_rag=False)

    assert len(all_schemas) == 11
    assert len(no_rag_schemas) == 10

    names = [s["function"]["name"] for s in all_schemas]
    assert len(names) == len(set(names))
    assert "search_nba_context" in names
    assert "search_nba_context" not in [s["function"]["name"] for s in no_rag_schemas]

    for schema in all_schemas:
        assert schema["type"] == "function"
        fn = schema["function"]
        assert fn["description"]
        assert fn["parameters"]["type"] == "object"
        assert isinstance(fn["parameters"]["properties"], dict)
        assert isinstance(fn["parameters"]["required"], list)


@pytest.mark.parametrize(
    ("tool_name", "arguments"),
    [
        ("get_nightly_slate", {}),
        ("get_game_box_score", {"team": "BOS"}),
        ("get_player_recent_form", {"player_name": "Nikola Jokic", "last_n": 5}),
        ("get_team_analytics", {"team": "BOS"}),
        ("compare_players", {"player_a": "Nikola Jokic", "player_b": "Jayson Tatum"}),
        ("get_clutch_play_by_play", {"team": "OKC"}),
        ("rank_storylines", {"favorite_teams": ["BOS"], "top_k": 5}),
        ("get_standings", {"conference": "East"}),
        ("get_season_leaders", {"category": "points", "top_k": 5}),
        ("get_upcoming_schedule", {"days_ahead": 3}),
        ("search_nba_context", {"query": "Joel Embiid knee injury", "top_k": 3}),
    ],
)
def test_toolbox_execute_all_nine_tools(
    toolbox: NBAToolbox, tool_name: str, arguments: dict[str, Any]
) -> None:
    record = toolbox.execute(tool_name, arguments)
    assert record.tool_name == tool_name
    assert record.success is True
    assert record.error is None
    assert record.row_count > 0
    assert record.duration_ms >= 0.0
    assert isinstance(record.output, dict) and len(record.output) > 0


def test_toolbox_unknown_tool_and_missing_required_args(toolbox: NBAToolbox) -> None:
    unknown = toolbox.execute("get_fantasy_projections", {"player": "Jokic"})
    assert unknown.success is False
    assert unknown.row_count == 0
    assert unknown.error is not None and "Unknown tool" in unknown.error

    missing_arg = toolbox.execute("get_player_recent_form", {})
    assert missing_arg.success is False
    assert missing_arg.row_count == 0
    assert missing_arg.error is not None


@pytest.mark.parametrize("raw_date", ["last_night", "anoche", "yesterday", "20261223"])
def test_toolbox_relative_and_compact_date_normalization(
    toolbox: NBAToolbox, raw_date: str
) -> None:
    rec = toolbox.execute("get_nightly_slate", {"game_date": raw_date})
    assert rec.success is True
    assert rec.row_count == 5
    assert rec.output["game_date"] == "2026-12-23"
    if raw_date == "20261223":
        assert rec.arguments["game_date"] == "2026-12-23"
    else:
        assert "game_date" not in rec.arguments
