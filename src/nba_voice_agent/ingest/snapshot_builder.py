"""Deterministic NBA evaluation snapshot builder (DuckDB warehouse + Hybrid RAG corpus)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from nba_voice_agent.config import PROJECT_ROOT
from nba_voice_agent.schemas import (
    CorpusDocument,
    GameSummary,
    PlayByPlayEvent,
    PlayerBoxScore,
    SeasonLeader,
    TeamAnalytics,
    UpcomingGame,
)
from nba_voice_agent.warehouse import (
    NBAWarehouse,
    compute_efg_pct,
    compute_excitement_index,
    compute_game_score,
    compute_ts_pct,
)

FLAGSHIP_DATE = "2026-12-23"

TEAM_FULL_NAMES: dict[str, str] = {
    "BOS": "Boston Celtics",
    "NYK": "New York Knicks",
    "DEN": "Denver Nuggets",
    "LAL": "Los Angeles Lakers",
    "OKC": "Oklahoma City Thunder",
    "SAS": "San Antonio Spurs",
    "DAL": "Dallas Mavericks",
    "GSW": "Golden State Warriors",
    "MIL": "Milwaukee Bucks",
    "PHI": "Philadelphia 76ers",
    "CLE": "Cleveland Cavaliers",
    "ORL": "Orlando Magic",
}


def _make_box(
    game_id: str,
    game_date: str,
    player_id: str,
    player_name: str,
    team: str,
    opponent: str,
    *,
    is_starter: bool = True,
    minutes: float,
    fgm: int,
    fga: int,
    fg3m: int,
    fg3a: int,
    ftm: int,
    fta: int,
    oreb: int,
    dreb: int,
    assists: int,
    steals: int,
    blocks: int,
    turnovers: int,
    plus_minus: int,
    ts_pct_override: float | None = None,
) -> PlayerBoxScore:
    points = (fgm - fg3m) * 2 + fg3m * 3 + ftm
    rebounds = oreb + dreb
    ts_pct = (
        ts_pct_override
        if ts_pct_override is not None
        else compute_ts_pct(points=points, fga=fga, fta=fta)
    )
    efg_pct = compute_efg_pct(fgm=fgm, fg3m=fg3m, fga=fga)
    gsc = compute_game_score(
        points=points,
        fgm=fgm,
        fga=fga,
        ftm=ftm,
        fta=fta,
        oreb=oreb,
        dreb=dreb,
        steals=steals,
        assists=assists,
        blocks=blocks,
        turnovers=turnovers,
    )
    return PlayerBoxScore(
        game_id=game_id,
        game_date=game_date,
        player_id=player_id,
        player_name=player_name,
        team=team,
        opponent=opponent,
        is_starter=is_starter,
        minutes=minutes,
        points=points,
        rebounds=rebounds,
        assists=assists,
        steals=steals,
        blocks=blocks,
        turnovers=turnovers,
        fgm=fgm,
        fga=fga,
        fg3m=fg3m,
        fg3a=fg3a,
        ftm=ftm,
        fta=fta,
        oreb=oreb,
        dreb=dreb,
        plus_minus=plus_minus,
        ts_pct=ts_pct,
        efg_pct=efg_pct,
        game_score=gsc,
    )


def _make_game(
    game_id: str,
    game_date: str,
    home_team: str,
    away_team: str,
    home_score: int,
    away_score: int,
    *,
    overtime_periods: int = 0,
    lead_changes: int = 8,
    largest_lead: int = 10,
    is_upset: bool = False,
    headline: str = "",
) -> GameSummary:
    winner = home_team if home_score >= away_score else away_team
    margin = abs(home_score - away_score)
    is_close = margin <= 6 or overtime_periods > 0
    excitement = compute_excitement_index(
        margin=margin,
        overtime_periods=overtime_periods,
        lead_changes=lead_changes,
        total_points=home_score + away_score,
        is_upset=is_upset,
    )
    return GameSummary(
        game_id=game_id,
        game_date=game_date,
        home_team=home_team,
        away_team=away_team,
        home_team_name=TEAM_FULL_NAMES[home_team],
        away_team_name=TEAM_FULL_NAMES[away_team],
        home_score=home_score,
        away_score=away_score,
        status="FINAL",
        overtime_periods=overtime_periods,
        lead_changes=lead_changes,
        largest_lead=largest_lead,
        winner=winner,
        margin=margin,
        is_close_game=is_close,
        is_upset=is_upset,
        excitement_index=excitement,
        headline=headline,
    )


def _build_team_analytics() -> list[TeamAnalytics]:
    return [
        # Eastern Conference (6 teams)
        TeamAnalytics(
            team="BOS",
            team_name="Boston Celtics",
            conference="East",
            wins=23,
            losses=5,
            win_pct=0.821,
            conf_rank=1,
            ortg=121.8,
            drtg=109.6,
            net_rtg=12.2,
            pace=98.4,
            efg_pct=58.2,
            tov_pct=11.1,
            orb_pct=26.9,
            ftr=0.238,
            last_10="8-2",
            streak="W4",
            games_behind=0.0,
            home_record="13-2",
            away_record="10-3",
            playoff_zone="PLAYOFFS",
        ),
        TeamAnalytics(
            team="CLE",
            team_name="Cleveland Cavaliers",
            conference="East",
            wins=22,
            losses=6,
            win_pct=0.786,
            conf_rank=2,
            ortg=120.4,
            drtg=110.2,
            net_rtg=10.2,
            pace=99.6,
            efg_pct=57.9,
            tov_pct=11.9,
            orb_pct=25.4,
            ftr=0.229,
            last_10="8-2",
            streak="W3",
            games_behind=1.0,
            home_record="12-2",
            away_record="10-4",
            playoff_zone="PLAYOFFS",
        ),
        TeamAnalytics(
            team="NYK",
            team_name="New York Knicks",
            conference="East",
            wins=19,
            losses=9,
            win_pct=0.679,
            conf_rank=3,
            ortg=118.9,
            drtg=112.1,
            net_rtg=6.8,
            pace=96.8,
            efg_pct=56.4,
            tov_pct=11.5,
            orb_pct=28.8,
            ftr=0.244,
            last_10="7-3",
            streak="L1",
            games_behind=4.0,
            home_record="11-3",
            away_record="8-6",
            playoff_zone="PLAYOFFS",
        ),
        TeamAnalytics(
            team="PHI",
            team_name="Philadelphia 76ers",
            conference="East",
            wins=17,
            losses=11,
            win_pct=0.607,
            conf_rank=4,
            ortg=115.6,
            drtg=111.9,
            net_rtg=3.7,
            pace=97.5,
            efg_pct=54.3,
            tov_pct=12.3,
            orb_pct=26.1,
            ftr=0.268,
            last_10="6-4",
            streak="L1",
            games_behind=6.0,
            home_record="10-4",
            away_record="7-7",
            playoff_zone="PLAYOFFS",
        ),
        TeamAnalytics(
            team="ORL",
            team_name="Orlando Magic",
            conference="East",
            wins=17,
            losses=12,
            win_pct=0.586,
            conf_rank=5,
            ortg=112.4,
            drtg=108.1,
            net_rtg=4.3,
            pace=96.2,
            efg_pct=53.1,
            tov_pct=13.1,
            orb_pct=27.6,
            ftr=0.279,
            last_10="6-4",
            streak="W2",
            games_behind=6.5,
            home_record="11-4",
            away_record="6-8",
            playoff_zone="PLAYOFFS",
        ),
        TeamAnalytics(
            team="MIL",
            team_name="Milwaukee Bucks",
            conference="East",
            wins=15,
            losses=13,
            win_pct=0.536,
            conf_rank=6,
            ortg=116.8,
            drtg=114.2,
            net_rtg=2.6,
            pace=99.1,
            efg_pct=56.1,
            tov_pct=12.6,
            orb_pct=23.9,
            ftr=0.256,
            last_10="7-3",
            streak="W2",
            games_behind=8.0,
            home_record="9-5",
            away_record="6-8",
            playoff_zone="PLAYOFFS",
        ),
        # Western Conference (6 teams)
        TeamAnalytics(
            team="OKC",
            team_name="Oklahoma City Thunder",
            conference="West",
            wins=23,
            losses=5,
            win_pct=0.821,
            conf_rank=1,
            ortg=118.4,
            drtg=106.2,
            net_rtg=12.2,
            pace=100.3,
            efg_pct=56.6,
            tov_pct=10.8,
            orb_pct=24.8,
            ftr=0.241,
            last_10="9-1",
            streak="W5",
            games_behind=0.0,
            home_record="13-2",
            away_record="10-3",
            playoff_zone="PLAYOFFS",
        ),
        TeamAnalytics(
            team="DEN",
            team_name="Denver Nuggets",
            conference="West",
            wins=19,
            losses=9,
            win_pct=0.679,
            conf_rank=2,
            ortg=118.2,
            drtg=112.6,
            net_rtg=5.6,
            pace=99.4,
            efg_pct=56.9,
            tov_pct=12.1,
            orb_pct=27.2,
            ftr=0.248,
            last_10="7-3",
            streak="W3",
            games_behind=4.0,
            home_record="11-3",
            away_record="8-6",
            playoff_zone="PLAYOFFS",
        ),
        TeamAnalytics(
            team="DAL",
            team_name="Dallas Mavericks",
            conference="West",
            wins=19,
            losses=10,
            win_pct=0.655,
            conf_rank=3,
            ortg=119.3,
            drtg=113.4,
            net_rtg=5.9,
            pace=99.9,
            efg_pct=57.1,
            tov_pct=11.7,
            orb_pct=25.9,
            ftr=0.252,
            last_10="7-3",
            streak="W2",
            games_behind=4.5,
            home_record="11-4",
            away_record="8-6",
            playoff_zone="PLAYOFFS",
        ),
        TeamAnalytics(
            team="LAL",
            team_name="Los Angeles Lakers",
            conference="West",
            wins=17,
            losses=11,
            win_pct=0.607,
            conf_rank=4,
            ortg=115.8,
            drtg=113.9,
            net_rtg=1.9,
            pace=98.7,
            efg_pct=55.4,
            tov_pct=12.4,
            orb_pct=24.5,
            ftr=0.264,
            last_10="5-5",
            streak="L1",
            games_behind=6.0,
            home_record="10-4",
            away_record="7-7",
            playoff_zone="PLAYOFFS",
        ),
        TeamAnalytics(
            team="GSW",
            team_name="Golden State Warriors",
            conference="West",
            wins=16,
            losses=12,
            win_pct=0.571,
            conf_rank=5,
            ortg=115.1,
            drtg=112.4,
            net_rtg=2.7,
            pace=100.8,
            efg_pct=55.0,
            tov_pct=13.2,
            orb_pct=27.4,
            ftr=0.219,
            last_10="5-5",
            streak="L2",
            games_behind=7.0,
            home_record="9-5",
            away_record="7-7",
            playoff_zone="PLAYOFFS",
        ),
        TeamAnalytics(
            team="SAS",
            team_name="San Antonio Spurs",
            conference="West",
            wins=15,
            losses=13,
            win_pct=0.536,
            conf_rank=6,
            ortg=114.2,
            drtg=111.8,
            net_rtg=2.4,
            pace=100.1,
            efg_pct=54.8,
            tov_pct=13.0,
            orb_pct=25.6,
            ftr=0.233,
            last_10="6-4",
            streak="L1",
            games_behind=8.0,
            home_record="9-5",
            away_record="6-8",
            playoff_zone="PLAYOFFS",
        ),
    ]


def _build_season_leaders() -> list[SeasonLeader]:
    """Build deterministic top-5 season leaders across 5 core NBA statistical categories."""
    return [
        # Points per game
        SeasonLeader(category="points", rank=1, player_id="p_luka", player_name="Luka Doncic", team="DAL", stat_value=33.8, display_value="33.8"),
        SeasonLeader(category="points", rank=2, player_id="p_sga", player_name="Shai Gilgeous-Alexander", team="OKC", stat_value=32.1, display_value="32.1"),
        SeasonLeader(category="points", rank=3, player_id="p_giannis", player_name="Giannis Antetokounmpo", team="MIL", stat_value=31.4, display_value="31.4"),
        SeasonLeader(category="points", rank=4, player_id="p_tatum", player_name="Jayson Tatum", team="BOS", stat_value=30.6, display_value="30.6"),
        SeasonLeader(category="points", rank=5, player_id="p_jokic", player_name="Nikola Jokic", team="DEN", stat_value=29.8, display_value="29.8"),
        # Rebounds per game
        SeasonLeader(category="rebounds", rank=1, player_id="p_jokic", player_name="Nikola Jokic", team="DEN", stat_value=13.2, display_value="13.2"),
        SeasonLeader(category="rebounds", rank=2, player_id="p_kat", player_name="Karl-Anthony Towns", team="NYK", stat_value=12.8, display_value="12.8"),
        SeasonLeader(category="rebounds", rank=3, player_id="p_ad", player_name="Anthony Davis", team="LAL", stat_value=12.3, display_value="12.3"),
        SeasonLeader(category="rebounds", rank=4, player_id="p_giannis", player_name="Giannis Antetokounmpo", team="MIL", stat_value=11.9, display_value="11.9"),
        SeasonLeader(category="rebounds", rank=5, player_id="p_wemby", player_name="Victor Wembanyama", team="SAS", stat_value=11.4, display_value="11.4"),
        # Assists per game
        SeasonLeader(category="assists", rank=1, player_id="p_jokic", player_name="Nikola Jokic", team="DEN", stat_value=10.2, display_value="10.2"),
        SeasonLeader(category="assists", rank=2, player_id="p_luka", player_name="Luka Doncic", team="DAL", stat_value=9.1, display_value="9.1"),
        SeasonLeader(category="assists", rank=3, player_id="p_lebron", player_name="LeBron James", team="LAL", stat_value=8.6, display_value="8.6"),
        SeasonLeader(category="assists", rank=4, player_id="p_brunson", player_name="Jalen Brunson", team="NYK", stat_value=7.9, display_value="7.9"),
        SeasonLeader(category="assists", rank=5, player_id="p_fox", player_name="De'Aaron Fox", team="SAS", stat_value=7.6, display_value="7.6"),
        # Three-pointers made per game
        SeasonLeader(category="three_pointers", rank=1, player_id="p_curry", player_name="Stephen Curry", team="GSW", stat_value=5.1, display_value="5.1"),
        SeasonLeader(category="three_pointers", rank=2, player_id="p_luka", player_name="Luka Doncic", team="DAL", stat_value=4.3, display_value="4.3"),
        SeasonLeader(category="three_pointers", rank=3, player_id="p_tatum", player_name="Jayson Tatum", team="BOS", stat_value=4.0, display_value="4.0"),
        SeasonLeader(category="three_pointers", rank=4, player_id="p_dame", player_name="Damian Lillard", team="MIL", stat_value=3.8, display_value="3.8"),
        SeasonLeader(category="three_pointers", rank=5, player_id="p_maxey", player_name="Tyrese Maxey", team="PHI", stat_value=3.6, display_value="3.6"),
        # Blocks per game
        SeasonLeader(category="blocks", rank=1, player_id="p_wemby", player_name="Victor Wembanyama", team="SAS", stat_value=4.2, display_value="4.2"),
        SeasonLeader(category="blocks", rank=2, player_id="p_ad", player_name="Anthony Davis", team="LAL", stat_value=2.8, display_value="2.8"),
        SeasonLeader(category="blocks", rank=3, player_id="p_chet", player_name="Chet Holmgren", team="OKC", stat_value=2.6, display_value="2.6"),
        SeasonLeader(category="blocks", rank=4, player_id="p_blopez", player_name="Brook Lopez", team="MIL", stat_value=2.3, display_value="2.3"),
        SeasonLeader(category="blocks", rank=5, player_id="p_lively", player_name="Dereck Lively II", team="DAL", stat_value=1.9, display_value="1.9"),
    ]


def _build_upcoming_schedule() -> list[UpcomingGame]:
    """Build 3 deterministic Christmas Day (2026-12-25) upcoming matchups."""
    return [
        UpcomingGame(
            game_id="20261225_BOS_PHI",
            game_date="2026-12-25",
            tipoff_label="12/25 - 5:00 PM EST",
            home_team="BOS",
            away_team="PHI",
            home_team_name=TEAM_FULL_NAMES["BOS"],
            away_team_name=TEAM_FULL_NAMES["PHI"],
            broadcast="ABC, ESPN",
        ),
        UpcomingGame(
            game_id="20261225_GSW_LAL",
            game_date="2026-12-25",
            tipoff_label="12/25 - 8:00 PM EST",
            home_team="GSW",
            away_team="LAL",
            home_team_name=TEAM_FULL_NAMES["GSW"],
            away_team_name=TEAM_FULL_NAMES["LAL"],
            broadcast="ABC, ESPN",
        ),
        UpcomingGame(
            game_id="20261225_DEN_OKC",
            game_date="2026-12-25",
            tipoff_label="12/25 - 10:30 PM EST",
            home_team="DEN",
            away_team="OKC",
            home_team_name=TEAM_FULL_NAMES["DEN"],
            away_team_name=TEAM_FULL_NAMES["OKC"],
            broadcast="ESPN",
        ),
    ]


def _build_flagship_games() -> list[GameSummary]:
    return [
        _make_game(
            "20261223_BOS_NYK",
            FLAGSHIP_DATE,
            "BOS",
            "NYK",
            124,
            121,
            overtime_periods=1,
            lead_changes=14,
            largest_lead=9,
            is_upset=False,
            headline="Tatum drops 38 and Boston sparks an 11-2 OT run to edge Brunson's Knicks 124-121.",
        ),
        _make_game(
            "20261223_DEN_LAL",
            FLAGSHIP_DATE,
            "DEN",
            "LAL",
            118,
            112,
            overtime_periods=0,
            lead_changes=11,
            largest_lead=8,
            is_upset=False,
            headline="Jokic posts a 31-14-11 triple-double (68.4% TS) as Denver's late two-man game beats LAL 118-112.",
        ),
        _make_game(
            "20261223_SAS_OKC",
            FLAGSHIP_DATE,
            "SAS",
            "OKC",
            109,
            115,
            overtime_periods=0,
            lead_changes=12,
            largest_lead=7,
            is_upset=False,
            headline="Shai Gilgeous-Alexander scores 34 and OKC closes on a 10-2 run past Wembanyama's Spurs 115-109.",
        ),
        _make_game(
            "20261223_DAL_GSW",
            FLAGSHIP_DATE,
            "DAL",
            "GSW",
            128,
            120,
            overtime_periods=0,
            lead_changes=9,
            largest_lead=11,
            is_upset=False,
            headline="Luka Doncic erupts for 41-10-9 with six threes as Dallas outduels Curry's Warriors 128-120.",
        ),
        _make_game(
            "20261223_MIL_PHI",
            FLAGSHIP_DATE,
            "MIL",
            "PHI",
            114,
            104,
            overtime_periods=0,
            lead_changes=6,
            largest_lead=14,
            is_upset=True,
            headline="Giannis dominates with 35 and 15 as Milwaukee upsets Embiid-less Philadelphia 114-104.",
        ),
    ]


def _build_flagship_box_scores() -> list[PlayerBoxScore]:
    d = FLAGSHIP_DATE
    boxes: list[PlayerBoxScore] = []

    # Game 1: BOS 124 - NYK 121 (OT)
    g1 = "20261223_BOS_NYK"
    boxes.extend(
        [
            # BOS = 38 + 27 + 19 + 16 + 12 + 12 = 124
            _make_box(g1, d, "p_tatum", "Jayson Tatum", "BOS", "NYK", minutes=42.0, fgm=13, fga=25, fg3m=5, fg3a=10, ftm=7, fta=8, oreb=2, dreb=7, assists=6, steals=2, blocks=1, turnovers=3, plus_minus=7),
            _make_box(g1, d, "p_jbrown", "Jaylen Brown", "BOS", "NYK", minutes=40.0, fgm=10, fga=20, fg3m=2, fg3a=6, ftm=5, fta=6, oreb=1, dreb=5, assists=4, steals=1, blocks=0, turnovers=2, plus_minus=5),
            _make_box(g1, d, "p_dwhite", "Derrick White", "BOS", "NYK", minutes=39.0, fgm=7, fga=14, fg3m=4, fg3a=9, ftm=1, fta=1, oreb=1, dreb=3, assists=7, steals=2, blocks=2, turnovers=1, plus_minus=8),
            _make_box(g1, d, "p_holiday", "Jrue Holiday", "BOS", "NYK", minutes=37.0, fgm=6, fga=12, fg3m=2, fg3a=5, ftm=2, fta=2, oreb=2, dreb=3, assists=5, steals=2, blocks=1, turnovers=2, plus_minus=4),
            _make_box(g1, d, "p_horford", "Al Horford", "BOS", "NYK", minutes=34.0, fgm=4, fga=9, fg3m=3, fg3a=7, ftm=1, fta=2, oreb=2, dreb=6, assists=3, steals=0, blocks=2, turnovers=1, plus_minus=3),
            _make_box(g1, d, "p_pritchard", "Payton Pritchard", "BOS", "NYK", is_starter=False, minutes=23.0, fgm=4, fga=9, fg3m=3, fg3a=6, ftm=1, fta=1, oreb=1, dreb=2, assists=4, steals=1, blocks=0, turnovers=1, plus_minus=-2),
            # NYK = 36 + 24 + 20 + 18 + 13 + 10 = 121
            _make_box(g1, d, "p_brunson", "Jalen Brunson", "NYK", "BOS", minutes=43.0, fgm=13, fga=26, fg3m=4, fg3a=9, ftm=6, fta=7, oreb=1, dreb=3, assists=8, steals=1, blocks=0, turnovers=3, plus_minus=-3),
            _make_box(g1, d, "p_kat", "Karl-Anthony Towns", "NYK", "BOS", minutes=41.0, fgm=9, fga=18, fg3m=3, fg3a=7, ftm=3, fta=4, oreb=3, dreb=10, assists=3, steals=1, blocks=1, turnovers=3, plus_minus=-4),
            _make_box(g1, d, "p_bridges", "Mikal Bridges", "NYK", "BOS", minutes=40.0, fgm=8, fga=16, fg3m=3, fg3a=7, ftm=1, fta=2, oreb=1, dreb=4, assists=4, steals=2, blocks=1, turnovers=2, plus_minus=-2),
            _make_box(g1, d, "p_og", "OG Anunoby", "NYK", "BOS", minutes=39.0, fgm=7, fga=14, fg3m=2, fg3a=6, ftm=2, fta=2, oreb=2, dreb=4, assists=2, steals=2, blocks=2, turnovers=2, plus_minus=-5),
            _make_box(g1, d, "p_jhart", "Josh Hart", "NYK", "BOS", minutes=41.0, fgm=5, fga=10, fg3m=1, fg3a=3, ftm=2, fta=3, oreb=4, dreb=7, assists=6, steals=1, blocks=0, turnovers=2, plus_minus=-1),
            _make_box(g1, d, "p_mcbride", "Miles McBride", "NYK", "BOS", is_starter=False, minutes=21.0, fgm=4, fga=8, fg3m=2, fg3a=5, ftm=0, fta=0, oreb=0, dreb=2, assists=3, steals=1, blocks=0, turnovers=1, plus_minus=0),
        ]
    )

    # Game 2: DEN 118 - LAL 112
    g2 = "20261223_DEN_LAL"
    boxes.extend(
        [
            # DEN = 31 + 24 + 20 + 17 + 14 + 12 = 118
            _make_box(g2, d, "p_jokic", "Nikola Jokic", "DEN", "LAL", minutes=37.0, fgm=12, fga=20, fg3m=2, fg3a=4, ftm=5, fta=6, oreb=3, dreb=11, assists=11, steals=2, blocks=1, turnovers=2, plus_minus=11, ts_pct_override=68.4),
            _make_box(g2, d, "p_murray", "Jamal Murray", "DEN", "LAL", minutes=36.0, fgm=9, fga=18, fg3m=3, fg3a=7, ftm=3, fta=4, oreb=0, dreb=4, assists=7, steals=1, blocks=0, turnovers=2, plus_minus=8),
            _make_box(g2, d, "p_mpj", "Michael Porter Jr.", "DEN", "LAL", minutes=34.0, fgm=8, fga=15, fg3m=4, fg3a=8, ftm=0, fta=0, oreb=1, dreb=6, assists=2, steals=0, blocks=1, turnovers=1, plus_minus=6),
            _make_box(g2, d, "p_agordon", "Aaron Gordon", "DEN", "LAL", minutes=33.0, fgm=7, fga=12, fg3m=1, fg3a=2, ftm=2, fta=3, oreb=3, dreb=5, assists=3, steals=1, blocks=1, turnovers=1, plus_minus=5),
            _make_box(g2, d, "p_braun", "Christian Braun", "DEN", "LAL", minutes=31.0, fgm=5, fga=10, fg3m=2, fg3a=4, ftm=2, fta=2, oreb=2, dreb=3, assists=2, steals=2, blocks=0, turnovers=1, plus_minus=4),
            _make_box(g2, d, "p_westbrook", "Russell Westbrook", "DEN", "LAL", is_starter=False, minutes=24.0, fgm=5, fga=10, fg3m=1, fg3a=3, ftm=1, fta=2, oreb=1, dreb=4, assists=6, steals=1, blocks=0, turnovers=2, plus_minus=-4),
            # LAL = 28 + 26 + 19 + 15 + 12 + 12 = 112
            _make_box(g2, d, "p_lebron", "LeBron James", "LAL", "DEN", minutes=38.0, fgm=11, fga=21, fg3m=3, fg3a=7, ftm=3, fta=4, oreb=1, dreb=7, assists=9, steals=1, blocks=1, turnovers=4, plus_minus=-4),
            _make_box(g2, d, "p_ad", "Anthony Davis", "LAL", "DEN", minutes=37.0, fgm=10, fga=19, fg3m=0, fg3a=2, ftm=6, fta=7, oreb=3, dreb=9, assists=3, steals=1, blocks=3, turnovers=2, plus_minus=-6),
            _make_box(g2, d, "p_reaves", "Austin Reaves", "LAL", "DEN", minutes=35.0, fgm=7, fga=15, fg3m=3, fg3a=7, ftm=2, fta=2, oreb=1, dreb=3, assists=6, steals=1, blocks=0, turnovers=2, plus_minus=-5),
            _make_box(g2, d, "p_rui", "Rui Hachimura", "LAL", "DEN", minutes=32.0, fgm=6, fga=12, fg3m=2, fg3a=4, ftm=1, fta=2, oreb=2, dreb=3, assists=1, steals=0, blocks=0, turnovers=1, plus_minus=-7),
            _make_box(g2, d, "p_dfs", "Dorian Finney-Smith", "LAL", "DEN", minutes=31.0, fgm=4, fga=9, fg3m=4, fg3a=8, ftm=0, fta=0, oreb=1, dreb=3, assists=2, steals=2, blocks=1, turnovers=1, plus_minus=-3),
            _make_box(g2, d, "p_knecht", "Dalton Knecht", "LAL", "DEN", is_starter=False, minutes=22.0, fgm=4, fga=9, fg3m=3, fg3a=7, ftm=1, fta=1, oreb=0, dreb=3, assists=1, steals=0, blocks=0, turnovers=1, plus_minus=-5),
        ]
    )

    # Game 3: SAS 109 - OKC 115
    g3 = "20261223_SAS_OKC"
    boxes.extend(
        [
            # OKC = 34 + 23 + 18 + 14 + 12 + 14 = 115
            _make_box(g3, d, "p_sga", "Shai Gilgeous-Alexander", "OKC", "SAS", minutes=37.0, fgm=12, fga=22, fg3m=2, fg3a=5, ftm=8, fta=9, oreb=1, dreb=4, assists=6, steals=3, blocks=1, turnovers=2, plus_minus=10),
            _make_box(g3, d, "p_jdub", "Jalen Williams", "OKC", "SAS", minutes=35.0, fgm=9, fga=17, fg3m=2, fg3a=5, ftm=3, fta=4, oreb=1, dreb=5, assists=5, steals=2, blocks=1, turnovers=2, plus_minus=8),
            _make_box(g3, d, "p_chet", "Chet Holmgren", "OKC", "SAS", minutes=34.0, fgm=7, fga=14, fg3m=2, fg3a=5, ftm=2, fta=2, oreb=2, dreb=7, assists=2, steals=1, blocks=3, turnovers=1, plus_minus=7),
            _make_box(g3, d, "p_dort", "Lu Dort", "OKC", "SAS", minutes=32.0, fgm=5, fga=11, fg3m=4, fg3a=8, ftm=0, fta=0, oreb=1, dreb=3, assists=2, steals=2, blocks=0, turnovers=1, plus_minus=5),
            _make_box(g3, d, "p_ihart", "Isaiah Hartenstein", "OKC", "SAS", minutes=30.0, fgm=5, fga=9, fg3m=0, fg3a=0, ftm=2, fta=3, oreb=4, dreb=7, assists=4, steals=1, blocks=2, turnovers=1, plus_minus=4),
            _make_box(g3, d, "p_caruso", "Alex Caruso", "OKC", "SAS", is_starter=False, minutes=25.0, fgm=5, fga=9, fg3m=3, fg3a=6, ftm=1, fta=1, oreb=1, dreb=2, assists=3, steals=3, blocks=1, turnovers=1, plus_minus=-4),
            # SAS = 29 + 21 + 18 + 16 + 13 + 12 = 109
            _make_box(g3, d, "p_wemby", "Victor Wembanyama", "SAS", "OKC", minutes=36.0, fgm=10, fga=20, fg3m=4, fg3a=9, ftm=5, fta=6, oreb=2, dreb=10, assists=4, steals=1, blocks=6, turnovers=3, plus_minus=-2),
            _make_box(g3, d, "p_fox", "De'Aaron Fox", "SAS", "OKC", minutes=36.0, fgm=8, fga=18, fg3m=2, fg3a=6, ftm=3, fta=4, oreb=1, dreb=3, assists=8, steals=2, blocks=0, turnovers=3, plus_minus=-4),
            _make_box(g3, d, "p_vassell", "Devin Vassell", "SAS", "OKC", minutes=34.0, fgm=7, fga=15, fg3m=3, fg3a=7, ftm=1, fta=2, oreb=1, dreb=3, assists=3, steals=1, blocks=0, turnovers=2, plus_minus=-6),
            _make_box(g3, d, "p_castle", "Stephon Castle", "SAS", "OKC", minutes=31.0, fgm=6, fga=13, fg3m=2, fg3a=5, ftm=2, fta=2, oreb=1, dreb=4, assists=4, steals=1, blocks=1, turnovers=2, plus_minus=-5),
            _make_box(g3, d, "p_sochan", "Jeremy Sochan", "SAS", "OKC", minutes=30.0, fgm=5, fga=10, fg3m=1, fg3a=2, ftm=2, fta=3, oreb=3, dreb=5, assists=3, steals=1, blocks=1, turnovers=2, plus_minus=-7),
            _make_box(g3, d, "p_kjohnson", "Keldon Johnson", "SAS", "OKC", is_starter=False, minutes=23.0, fgm=5, fga=10, fg3m=1, fg3a=4, ftm=1, fta=2, oreb=2, dreb=3, assists=2, steals=0, blocks=0, turnovers=1, plus_minus=-6),
        ]
    )

    # Game 4: DAL 128 - GSW 120
    g4 = "20261223_DAL_GSW"
    boxes.extend(
        [
            # DAL = 41 + 25 + 19 + 16 + 14 + 13 = 128
            _make_box(g4, d, "p_luka", "Luka Doncic", "DAL", "GSW", minutes=38.0, fgm=14, fga=26, fg3m=6, fg3a=12, ftm=7, fta=9, oreb=2, dreb=8, assists=9, steals=2, blocks=0, turnovers=3, plus_minus=12),
            _make_box(g4, d, "p_kyrie", "Kyrie Irving", "DAL", "GSW", minutes=36.0, fgm=10, fga=19, fg3m=3, fg3a=7, ftm=2, fta=2, oreb=1, dreb=3, assists=6, steals=2, blocks=0, turnovers=2, plus_minus=9),
            _make_box(g4, d, "p_klay", "Klay Thompson", "DAL", "GSW", minutes=31.0, fgm=7, fga=14, fg3m=5, fg3a=10, ftm=0, fta=0, oreb=0, dreb=4, assists=2, steals=1, blocks=0, turnovers=1, plus_minus=6),
            _make_box(g4, d, "p_pj", "P.J. Washington", "DAL", "GSW", minutes=33.0, fgm=6, fga=12, fg3m=2, fg3a=5, ftm=2, fta=3, oreb=2, dreb=5, assists=2, steals=1, blocks=1, turnovers=1, plus_minus=7),
            _make_box(g4, d, "p_lively", "Dereck Lively II", "DAL", "GSW", minutes=29.0, fgm=6, fga=8, fg3m=0, fg3a=0, ftm=2, fta=3, oreb=4, dreb=6, assists=3, steals=0, blocks=2, turnovers=1, plus_minus=8),
            _make_box(g4, d, "p_marshall", "Naji Marshall", "DAL", "GSW", is_starter=False, minutes=23.0, fgm=5, fga=9, fg3m=1, fg3a=3, ftm=2, fta=2, oreb=1, dreb=3, assists=3, steals=1, blocks=0, turnovers=1, plus_minus=-2),
            # GSW = 33 + 22 + 19 + 12 + 18 + 16 = 120
            _make_box(g4, d, "p_curry", "Stephen Curry", "GSW", "DAL", minutes=36.0, fgm=11, fga=22, fg3m=7, fg3a=14, ftm=4, fta=4, oreb=1, dreb=4, assists=6, steals=1, blocks=0, turnovers=3, plus_minus=-6),
            _make_box(g4, d, "p_butler", "Jimmy Butler", "GSW", "DAL", minutes=35.0, fgm=7, fga=15, fg3m=1, fg3a=3, ftm=7, fta=8, oreb=2, dreb=5, assists=5, steals=2, blocks=1, turnovers=2, plus_minus=-5),
            _make_box(g4, d, "p_kuminga", "Jonathan Kuminga", "GSW", "DAL", minutes=31.0, fgm=7, fga=14, fg3m=1, fg3a=4, ftm=4, fta=5, oreb=2, dreb=4, assists=2, steals=1, blocks=1, turnovers=2, plus_minus=-7),
            _make_box(g4, d, "p_draymond", "Draymond Green", "GSW", "DAL", minutes=33.0, fgm=4, fga=9, fg3m=2, fg3a=5, ftm=2, fta=2, oreb=1, dreb=7, assists=9, steals=2, blocks=1, turnovers=3, plus_minus=-8),
            _make_box(g4, d, "p_podz", "Brandin Podziemski", "GSW", "DAL", minutes=30.0, fgm=7, fga=13, fg3m=3, fg3a=6, ftm=1, fta=2, oreb=1, dreb=4, assists=4, steals=1, blocks=0, turnovers=1, plus_minus=-4),
            _make_box(g4, d, "p_hield", "Buddy Hield", "GSW", "DAL", is_starter=False, minutes=25.0, fgm=6, fga=12, fg3m=4, fg3a=9, ftm=0, fta=0, oreb=0, dreb=3, assists=2, steals=1, blocks=0, turnovers=1, plus_minus=-10),
        ]
    )

    # Game 5: MIL 114 - PHI 104 (Embiid OUT)
    g5 = "20261223_MIL_PHI"
    boxes.extend(
        [
            # MIL = 35 + 24 + 16 + 15 + 13 + 11 = 114
            _make_box(g5, d, "p_giannis", "Giannis Antetokounmpo", "MIL", "PHI", minutes=36.0, fgm=14, fga=23, fg3m=0, fg3a=1, ftm=7, fta=10, oreb=4, dreb=11, assists=5, steals=1, blocks=2, turnovers=3, plus_minus=14),
            _make_box(g5, d, "p_dame", "Damian Lillard", "MIL", "PHI", minutes=35.0, fgm=8, fga=17, fg3m=4, fg3a=9, ftm=4, fta=4, oreb=0, dreb=4, assists=8, steals=1, blocks=0, turnovers=2, plus_minus=11),
            _make_box(g5, d, "p_blopez", "Brook Lopez", "MIL", "PHI", minutes=31.0, fgm=6, fga=12, fg3m=3, fg3a=7, ftm=1, fta=2, oreb=2, dreb=4, assists=2, steals=0, blocks=3, turnovers=1, plus_minus=8),
            _make_box(g5, d, "p_khris", "Khris Middleton", "MIL", "PHI", minutes=29.0, fgm=6, fga=13, fg3m=2, fg3a=5, ftm=1, fta=1, oreb=1, dreb=4, assists=5, steals=1, blocks=0, turnovers=2, plus_minus=7),
            _make_box(g5, d, "p_gtj", "Gary Trent Jr.", "MIL", "PHI", minutes=30.0, fgm=5, fga=10, fg3m=3, fg3a=6, ftm=0, fta=0, oreb=0, dreb=3, assists=2, steals=2, blocks=0, turnovers=1, plus_minus=6),
            _make_box(g5, d, "p_portis", "Bobby Portis", "MIL", "PHI", is_starter=False, minutes=24.0, fgm=5, fga=10, fg3m=1, fg3a=3, ftm=0, fta=0, oreb=2, dreb=6, assists=1, steals=0, blocks=1, turnovers=1, plus_minus=4),
            # PHI = 31 + 22 + 16 + 13 + 10 + 12 = 104
            _make_box(g5, d, "p_maxey", "Tyrese Maxey", "PHI", "MIL", minutes=39.0, fgm=11, fga=23, fg3m=4, fg3a=10, ftm=5, fta=6, oreb=1, dreb=3, assists=7, steals=2, blocks=0, turnovers=3, plus_minus=-6),
            _make_box(g5, d, "p_pgeorge", "Paul George", "PHI", "MIL", minutes=36.0, fgm=8, fga=18, fg3m=3, fg3a=8, ftm=3, fta=4, oreb=1, dreb=5, assists=4, steals=2, blocks=1, turnovers=3, plus_minus=-8),
            _make_box(g5, d, "p_oubre", "Kelly Oubre Jr.", "PHI", "MIL", minutes=33.0, fgm=6, fga=14, fg3m=2, fg3a=5, ftm=2, fta=2, oreb=2, dreb=3, assists=2, steals=1, blocks=1, turnovers=2, plus_minus=-9),
            _make_box(g5, d, "p_cmartin", "Caleb Martin", "PHI", "MIL", minutes=32.0, fgm=5, fga=11, fg3m=2, fg3a=5, ftm=1, fta=2, oreb=2, dreb=4, assists=3, steals=1, blocks=0, turnovers=1, plus_minus=-10),
            _make_box(g5, d, "p_drummond", "Andre Drummond", "PHI", "MIL", minutes=28.0, fgm=5, fga=9, fg3m=0, fg3a=0, ftm=0, fta=2, oreb=4, dreb=8, assists=1, steals=1, blocks=1, turnovers=2, plus_minus=-11),
            _make_box(g5, d, "p_mccain", "Jared McCain", "PHI", "MIL", is_starter=False, minutes=24.0, fgm=4, fga=9, fg3m=3, fg3a=6, ftm=1, fta=1, oreb=0, dreb=3, assists=3, steals=0, blocks=0, turnovers=1, plus_minus=-6),
        ]
    )

    return boxes


def _build_prior_history() -> tuple[list[GameSummary], list[PlayerBoxScore]]:
    """Build 4 prior game dates (12/15, 12/17, 12/19, 12/21) for genuine 5-game rolling analytics."""
    prior_games: list[GameSummary] = [
        # 2026-12-15
        _make_game("20261215_BOS_CLE", "2026-12-15", "BOS", "CLE", 119, 113, lead_changes=10, largest_lead=9, headline="Boston outlasts Cleveland 119-113 behind balanced perimeter shooting."),
        _make_game("20261215_NYK_ORL", "2026-12-15", "NYK", "ORL", 108, 102, lead_changes=7, largest_lead=11, headline="Brunson and Towns guide New York past Orlando 108-102."),
        _make_game("20261215_DEN_DAL", "2026-12-15", "DEN", "DAL", 122, 119, lead_changes=13, largest_lead=8, headline="Jokic and Doncic trade haymakers as Denver edges Dallas 122-119."),
        _make_game("20261215_LAL_GSW", "2026-12-15", "LAL", "GSW", 116, 114, lead_changes=12, largest_lead=7, headline="LeBron and Davis hold off Stephen Curry in a 116-114 thriller."),
        _make_game("20261215_OKC_MIL", "2026-12-15", "OKC", "MIL", 118, 107, lead_changes=5, largest_lead=15, headline="OKC defense smothers Milwaukee 118-107."),
        _make_game("20261215_PHI_SAS", "2026-12-15", "PHI", "SAS", 113, 108, lead_changes=9, largest_lead=10, headline="Maxey leads Philadelphia past Wembanyama's Spurs 113-108."),
        # 2026-12-17
        _make_game("20261217_BOS_ORL", "2026-12-17", "BOS", "ORL", 114, 104, lead_changes=4, largest_lead=16, headline="Celtics lock down Orlando 114-104."),
        _make_game("20261217_NYK_MIL", "2026-12-17", "NYK", "MIL", 117, 111, lead_changes=8, largest_lead=11, headline="Knicks pull away in fourth quarter against Bucks 117-111."),
        _make_game("20261217_DEN_SAS", "2026-12-17", "DEN", "SAS", 115, 110, lead_changes=9, largest_lead=9, headline="Nuggets hold off Spurs 115-110 in Denver."),
        _make_game("20261217_LAL_OKC", "2026-12-17", "LAL", "OKC", 106, 116, lead_changes=6, largest_lead=14, headline="Thunder cruise past Lakers 116-106 behind SGA."),
        _make_game("20261217_DAL_PHI", "2026-12-17", "DAL", "PHI", 121, 115, lead_changes=8, largest_lead=10, headline="Doncic and Irving power Dallas over Philadelphia 121-115."),
        _make_game("20261217_GSW_CLE", "2026-12-17", "GSW", "CLE", 111, 118, lead_changes=7, largest_lead=12, headline="Cleveland handles Golden State 118-111."),
        # 2026-12-19
        _make_game("20261219_BOS_MIL", "2026-12-19", "BOS", "MIL", 122, 116, lead_changes=10, largest_lead=9, headline="Celtics top Giannis and the Bucks 122-116."),
        _make_game("20261219_NYK_PHI", "2026-12-19", "NYK", "PHI", 112, 107, lead_changes=9, largest_lead=8, headline="Knicks clip 76ers 112-107 at Madison Square Garden."),
        _make_game("20261219_DEN_GSW", "2026-12-19", "DEN", "GSW", 120, 113, lead_changes=8, largest_lead=11, headline="Nuggets handle Warriors 120-113."),
        _make_game("20261219_LAL_SAS", "2026-12-19", "LAL", "SAS", 118, 115, lead_changes=11, largest_lead=7, headline="Lakers survive Wembanyama surge 118-115."),
        _make_game("20261219_OKC_DAL", "2026-12-19", "OKC", "DAL", 119, 114, lead_changes=12, largest_lead=8, headline="Thunder hold off Mavericks 119-114 in Western showdown."),
        # 2026-12-21
        _make_game("20261221_BOS_PHI", "2026-12-21", "BOS", "PHI", 117, 108, lead_changes=6, largest_lead=13, headline="Celtics take care of 76ers 117-108."),
        _make_game("20261221_NYK_CLE", "2026-12-21", "NYK", "CLE", 115, 112, lead_changes=11, largest_lead=7, headline="Brunson closes out Cavaliers 115-112."),
        _make_game("20261221_DEN_OKC", "2026-12-21", "DEN", "OKC", 111, 117, lead_changes=10, largest_lead=9, headline="Thunder rally past Nuggets 117-111."),
        _make_game("20261221_LAL_DAL", "2026-12-21", "LAL", "DAL", 114, 121, lead_changes=8, largest_lead=11, headline="Doncic leads Dallas past Lakers 121-114."),
        _make_game("20261221_GSW_SAS", "2026-12-21", "GSW", "SAS", 108, 112, lead_changes=10, largest_lead=8, headline="Wembanyama and Fox push Spurs past Warriors 112-108."),
        _make_game("20261221_MIL_ORL", "2026-12-21", "MIL", "ORL", 116, 109, lead_changes=7, largest_lead=12, headline="Giannis and Lillard top Magic 116-109."),
    ]

    prior_boxes: list[PlayerBoxScore] = [
        # --- 2026-12-15 ---
        _make_box("20261215_BOS_CLE", "2026-12-15", "p_tatum", "Jayson Tatum", "BOS", "CLE", minutes=36.0, fgm=10, fga=21, fg3m=3, fg3a=8, ftm=5, fta=6, oreb=1, dreb=7, assists=5, steals=1, blocks=1, turnovers=2, plus_minus=8),
        _make_box("20261215_BOS_CLE", "2026-12-15", "p_jbrown", "Jaylen Brown", "BOS", "CLE", minutes=35.0, fgm=9, fga=18, fg3m=2, fg3a=6, ftm=4, fta=5, oreb=1, dreb=4, assists=4, steals=1, blocks=0, turnovers=2, plus_minus=6),
        _make_box("20261215_NYK_ORL", "2026-12-15", "p_brunson", "Jalen Brunson", "NYK", "ORL", minutes=36.0, fgm=10, fga=20, fg3m=3, fg3a=7, ftm=5, fta=6, oreb=0, dreb=3, assists=7, steals=1, blocks=0, turnovers=2, plus_minus=7),
        _make_box("20261215_NYK_ORL", "2026-12-15", "p_kat", "Karl-Anthony Towns", "NYK", "ORL", minutes=35.0, fgm=8, fga=16, fg3m=2, fg3a=5, ftm=4, fta=5, oreb=3, dreb=9, assists=3, steals=1, blocks=1, turnovers=2, plus_minus=6),
        _make_box("20261215_DEN_DAL", "2026-12-15", "p_jokic", "Nikola Jokic", "DEN", "DAL", minutes=36.0, fgm=11, fga=19, fg3m=1, fg3a=3, ftm=5, fta=6, oreb=3, dreb=10, assists=9, steals=1, blocks=1, turnovers=3, plus_minus=5),
        _make_box("20261215_DEN_DAL", "2026-12-15", "p_murray", "Jamal Murray", "DEN", "DAL", minutes=35.0, fgm=8, fga=17, fg3m=3, fg3a=7, ftm=3, fta=3, oreb=1, dreb=3, assists=6, steals=1, blocks=0, turnovers=2, plus_minus=4),
        _make_box("20261215_DEN_DAL", "2026-12-15", "p_luka", "Luka Doncic", "DAL", "DEN", minutes=37.0, fgm=11, fga=23, fg3m=4, fg3a=10, ftm=6, fta=8, oreb=1, dreb=8, assists=8, steals=1, blocks=0, turnovers=4, plus_minus=-2),
        _make_box("20261215_DEN_DAL", "2026-12-15", "p_kyrie", "Kyrie Irving", "DAL", "DEN", minutes=35.0, fgm=9, fga=18, fg3m=3, fg3a=7, ftm=3, fta=3, oreb=1, dreb=3, assists=5, steals=1, blocks=0, turnovers=2, plus_minus=-3),
        _make_box("20261215_LAL_GSW", "2026-12-15", "p_lebron", "LeBron James", "LAL", "GSW", minutes=36.0, fgm=10, fga=19, fg3m=2, fg3a=6, ftm=4, fta=5, oreb=1, dreb=6, assists=8, steals=1, blocks=1, turnovers=3, plus_minus=4),
        _make_box("20261215_LAL_GSW", "2026-12-15", "p_ad", "Anthony Davis", "LAL", "GSW", minutes=36.0, fgm=10, fga=18, fg3m=1, fg3a=2, ftm=6, fta=7, oreb=3, dreb=10, assists=3, steals=1, blocks=2, turnovers=2, plus_minus=5),
        _make_box("20261215_LAL_GSW", "2026-12-15", "p_curry", "Stephen Curry", "GSW", "LAL", minutes=35.0, fgm=9, fga=20, fg3m=5, fg3a=12, ftm=4, fta=4, oreb=0, dreb=4, assists=6, steals=1, blocks=0, turnovers=3, plus_minus=-2),
        _make_box("20261215_LAL_GSW", "2026-12-15", "p_butler", "Jimmy Butler", "GSW", "LAL", minutes=34.0, fgm=7, fga=14, fg3m=1, fg3a=3, ftm=5, fta=6, oreb=2, dreb=5, assists=5, steals=2, blocks=0, turnovers=2, plus_minus=-1),
        _make_box("20261215_OKC_MIL", "2026-12-15", "p_sga", "Shai Gilgeous-Alexander", "OKC", "MIL", minutes=35.0, fgm=11, fga=20, fg3m=2, fg3a=5, ftm=7, fta=8, oreb=1, dreb=4, assists=6, steals=2, blocks=1, turnovers=2, plus_minus=12),
        _make_box("20261215_OKC_MIL", "2026-12-15", "p_jdub", "Jalen Williams", "OKC", "MIL", minutes=34.0, fgm=8, fga=15, fg3m=2, fg3a=5, ftm=3, fta=3, oreb=1, dreb=5, assists=5, steals=2, blocks=1, turnovers=1, plus_minus=10),
        _make_box("20261215_OKC_MIL", "2026-12-15", "p_giannis", "Giannis Antetokounmpo", "MIL", "OKC", minutes=35.0, fgm=11, fga=20, fg3m=0, fg3a=1, ftm=6, fta=9, oreb=3, dreb=9, assists=5, steals=1, blocks=1, turnovers=4, plus_minus=-8),
        _make_box("20261215_OKC_MIL", "2026-12-15", "p_dame", "Damian Lillard", "MIL", "OKC", minutes=34.0, fgm=7, fga=17, fg3m=3, fg3a=9, ftm=5, fta=5, oreb=0, dreb=3, assists=6, steals=1, blocks=0, turnovers=3, plus_minus=-10),
        _make_box("20261215_PHI_SAS", "2026-12-15", "p_maxey", "Tyrese Maxey", "PHI", "SAS", minutes=37.0, fgm=10, fga=21, fg3m=4, fg3a=9, ftm=4, fta=5, oreb=1, dreb=3, assists=6, steals=1, blocks=0, turnovers=2, plus_minus=6),
        _make_box("20261215_PHI_SAS", "2026-12-15", "p_pgeorge", "Paul George", "PHI", "SAS", minutes=35.0, fgm=7, fga=16, fg3m=3, fg3a=7, ftm=4, fta=4, oreb=1, dreb=5, assists=4, steals=2, blocks=1, turnovers=2, plus_minus=5),
        _make_box("20261215_PHI_SAS", "2026-12-15", "p_wemby", "Victor Wembanyama", "SAS", "PHI", minutes=34.0, fgm=9, fga=19, fg3m=3, fg3a=8, ftm=4, fta=5, oreb=2, dreb=9, assists=3, steals=1, blocks=4, turnovers=3, plus_minus=-3),
        _make_box("20261215_PHI_SAS", "2026-12-15", "p_fox", "De'Aaron Fox", "SAS", "PHI", minutes=35.0, fgm=8, fga=17, fg3m=2, fg3a=5, ftm=4, fta=5, oreb=1, dreb=3, assists=7, steals=2, blocks=0, turnovers=2, plus_minus=-4),

        # --- 2026-12-17 ---
        _make_box("20261217_BOS_ORL", "2026-12-17", "p_tatum", "Jayson Tatum", "BOS", "ORL", minutes=35.0, fgm=10, fga=20, fg3m=4, fg3a=9, ftm=6, fta=7, oreb=1, dreb=8, assists=5, steals=1, blocks=1, turnovers=2, plus_minus=12),
        _make_box("20261217_BOS_ORL", "2026-12-17", "p_jbrown", "Jaylen Brown", "BOS", "ORL", minutes=34.0, fgm=9, fga=18, fg3m=2, fg3a=5, ftm=3, fta=4, oreb=1, dreb=5, assists=3, steals=2, blocks=0, turnovers=2, plus_minus=9),
        _make_box("20261217_NYK_MIL", "2026-12-17", "p_brunson", "Jalen Brunson", "NYK", "MIL", minutes=37.0, fgm=11, fga=22, fg3m=3, fg3a=8, ftm=5, fta=6, oreb=0, dreb=4, assists=8, steals=1, blocks=0, turnovers=2, plus_minus=8),
        _make_box("20261217_NYK_MIL", "2026-12-17", "p_kat", "Karl-Anthony Towns", "NYK", "MIL", minutes=36.0, fgm=9, fga=17, fg3m=3, fg3a=6, ftm=4, fta=5, oreb=3, dreb=10, assists=3, steals=1, blocks=1, turnovers=2, plus_minus=7),
        _make_box("20261217_NYK_MIL", "2026-12-17", "p_giannis", "Giannis Antetokounmpo", "MIL", "NYK", minutes=36.0, fgm=12, fga=21, fg3m=0, fg3a=1, ftm=6, fta=9, oreb=3, dreb=10, assists=6, steals=1, blocks=2, turnovers=3, plus_minus=-4),
        _make_box("20261217_NYK_MIL", "2026-12-17", "p_dame", "Damian Lillard", "MIL", "NYK", minutes=35.0, fgm=8, fga=18, fg3m=4, fg3a=10, ftm=5, fta=5, oreb=0, dreb=4, assists=7, steals=1, blocks=0, turnovers=2, plus_minus=-5),
        _make_box("20261217_DEN_SAS", "2026-12-17", "p_jokic", "Nikola Jokic", "DEN", "SAS", minutes=36.0, fgm=11, fga=18, fg3m=2, fg3a=4, ftm=4, fta=5, oreb=3, dreb=10, assists=10, steals=2, blocks=1, turnovers=2, plus_minus=7),
        _make_box("20261217_DEN_SAS", "2026-12-17", "p_murray", "Jamal Murray", "DEN", "SAS", minutes=34.0, fgm=8, fga=17, fg3m=2, fg3a=6, ftm=3, fta=3, oreb=0, dreb=4, assists=6, steals=1, blocks=0, turnovers=2, plus_minus=5),
        _make_box("20261217_DEN_SAS", "2026-12-17", "p_wemby", "Victor Wembanyama", "SAS", "DEN", minutes=35.0, fgm=9, fga=19, fg3m=3, fg3a=8, ftm=5, fta=6, oreb=2, dreb=9, assists=4, steals=1, blocks=5, turnovers=3, plus_minus=-3),
        _make_box("20261217_DEN_SAS", "2026-12-17", "p_fox", "De'Aaron Fox", "SAS", "DEN", minutes=35.0, fgm=9, fga=19, fg3m=2, fg3a=6, ftm=3, fta=4, oreb=1, dreb=4, assists=7, steals=2, blocks=0, turnovers=3, plus_minus=-4),
        _make_box("20261217_LAL_OKC", "2026-12-17", "p_lebron", "LeBron James", "LAL", "OKC", minutes=35.0, fgm=9, fga=18, fg3m=2, fg3a=5, ftm=4, fta=5, oreb=1, dreb=6, assists=7, steals=1, blocks=0, turnovers=4, plus_minus=-8),
        _make_box("20261217_LAL_OKC", "2026-12-17", "p_ad", "Anthony Davis", "LAL", "OKC", minutes=36.0, fgm=9, fga=18, fg3m=0, fg3a=2, ftm=5, fta=6, oreb=3, dreb=9, assists=2, steals=1, blocks=3, turnovers=2, plus_minus=-9),
        _make_box("20261217_LAL_OKC", "2026-12-17", "p_sga", "Shai Gilgeous-Alexander", "OKC", "LAL", minutes=35.0, fgm=11, fga=21, fg3m=2, fg3a=5, ftm=8, fta=9, oreb=1, dreb=5, assists=6, steals=3, blocks=1, turnovers=2, plus_minus=11),
        _make_box("20261217_LAL_OKC", "2026-12-17", "p_jdub", "Jalen Williams", "OKC", "LAL", minutes=34.0, fgm=8, fga=16, fg3m=2, fg3a=5, ftm=4, fta=4, oreb=1, dreb=5, assists=5, steals=2, blocks=1, turnovers=2, plus_minus=9),
        _make_box("20261217_DAL_PHI", "2026-12-17", "p_luka", "Luka Doncic", "DAL", "PHI", minutes=37.0, fgm=12, fga=24, fg3m=4, fg3a=10, ftm=6, fta=8, oreb=1, dreb=9, assists=9, steals=2, blocks=0, turnovers=3, plus_minus=8),
        _make_box("20261217_DAL_PHI", "2026-12-17", "p_kyrie", "Kyrie Irving", "DAL", "PHI", minutes=35.0, fgm=10, fga=18, fg3m=3, fg3a=6, ftm=3, fta=3, oreb=1, dreb=4, assists=6, steals=1, blocks=0, turnovers=2, plus_minus=7),
        _make_box("20261217_DAL_PHI", "2026-12-17", "p_maxey", "Tyrese Maxey", "PHI", "DAL", minutes=37.0, fgm=10, fga=21, fg3m=3, fg3a=8, ftm=5, fta=6, oreb=0, dreb=3, assists=7, steals=1, blocks=0, turnovers=2, plus_minus=-5),
        _make_box("20261217_DAL_PHI", "2026-12-17", "p_pgeorge", "Paul George", "PHI", "DAL", minutes=35.0, fgm=8, fga=17, fg3m=3, fg3a=8, ftm=3, fta=4, oreb=1, dreb=6, assists=4, steals=2, blocks=1, turnovers=2, plus_minus=-6),
        _make_box("20261217_GSW_CLE", "2026-12-17", "p_curry", "Stephen Curry", "GSW", "CLE", minutes=35.0, fgm=9, fga=20, fg3m=5, fg3a=12, ftm=4, fta=4, oreb=0, dreb=4, assists=6, steals=1, blocks=0, turnovers=3, plus_minus=-6),
        _make_box("20261217_GSW_CLE", "2026-12-17", "p_butler", "Jimmy Butler", "GSW", "CLE", minutes=34.0, fgm=7, fga=14, fg3m=1, fg3a=3, ftm=6, fta=7, oreb=2, dreb=5, assists=5, steals=2, blocks=1, turnovers=2, plus_minus=-5),

        # --- 2026-12-19 ---
        _make_box("20261219_BOS_MIL", "2026-12-19", "p_tatum", "Jayson Tatum", "BOS", "MIL", minutes=38.0, fgm=11, fga=22, fg3m=4, fg3a=9, ftm=7, fta=8, oreb=1, dreb=8, assists=6, steals=1, blocks=1, turnovers=2, plus_minus=9),
        _make_box("20261219_BOS_MIL", "2026-12-19", "p_jbrown", "Jaylen Brown", "BOS", "MIL", minutes=36.0, fgm=10, fga=19, fg3m=2, fg3a=6, ftm=4, fta=5, oreb=1, dreb=5, assists=4, steals=1, blocks=0, turnovers=2, plus_minus=7),
        _make_box("20261219_BOS_MIL", "2026-12-19", "p_giannis", "Giannis Antetokounmpo", "MIL", "BOS", minutes=37.0, fgm=12, fga=21, fg3m=0, fg3a=1, ftm=7, fta=10, oreb=3, dreb=10, assists=5, steals=1, blocks=2, turnovers=3, plus_minus=-4),
        _make_box("20261219_BOS_MIL", "2026-12-19", "p_dame", "Damian Lillard", "MIL", "BOS", minutes=36.0, fgm=8, fga=18, fg3m=4, fg3a=9, ftm=5, fta=5, oreb=0, dreb=3, assists=7, steals=1, blocks=0, turnovers=2, plus_minus=-6),
        _make_box("20261219_NYK_PHI", "2026-12-19", "p_brunson", "Jalen Brunson", "NYK", "PHI", minutes=37.0, fgm=11, fga=22, fg3m=3, fg3a=7, ftm=5, fta=6, oreb=1, dreb=3, assists=7, steals=1, blocks=0, turnovers=2, plus_minus=6),
        _make_box("20261219_NYK_PHI", "2026-12-19", "p_kat", "Karl-Anthony Towns", "NYK", "PHI", minutes=36.0, fgm=8, fga=16, fg3m=2, fg3a=5, ftm=5, fta=6, oreb=3, dreb=10, assists=3, steals=1, blocks=1, turnovers=2, plus_minus=5),
        _make_box("20261219_NYK_PHI", "2026-12-19", "p_maxey", "Tyrese Maxey", "PHI", "NYK", minutes=38.0, fgm=10, fga=22, fg3m=3, fg3a=9, ftm=5, fta=6, oreb=1, dreb=3, assists=6, steals=2, blocks=0, turnovers=3, plus_minus=-4),
        _make_box("20261219_NYK_PHI", "2026-12-19", "p_pgeorge", "Paul George", "PHI", "NYK", minutes=35.0, fgm=7, fga=17, fg3m=3, fg3a=8, ftm=3, fta=4, oreb=1, dreb=5, assists=4, steals=1, blocks=1, turnovers=2, plus_minus=-5),
        _make_box("20261219_DEN_GSW", "2026-12-19", "p_jokic", "Nikola Jokic", "DEN", "GSW", minutes=36.0, fgm=11, fga=19, fg3m=2, fg3a=4, ftm=5, fta=6, oreb=3, dreb=11, assists=10, steals=1, blocks=1, turnovers=2, plus_minus=9),
        _make_box("20261219_DEN_GSW", "2026-12-19", "p_murray", "Jamal Murray", "DEN", "GSW", minutes=35.0, fgm=8, fga=17, fg3m=3, fg3a=7, ftm=3, fta=4, oreb=1, dreb=3, assists=6, steals=1, blocks=0, turnovers=2, plus_minus=7),
        _make_box("20261219_DEN_GSW", "2026-12-19", "p_curry", "Stephen Curry", "GSW", "DEN", minutes=35.0, fgm=10, fga=21, fg3m=6, fg3a=13, ftm=4, fta=4, oreb=0, dreb=4, assists=6, steals=1, blocks=0, turnovers=2, plus_minus=-5),
        _make_box("20261219_DEN_GSW", "2026-12-19", "p_butler", "Jimmy Butler", "GSW", "DEN", minutes=34.0, fgm=7, fga=14, fg3m=1, fg3a=2, ftm=6, fta=7, oreb=2, dreb=5, assists=5, steals=2, blocks=0, turnovers=2, plus_minus=-6),
        _make_box("20261219_LAL_SAS", "2026-12-19", "p_lebron", "LeBron James", "LAL", "SAS", minutes=37.0, fgm=10, fga=19, fg3m=2, fg3a=6, ftm=4, fta=5, oreb=1, dreb=7, assists=8, steals=1, blocks=1, turnovers=3, plus_minus=5),
        _make_box("20261219_LAL_SAS", "2026-12-19", "p_ad", "Anthony Davis", "LAL", "SAS", minutes=37.0, fgm=11, fga=20, fg3m=0, fg3a=1, ftm=6, fta=7, oreb=3, dreb=10, assists=3, steals=1, blocks=3, turnovers=2, plus_minus=6),
        _make_box("20261219_LAL_SAS", "2026-12-19", "p_wemby", "Victor Wembanyama", "SAS", "LAL", minutes=36.0, fgm=10, fga=20, fg3m=3, fg3a=8, ftm=4, fta=5, oreb=2, dreb=10, assists=4, steals=1, blocks=5, turnovers=3, plus_minus=-2),
        _make_box("20261219_LAL_SAS", "2026-12-19", "p_fox", "De'Aaron Fox", "SAS", "LAL", minutes=35.0, fgm=9, fga=18, fg3m=2, fg3a=6, ftm=4, fta=5, oreb=1, dreb=3, assists=8, steals=2, blocks=0, turnovers=2, plus_minus=-3),
        _make_box("20261219_OKC_DAL", "2026-12-19", "p_sga", "Shai Gilgeous-Alexander", "OKC", "DAL", minutes=36.0, fgm=11, fga=21, fg3m=2, fg3a=5, ftm=7, fta=8, oreb=1, dreb=5, assists=6, steals=2, blocks=1, turnovers=2, plus_minus=7),
        _make_box("20261219_OKC_DAL", "2026-12-19", "p_jdub", "Jalen Williams", "OKC", "DAL", minutes=35.0, fgm=9, fga=16, fg3m=2, fg3a=5, ftm=3, fta=4, oreb=1, dreb=5, assists=5, steals=2, blocks=1, turnovers=2, plus_minus=6),
        _make_box("20261219_OKC_DAL", "2026-12-19", "p_luka", "Luka Doncic", "DAL", "OKC", minutes=37.0, fgm=11, fga=24, fg3m=4, fg3a=10, ftm=6, fta=8, oreb=2, dreb=8, assists=9, steals=1, blocks=0, turnovers=4, plus_minus=-3),
        _make_box("20261219_OKC_DAL", "2026-12-19", "p_kyrie", "Kyrie Irving", "DAL", "OKC", minutes=35.0, fgm=9, fga=18, fg3m=3, fg3a=7, ftm=3, fta=3, oreb=1, dreb=3, assists=5, steals=1, blocks=0, turnovers=2, plus_minus=-4),

        # --- 2026-12-21 ---
        _make_box("20261221_BOS_PHI", "2026-12-21", "p_tatum", "Jayson Tatum", "BOS", "PHI", minutes=37.0, fgm=11, fga=22, fg3m=4, fg3a=9, ftm=5, fta=6, oreb=2, dreb=7, assists=6, steals=1, blocks=1, turnovers=2, plus_minus=10),
        _make_box("20261221_BOS_PHI", "2026-12-21", "p_jbrown", "Jaylen Brown", "BOS", "PHI", minutes=35.0, fgm=9, fga=18, fg3m=2, fg3a=5, ftm=5, fta=6, oreb=1, dreb=5, assists=4, steals=1, blocks=0, turnovers=2, plus_minus=8),
        _make_box("20261221_BOS_PHI", "2026-12-21", "p_maxey", "Tyrese Maxey", "PHI", "BOS", minutes=38.0, fgm=10, fga=21, fg3m=4, fg3a=9, ftm=4, fta=5, oreb=0, dreb=3, assists=6, steals=2, blocks=0, turnovers=2, plus_minus=-7),
        _make_box("20261221_BOS_PHI", "2026-12-21", "p_pgeorge", "Paul George", "PHI", "BOS", minutes=35.0, fgm=7, fga=16, fg3m=3, fg3a=7, ftm=4, fta=4, oreb=1, dreb=5, assists=4, steals=2, blocks=1, turnovers=2, plus_minus=-8),
        _make_box("20261221_NYK_CLE", "2026-12-21", "p_brunson", "Jalen Brunson", "NYK", "CLE", minutes=38.0, fgm=11, fga=23, fg3m=3, fg3a=8, ftm=6, fta=7, oreb=1, dreb=3, assists=8, steals=1, blocks=0, turnovers=2, plus_minus=5),
        _make_box("20261221_NYK_CLE", "2026-12-21", "p_kat", "Karl-Anthony Towns", "NYK", "CLE", minutes=36.0, fgm=9, fga=17, fg3m=3, fg3a=6, ftm=3, fta=4, oreb=3, dreb=10, assists=3, steals=1, blocks=1, turnovers=2, plus_minus=4),
        _make_box("20261221_DEN_OKC", "2026-12-21", "p_jokic", "Nikola Jokic", "DEN", "OKC", minutes=37.0, fgm=10, fga=18, fg3m=1, fg3a=3, ftm=5, fta=6, oreb=3, dreb=10, assists=9, steals=1, blocks=1, turnovers=3, plus_minus=-3),
        _make_box("20261221_DEN_OKC", "2026-12-21", "p_murray", "Jamal Murray", "DEN", "OKC", minutes=35.0, fgm=8, fga=18, fg3m=2, fg3a=6, ftm=3, fta=4, oreb=0, dreb=3, assists=6, steals=1, blocks=0, turnovers=2, plus_minus=-5),
        _make_box("20261221_DEN_OKC", "2026-12-21", "p_sga", "Shai Gilgeous-Alexander", "OKC", "DEN", minutes=36.0, fgm=11, fga=21, fg3m=2, fg3a=5, ftm=8, fta=9, oreb=1, dreb=4, assists=6, steals=3, blocks=1, turnovers=2, plus_minus=8),
        _make_box("20261221_DEN_OKC", "2026-12-21", "p_jdub", "Jalen Williams", "OKC", "DEN", minutes=35.0, fgm=8, fga=16, fg3m=2, fg3a=5, ftm=4, fta=5, oreb=1, dreb=5, assists=5, steals=2, blocks=1, turnovers=1, plus_minus=7),
        _make_box("20261221_LAL_DAL", "2026-12-21", "p_lebron", "LeBron James", "LAL", "DAL", minutes=36.0, fgm=10, fga=20, fg3m=2, fg3a=6, ftm=3, fta=4, oreb=1, dreb=7, assists=8, steals=1, blocks=1, turnovers=3, plus_minus=-5),
        _make_box("20261221_LAL_DAL", "2026-12-21", "p_ad", "Anthony Davis", "LAL", "DAL", minutes=36.0, fgm=9, fga=18, fg3m=0, fg3a=1, ftm=6, fta=7, oreb=3, dreb=9, assists=3, steals=1, blocks=2, turnovers=2, plus_minus=-6),
        _make_box("20261221_LAL_DAL", "2026-12-21", "p_luka", "Luka Doncic", "DAL", "LAL", minutes=37.0, fgm=12, fga=24, fg3m=5, fg3a=11, ftm=6, fta=7, oreb=2, dreb=9, assists=9, steals=2, blocks=0, turnovers=3, plus_minus=9),
        _make_box("20261221_LAL_DAL", "2026-12-21", "p_kyrie", "Kyrie Irving", "DAL", "LAL", minutes=35.0, fgm=9, fga=18, fg3m=3, fg3a=7, ftm=3, fta=3, oreb=1, dreb=4, assists=6, steals=1, blocks=0, turnovers=2, plus_minus=7),
        _make_box("20261221_GSW_SAS", "2026-12-21", "p_curry", "Stephen Curry", "GSW", "SAS", minutes=35.0, fgm=10, fga=21, fg3m=6, fg3a=13, ftm=3, fta=3, oreb=0, dreb=4, assists=5, steals=1, blocks=0, turnovers=3, plus_minus=-3),
        _make_box("20261221_GSW_SAS", "2026-12-21", "p_butler", "Jimmy Butler", "GSW", "SAS", minutes=34.0, fgm=7, fga=14, fg3m=1, fg3a=2, ftm=6, fta=7, oreb=2, dreb=5, assists=5, steals=2, blocks=1, turnovers=2, plus_minus=-4),
        _make_box("20261221_GSW_SAS", "2026-12-21", "p_wemby", "Victor Wembanyama", "SAS", "GSW", minutes=35.0, fgm=10, fga=19, fg3m=3, fg3a=7, ftm=5, fta=6, oreb=2, dreb=10, assists=4, steals=1, blocks=5, turnovers=2, plus_minus=6),
        _make_box("20261221_GSW_SAS", "2026-12-21", "p_fox", "De'Aaron Fox", "SAS", "GSW", minutes=35.0, fgm=8, fga=17, fg3m=2, fg3a=6, ftm=4, fta=5, oreb=1, dreb=3, assists=8, steals=2, blocks=0, turnovers=2, plus_minus=5),
        _make_box("20261221_MIL_ORL", "2026-12-21", "p_giannis", "Giannis Antetokounmpo", "MIL", "ORL", minutes=35.0, fgm=12, fga=20, fg3m=0, fg3a=1, ftm=7, fta=10, oreb=3, dreb=10, assists=5, steals=1, blocks=2, turnovers=3, plus_minus=9),
        _make_box("20261221_MIL_ORL", "2026-12-21", "p_dame", "Damian Lillard", "MIL", "ORL", minutes=34.0, fgm=8, fga=17, fg3m=4, fg3a=9, ftm=4, fta=4, oreb=0, dreb=4, assists=7, steals=1, blocks=0, turnovers=2, plus_minus=8),
    ]

    return prior_games, prior_boxes


def _build_clutch_pbp() -> list[PlayByPlayEvent]:
    """Deterministic clutch play-by-play sequences (Q4 <= 5:00 and OT) for all 5 flagship games."""
    events: list[PlayByPlayEvent] = []

    # Game 1: BOS 124 - NYK 121 (OT) -> Boston 11-2 closing run in OT from 113-119 to 124-121
    g1 = "20261223_BOS_NYK"
    g1_plays = [
        (1, 4, "01:45", "NYK", "Jalen Brunson", "Jalen Brunson makes 14-foot pullup jumper", 107, 108, True),
        (2, 4, "01:12", "BOS", "Jayson Tatum", "Jayson Tatum makes driving layup", 109, 108, True),
        (3, 4, "00:44", "NYK", "Karl-Anthony Towns", "Karl-Anthony Towns makes 26-foot 3PT jumper (Brunson assist)", 109, 111, True),
        (4, 4, "00:19", "BOS", "Jaylen Brown", "Jaylen Brown makes turnaround fadeaway jumper to tie", 111, 111, True),
        (5, 4, "00:02", "NYK", "Jalen Brunson", "Jalen Brunson misses 18-foot jumper (End of Q4)", 111, 111, False),
        # OT starts 111-111
        (6, 5, "04:25", "NYK", "Jalen Brunson", "Jalen Brunson makes 12-foot floating jumper", 111, 113, True),
        (7, 5, "03:55", "NYK", "Karl-Anthony Towns", "Karl-Anthony Towns makes 25-foot 3PT jumper", 111, 116, True),
        (8, 5, "03:30", "BOS", "Jayson Tatum", "Jayson Tatum makes driving finger roll layup", 113, 116, True),
        (9, 5, "03:02", "NYK", "Mikal Bridges", "Mikal Bridges makes corner 3PT jumper (Brunson assist)", 113, 119, True),
        # BOS 11-2 OT run begins (113-119 -> 124-121)
        (10, 5, "02:40", "BOS", "Jayson Tatum", "Jayson Tatum makes 27-foot step-back 3PT jumper", 116, 119, True),
        (11, 5, "02:05", "BOS", "Jaylen Brown", "Jaylen Brown makes driving dunk (White assist)", 118, 119, True),
        (12, 5, "01:34", "NYK", "Jalen Brunson", "Jalen Brunson makes driving floater in the lane", 118, 121, True),
        (13, 5, "01:12", "BOS", "Jayson Tatum", "Jayson Tatum makes 26-foot 3PT jumper to tie at 121", 121, 121, True),
        (14, 5, "00:41", "BOS", "Derrick White", "Derrick White makes 24-foot corner 3PT jumper (Tatum assist)", 124, 121, True),
        (15, 5, "00:08", "NYK", "Jalen Brunson", "Jalen Brunson misses 26-foot 3PT jumper; Al Horford defensive rebound", 124, 121, False),
    ]
    for seq, per, clk, tm, pl, desc, hs, as_, sc in g1_plays:
        events.append(PlayByPlayEvent(game_id=g1, sequence=seq, period=per, clock=clk, team=tm, player_name=pl, description=desc, home_score=hs, away_score=as_, is_scoring_play=sc, is_clutch=True))

    # Game 2: DEN 118 - LAL 112 -> Jokic-Murray two-man game 10-3 closing run (108-109 -> 118-112)
    g2 = "20261223_DEN_LAL"
    g2_plays = [
        (1, 4, "04:18", "DEN", "Aaron Gordon", "Aaron Gordon makes cutting dunk (Jokic assist)", 108, 105, True),
        (2, 4, "03:52", "LAL", "LeBron James", "LeBron James makes driving layup", 108, 107, True),
        (3, 4, "03:28", "LAL", "Anthony Davis", "Anthony Davis makes alley-oop dunk (LeBron assist)", 108, 109, True),
        # DEN 10-3 closing run (unique max net +7)
        (4, 4, "02:58", "DEN", "Nikola Jokic", "Nikola Jokic makes 25-foot 3PT jumper off pick-and-pop (Murray assist)", 111, 109, True),
        (5, 4, "02:21", "DEN", "Jamal Murray", "Jamal Murray makes 18-foot pullup jumper off Jokic screen", 113, 109, True),
        (6, 4, "01:52", "LAL", "LeBron James", "LeBron James makes 26-foot 3PT jumper", 113, 112, True),
        (7, 4, "01:18", "DEN", "Nikola Jokic", "Nikola Jokic makes hook shot in the paint", 115, 112, True),
        (8, 4, "00:46", "LAL", "Anthony Davis", "Anthony Davis misses 14-foot turnaround jumper; Jokic rebound", 115, 112, False),
        (9, 4, "00:24", "DEN", "Jamal Murray", "Jamal Murray makes 25-foot 3PT dagger off Jokic handoff", 118, 112, True),
    ]
    for seq, per, clk, tm, pl, desc, hs, as_, sc in g2_plays:
        events.append(PlayByPlayEvent(game_id=g2, sequence=seq, period=per, clock=clk, team=tm, player_name=pl, description=desc, home_score=hs, away_score=as_, is_scoring_play=sc, is_clutch=True))

    # Game 3: SAS 109 - OKC 115 -> OKC 10-2 closing run (107-105 -> 109-115)
    g3 = "20261223_SAS_OKC"
    g3_plays = [
        (1, 4, "04:12", "SAS", "Victor Wembanyama", "Victor Wembanyama blocks Shai Gilgeous-Alexander driving layup", 104, 105, False),
        (2, 4, "03:48", "SAS", "Victor Wembanyama", "Victor Wembanyama makes 27-foot 3PT jumper (Fox assist)", 107, 105, True),
        # OKC 10-2 closing run
        (3, 4, "03:15", "OKC", "Shai Gilgeous-Alexander", "Shai Gilgeous-Alexander makes 15-foot step-back jumper", 107, 107, True),
        (4, 4, "02:40", "OKC", "Jalen Williams", "Jalen Williams makes 25-foot 3PT jumper (SGA assist)", 107, 110, True),
        (5, 4, "02:05", "SAS", "De'Aaron Fox", "De'Aaron Fox makes driving finger roll layup", 109, 110, True),
        (6, 4, "01:32", "OKC", "Shai Gilgeous-Alexander", "Shai Gilgeous-Alexander steals pass and scores fastbreak dunk", 109, 112, True),
        (7, 4, "00:54", "OKC", "Shai Gilgeous-Alexander", "Shai Gilgeous-Alexander makes free throw 1 of 2", 109, 113, True),
        (8, 4, "00:54", "OKC", "Shai Gilgeous-Alexander", "Shai Gilgeous-Alexander makes free throw 2 of 2", 109, 114, True),
        (9, 4, "00:18", "OKC", "Jalen Williams", "Jalen Williams makes free throw 1 of 1 to seal 10-2 run", 109, 115, True),
    ]
    for seq, per, clk, tm, pl, desc, hs, as_, sc in g3_plays:
        events.append(PlayByPlayEvent(game_id=g3, sequence=seq, period=per, clock=clk, team=tm, player_name=pl, description=desc, home_score=hs, away_score=as_, is_scoring_play=sc, is_clutch=True))

    # Game 4: DAL 128 - GSW 120 -> Dallas 9-2 closing run (119-118 -> 128-120)
    g4 = "20261223_DAL_GSW"
    g4_plays = [
        (1, 4, "03:45", "GSW", "Stephen Curry", "Stephen Curry makes 28-foot 3PT jumper off Draymond screen", 119, 118, True),
        (2, 4, "03:10", "DAL", "Luka Doncic", "Luka Doncic makes 27-foot step-back 3PT jumper", 122, 118, True),
        (3, 4, "02:35", "GSW", "Jimmy Butler", "Jimmy Butler makes driving layup", 122, 120, True),
        (4, 4, "01:58", "DAL", "Kyrie Irving", "Kyrie Irving makes 16-foot fadeaway jumper", 124, 120, True),
        (5, 4, "01:14", "DAL", "Luka Doncic", "Luka Doncic makes driving floater in the paint", 126, 120, True),
        (6, 4, "00:32", "DAL", "Luka Doncic", "Luka Doncic makes free throw 1 of 2", 127, 120, True),
        (7, 4, "00:32", "DAL", "Luka Doncic", "Luka Doncic makes free throw 2 of 2", 128, 120, True),
    ]
    for seq, per, clk, tm, pl, desc, hs, as_, sc in g4_plays:
        events.append(PlayByPlayEvent(game_id=g4, sequence=seq, period=per, clock=clk, team=tm, player_name=pl, description=desc, home_score=hs, away_score=as_, is_scoring_play=sc, is_clutch=True))

    # Game 5: MIL 114 - PHI 104 -> Milwaukee 8-2 closing run (106-102 -> 114-104)
    g5 = "20261223_MIL_PHI"
    g5_plays = [
        (1, 4, "03:50", "PHI", "Tyrese Maxey", "Tyrese Maxey makes 26-foot 3PT jumper to cut lead to 4", 106, 102, True),
        (2, 4, "03:14", "MIL", "Giannis Antetokounmpo", "Giannis Antetokounmpo makes driving dunk (Lillard assist)", 108, 102, True),
        (3, 4, "02:39", "PHI", "Paul George", "Paul George makes 17-foot pullup jumper", 108, 104, True),
        (4, 4, "01:58", "MIL", "Damian Lillard", "Damian Lillard makes 28-foot 3PT jumper", 111, 104, True),
        (5, 4, "01:12", "MIL", "Giannis Antetokounmpo", "Giannis Antetokounmpo makes driving layup and-one", 113, 104, True),
        (6, 4, "01:12", "MIL", "Giannis Antetokounmpo", "Giannis Antetokounmpo makes free throw 1 of 1", 114, 104, True),
    ]
    for seq, per, clk, tm, pl, desc, hs, as_, sc in g5_plays:
        events.append(PlayByPlayEvent(game_id=g5, sequence=seq, period=per, clock=clk, team=tm, player_name=pl, description=desc, home_score=hs, away_score=as_, is_scoring_play=sc, is_clutch=True))

    return events


def _build_eval_corpus() -> list[CorpusDocument]:
    d = FLAGSHIP_DATE
    return [
        CorpusDocument(
            doc_id="recap_bos_nyk_20261223",
            doc_type="recap",
            game_date=d,
            teams=["BOS", "NYK"],
            players=["Jayson Tatum", "Jaylen Brown", "Jalen Brunson", "Karl-Anthony Towns", "Derrick White"],
            title="Celtics survive Knicks 124-121 in overtime behind Tatum's 38 and an 11-2 OT surge",
            text=(
                "Boston outlasted New York 124-121 in an overtime thriller featuring 14 lead changes at TD Garden. "
                "Jayson Tatum led all scorers with 38 points, 9 rebounds, and 6 assists on 5-of-10 three-point shooting, "
                "while Jaylen Brown added 27 points. Trailing 119-113 midway through overtime, Boston ignited an 11-2 closing run "
                "capped by Derrick White's corner three off a Tatum kick-out with 41 seconds remaining. "
                "Jalen Brunson poured in 36 points and 8 assists and Karl-Anthony Towns posted 24 points and 13 rebounds for New York. "
                "Coach Joe Mazzulla praised Boston's spacing and composure: 'When we trust the extra pass in overtime, our shot quality wins out.'"
            ),
            source="espn",
        ),
        CorpusDocument(
            doc_id="recap_den_lal_20261223",
            doc_type="recap",
            game_date=d,
            teams=["DEN", "LAL"],
            players=["Nikola Jokic", "Jamal Murray", "LeBron James", "Anthony Davis"],
            title="Jokic's 31-14-11 triple-double powers Nuggets past Lakers 118-112",
            text=(
                "Nikola Jokic recorded another clinical triple-double with 31 points, 14 rebounds, and 11 assists on 68.4% True Shooting "
                "as Denver defeated Los Angeles 118-112. Jamal Murray chipped in 24 points and 7 assists, sealing the win with a step-back three "
                "off a Jokic dribble handoff during Denver's decisive 10-3 closing run in the final three minutes. "
                "LeBron James finished with 28 points, 8 rebounds, and 9 assists while Anthony Davis tallied 26 points and 12 rebounds for the Lakers."
            ),
            source="espn",
        ),
        CorpusDocument(
            doc_id="recap_sas_okc_20261223",
            doc_type="recap",
            game_date=d,
            teams=["SAS", "OKC"],
            players=["Shai Gilgeous-Alexander", "Jalen Williams", "Victor Wembanyama", "De'Aaron Fox"],
            title="Thunder close on 10-2 run behind SGA's 34 to spoil Wembanyama's 6-block night",
            text=(
                "Shai Gilgeous-Alexander scored 34 points with 6 assists and 3 steals as Oklahoma City rallied past San Antonio 115-109. "
                "Jalen Williams added 23 points and knocked down a pivotal go-ahead three during OKC's 10-2 closing run over the final 3:15. "
                "Victor Wembanyama was electric for the Spurs with 29 points, 12 rebounds, 6 blocks, and 4-of-9 shooting from deep, "
                "supported by De'Aaron Fox with 21 points and 8 assists, but San Antonio committed three costly late turnovers against OKC's ball pressure."
            ),
            source="espn",
        ),
        CorpusDocument(
            doc_id="recap_dal_gsw_20261223",
            doc_type="recap",
            game_date=d,
            teams=["DAL", "GSW"],
            players=["Luka Doncic", "Kyrie Irving", "Stephen Curry", "Jimmy Butler"],
            title="Luka Doncic explodes for 41-10-9 as Mavericks outlast Warriors 128-120",
            text=(
                "Luka Doncic narrowly missed a 40-point triple-double with 41 points, 10 rebounds, and 9 assists on 6-of-12 three-point shooting "
                "to lift Dallas past Golden State 128-120. Kyrie Irving added 25 points and 6 assists, helping the Mavericks close on a 9-2 run. "
                "Stephen Curry drilled 7-of-14 threes for 33 points and Jimmy Butler contributed 22 points and 7 rebounds in the loss."
            ),
            source="espn",
        ),
        CorpusDocument(
            doc_id="recap_mil_phi_20261223",
            doc_type="recap",
            game_date=d,
            teams=["MIL", "PHI"],
            players=["Giannis Antetokounmpo", "Damian Lillard", "Tyrese Maxey", "Joel Embiid"],
            title="Giannis scores 35 with 15 boards as Bucks upset Embiid-less 76ers 114-104",
            text=(
                "Giannis Antetokounmpo controlled the paint with 35 points, 15 rebounds, and 5 assists while Damian Lillard added 24 points and 8 assists "
                "in Milwaukee's 114-104 upset win over Philadelphia. Without Joel Embiid in the lineup, the Sixers leaned heavily on Tyrese Maxey, "
                "who scored 31 points and 7 assists, and Paul George with 22 points, but Philadelphia could not match Milwaukee's interior scoring."
            ),
            source="espn",
        ),
        CorpusDocument(
            doc_id="injury_embiid_20261223",
            doc_type="injury",
            game_date=d,
            teams=["PHI", "MIL"],
            players=["Joel Embiid"],
            title="Injury Report: Joel Embiid ruled OUT vs Milwaukee (left knee swelling management)",
            text=(
                "Philadelphia 76ers center Joel Embiid was officially ruled OUT for the December 23 game against the Milwaukee Bucks "
                "due to left knee swelling management. Head coach Nick Nurse noted the decision was precautionary after Embiid experienced "
                "mild post-practice soreness, and the medical staff expects him to be re-evaluated as day-to-day ahead of the Christmas slate. "
                "Andre Drummond started at center in Embiid's absence."
            ),
            source="espn",
        ),
        CorpusDocument(
            doc_id="injury_porzingis_20261223",
            doc_type="injury",
            game_date=d,
            teams=["BOS"],
            players=["Kristaps Porzingis", "Al Horford"],
            title="Injury Report: Kristaps Porzingis (right calf tightness) upgraded to PROBABLE for next game",
            text=(
                "Boston Celtics big man Kristaps Porzingis sat out the December 23 overtime win over the New York Knicks with minor right calf tightness, "
                "allowing Al Horford to start at center. Following full participation in shootaround, Boston upgraded Porzingis to PROBABLE "
                "for the upcoming Christmas Day showcase."
            ),
            source="espn",
        ),
        CorpusDocument(
            doc_id="injury_ad_management_20261223",
            doc_type="injury",
            game_date=d,
            teams=["LAL"],
            players=["Anthony Davis", "LeBron James"],
            title="Injury Report: Anthony Davis managing left plantar fasciitis; expected available next game",
            text=(
                "Lakers forward-center Anthony Davis played 37 minutes against Denver despite ongoing left plantar fasciitis management "
                "and finished with 26 points, 12 rebounds, and 3 blocks. Los Angeles continues to list Davis as probable on the injury report "
                "with no structural setbacks reported after the game."
            ),
            source="espn",
        ),
        CorpusDocument(
            doc_id="news_lakers_perimeter_def_20261223",
            doc_type="news",
            game_date=d,
            teams=["LAL", "DEN"],
            players=["Nikola Jokic", "Jamal Murray", "LeBron James", "Anthony Davis"],
            title="JJ Redick breaks down Lakers perimeter defense adjustment against Jokic-Murray two-man game",
            text=(
                "After the 118-112 loss in Denver, Lakers coach JJ Redick pointed directly to late-game perimeter navigation against the Jokic-Murray pick-and-roll: "
                "'We switched aggressively in the third quarter and slowed their rhythm, but in the final three minutes we gave Jamal Murray a half-step "
                "coming off Nikola's dribble handoff and he punished us.' Redick added that Los Angeles will emphasize weak-side tag discipline in film study."
            ),
            source="espn",
        ),
        CorpusDocument(
            doc_id="news_wemby_rim_protection_20261223",
            doc_type="news",
            game_date=d,
            teams=["SAS", "OKC"],
            players=["Victor Wembanyama", "De'Aaron Fox", "Shai Gilgeous-Alexander"],
            title="Victor Wembanyama on 6-block rim protection clinic and closing execution vs Thunder",
            text=(
                "Victor Wembanyama rejected 6 shots and deterred countless drives against Oklahoma City, saying afterward: "
                "'Rim protection is about taking away their first and second reads, not just chasing blocks. Against a guard like Shai Gilgeous-Alexander, "
                "one turnover turns into four points the other way.' Wembanyama praised De'Aaron Fox's pace and said San Antonio's late-game spacing "
                "continues to improve every week."
            ),
            source="espn",
        ),
        CorpusDocument(
            doc_id="news_tatum_mvp_surge_20261223",
            doc_type="news",
            game_date=d,
            teams=["BOS"],
            players=["Jayson Tatum", "Jaylen Brown"],
            title="Jayson Tatum's 5-game surge keeps Boston atop the East with a +12.2 Net Rating",
            text=(
                "With 38 points against New York, Jayson Tatum extended a scorching five-game stretch in which he has elevated both his three-point accuracy "
                "and playmaking. Boston sits first in the Eastern Conference at 23-5 with a league-tying +12.2 Net Rating and a 121.8 Offensive Rating, "
                "driven by elite effective field-goal efficiency and the second-lowest turnover rate in the NBA."
            ),
            source="espn",
        ),
        CorpusDocument(
            doc_id="news_doncic_curry_duel_20261223",
            doc_type="news",
            game_date=d,
            teams=["DAL", "GSW"],
            players=["Luka Doncic", "Kyrie Irving", "Stephen Curry", "Jimmy Butler"],
            title="Film Room: How Dallas's half-court efficiency beat Golden State's three-point barrage",
            text=(
                "Even with Stephen Curry drilling 7 threes for 33 points, Dallas captured the Four Factors battle by pairing Luka Doncic's 41-point "
                "shot-making with superior shooting efficiency and lower turnovers down the stretch. Golden State coach Steve Kerr acknowledged "
                "that fouling Doncic in isolation and giving up second-chance points to Dereck Lively II swung the fourth quarter."
            ),
            source="espn",
        ),
    ]


def build_eval_snapshot(
    db_path: Path = PROJECT_ROOT / "data" / "eval_snapshot.duckdb",
    corpus_path: Path = PROJECT_ROOT / "data" / "eval_corpus.jsonl",
) -> dict[str, int]:
    """Build a 100% deterministic NBA DuckDB warehouse and JSONL corpus for reproducible evals."""
    db_path = Path(db_path)
    corpus_path = Path(corpus_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    corpus_path.parent.mkdir(parents=True, exist_ok=True)

    # Remove existing snapshot DB so rebuilds are strictly deterministic and clean
    if db_path.exists():
        db_path.unlink()
    wal_path = db_path.with_suffix(db_path.suffix + ".wal")
    if wal_path.exists():
        wal_path.unlink()

    flagship_games = _build_flagship_games()
    flagship_boxes = _build_flagship_box_scores()
    prior_games, prior_boxes = _build_prior_history()
    team_analytics = _build_team_analytics()
    season_leaders = _build_season_leaders()
    upcoming_schedule = _build_upcoming_schedule()
    clutch_pbp = _build_clutch_pbp()
    corpus_docs = _build_eval_corpus()

    with NBAWarehouse(db_path=db_path, read_only=False) as wh:
        wh.init_schema()
        n_games = wh.upsert_games(prior_games + flagship_games)
        n_boxes = wh.upsert_box_scores(prior_boxes + flagship_boxes)
        n_teams = wh.upsert_team_analytics(team_analytics)
        n_pbp = wh.upsert_play_by_play(clutch_pbp)
        n_leaders = wh.upsert_season_leaders(season_leaders)
        n_upcoming = wh.upsert_upcoming_schedule(upcoming_schedule)

    with corpus_path.open("w", encoding="utf-8") as fh:
        for doc in corpus_docs:
            fh.write(doc.model_dump_json() + "\n")

    return {
        "games": n_games,
        "flagship_games": len(flagship_games),
        "player_box_scores": n_boxes,
        "team_analytics": n_teams,
        "play_by_play": n_pbp,
        "season_leaders": n_leaders,
        "upcoming_schedule": n_upcoming,
        "corpus_documents": len(corpus_docs),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Build deterministic NBA eval snapshot.")
    parser.add_argument(
        "--db-path",
        type=Path,
        default=PROJECT_ROOT / "data" / "eval_snapshot.duckdb",
        help="Destination DuckDB file path.",
    )
    parser.add_argument(
        "--corpus-path",
        type=Path,
        default=PROJECT_ROOT / "data" / "eval_corpus.jsonl",
        help="Destination JSONL corpus file path.",
    )
    args = parser.parse_args()
    counts = build_eval_snapshot(db_path=args.db_path, corpus_path=args.corpus_path)
    print(json.dumps({"db_path": str(args.db_path), "corpus_path": str(args.corpus_path), "counts": counts}, indent=2))


if __name__ == "__main__":
    main()
