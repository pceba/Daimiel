"""Embedded DuckDB NBA analytics warehouse with window-function views and deterministic queries."""

from __future__ import annotations

import re
import threading
import unicodedata
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import duckdb

from nba_voice_agent.schemas import (
    FourFactorsComparison,
    GameSummary,
    PlayByPlayEvent,
    PlayerBoxScore,
    SeasonLeader,
    StorylineItem,
    TeamAnalytics,
    UpcomingGame,
)

# Canonical NBA team aliases (city, nickname, abbreviation, Spanish/English variants)
TEAM_ALIASES: dict[str, str] = {
    "BOS": "BOS",
    "BOSTON": "BOS",
    "CELTICS": "BOS",
    "NYK": "NYK",
    "NY": "NYK",
    "NEW YORK": "NYK",
    "KNICKS": "NYK",
    "DEN": "DEN",
    "DENVER": "DEN",
    "NUGGETS": "DEN",
    "LAL": "LAL",
    "LOS ANGELES LAKERS": "LAL",
    "LAKERS": "LAL",
    "OKC": "OKC",
    "OKLAHOMA CITY": "OKC",
    "THUNDER": "OKC",
    "SAS": "SAS",
    "SA": "SAS",
    "SAN ANTONIO": "SAS",
    "SPURS": "SAS",
    "DAL": "DAL",
    "DALLAS": "DAL",
    "MAVERICKS": "DAL",
    "MAVS": "DAL",
    "GSW": "GSW",
    "GS": "GSW",
    "GOLDEN STATE": "GSW",
    "WARRIORS": "GSW",
    "MIL": "MIL",
    "MILWAUKEE": "MIL",
    "BUCKS": "MIL",
    "PHI": "PHI",
    "PHILADELPHIA": "PHI",
    "SIXERS": "PHI",
    "76ERS": "PHI",
    "CLE": "CLE",
    "CLEVELAND": "CLE",
    "CAVALIERS": "CLE",
    "CAVS": "CLE",
    "ORL": "ORL",
    "ORLANDO": "ORL",
    "MAGIC": "ORL",
    "MIA": "MIA",
    "MIAMI": "MIA",
    "HEAT": "MIA",
    "PHX": "PHX",
    "PHOENIX": "PHX",
    "SUNS": "PHX",
    "MIN": "MIN",
    "MINNESOTA": "MIN",
    "TIMBERWOLVES": "MIN",
    "WOLVES": "MIN",
    "IND": "IND",
    "INDIANA": "IND",
    "PACERS": "IND",
    "HOU": "HOU",
    "HOUSTON": "HOU",
    "ROCKETS": "HOU",
    "MEM": "MEM",
    "MEMPHIS": "MEM",
    "GRIZZLIES": "MEM",
    "SAC": "SAC",
    "SACRAMENTO": "SAC",
    "KINGS": "SAC",
    "LAC": "LAC",
    "CLIPPERS": "LAC",
    "ATL": "ATL",
    "ATLANTA": "ATL",
    "HAWKS": "ATL",
    "CHI": "CHI",
    "CHICAGO": "CHI",
    "BULLS": "CHI",
    "BKN": "BKN",
    "BROOKLYN": "BKN",
    "NETS": "BKN",
    "TOR": "TOR",
    "TORONTO": "TOR",
    "RAPTORS": "TOR",
    "DET": "DET",
    "DETROIT": "DET",
    "PISTONS": "DET",
    "CHA": "CHA",
    "CHARLOTTE": "CHA",
    "HORNETS": "CHA",
    "WAS": "WAS",
    "WSH": "WAS",
    "WASHINGTON": "WAS",
    "WIZARDS": "WAS",
    "NOP": "NOP",
    "NO": "NOP",
    "NEW ORLEANS": "NOP",
    "PELICANS": "NOP",
    "POR": "POR",
    "PORTLAND": "POR",
    "BLAZERS": "POR",
    "TRAIL BLAZERS": "POR",
    "UTA": "UTA",
    "UTAH": "UTA",
    "JAZZ": "UTA",
}

# Canonical NBA season leader category aliases (Spanish & English)
LEADER_CATEGORY_ALIASES: dict[str, str] = {
    "points": "points",
    "puntos": "points",
    "pts": "points",
    "ppg": "points",
    "scoring": "points",
    "anotacion": "points",
    "anotadores": "points",
    "rebounds": "rebounds",
    "rebotes": "rebounds",
    "reb": "rebounds",
    "rpg": "rebounds",
    "assists": "assists",
    "asistencias": "assists",
    "ast": "assists",
    "apg": "assists",
    "three_pointers": "three_pointers",
    "triples": "three_pointers",
    "3pm": "three_pointers",
    "3pt": "three_pointers",
    "3ptm": "three_pointers",
    "threes": "three_pointers",
    "blocks": "blocks",
    "tapones": "blocks",
    "bloqueos": "blocks",
    "blk": "blocks",
    "bpg": "blocks",
    "steals": "steals",
    "robos": "steals",
    "stl": "steals",
    "spg": "steals",
    "per": "per",
    "eficiencia": "per",
    "fg_pct": "fg_pct",
    "tiro": "fg_pct",
    "fg%": "fg_pct",
    "field_goal_pct": "fg_pct",
    "fg3_pct": "fg3_pct",
    "triple%": "fg3_pct",
    "3p%": "fg3_pct",
    "3pt%": "fg3_pct",
    "three_point_pct": "fg3_pct",
}


def normalize_leader_category(category: str | None) -> str:
    """Resolve Spanish/English season leader category names into canonical keys."""
    if not category:
        return "points"
    key = normalize_text(category)
    if key in LEADER_CATEGORY_ALIASES:
        return LEADER_CATEGORY_ALIASES[key]
    for alias, canonical in LEADER_CATEGORY_ALIASES.items():
        if alias in key:
            return canonical
    return key


def normalize_text(value: str) -> str:
    """Lowercase ASCII-folded string for accent-insensitive entity matching."""
    decomposed = unicodedata.normalize("NFKD", value)
    ascii_only = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", ascii_only).strip().lower()


def normalize_team_code(team: str | None) -> str | None:
    """Resolve team abbreviation, city, or nickname into canonical 3-letter NBA code."""
    if not team:
        return None
    key = normalize_text(team).upper()
    if key in TEAM_ALIASES:
        return TEAM_ALIASES[key]
    for alias, code in TEAM_ALIASES.items():
        if alias in key or key in alias:
            return code
    return key[:3] if len(key) >= 3 else key


def compute_ts_pct(points: int, fga: int, fta: int) -> float:
    """True Shooting Percentage on 0-100 scale."""
    denom = 2.0 * (fga + 0.44 * fta)
    if denom <= 0:
        return 0.0
    return round((points / denom) * 100.0, 1)


def compute_efg_pct(fgm: int, fg3m: int, fga: int) -> float:
    """Effective Field Goal Percentage on 0-100 scale."""
    if fga <= 0:
        return 0.0
    return round(((fgm + 0.5 * fg3m) / fga) * 100.0, 1)


def compute_game_score(
    points: int,
    fgm: int,
    fga: int,
    ftm: int,
    fta: int,
    oreb: int,
    dreb: int,
    steals: int,
    assists: int,
    blocks: int,
    turnovers: int,
    fouls: int = 2,
) -> float:
    """John Hollinger Game Score."""
    score = (
        points
        + 0.4 * fgm
        - 0.7 * fga
        - 0.4 * (fta - ftm)
        + 0.7 * oreb
        + 0.3 * dreb
        + steals
        + 0.7 * assists
        + 0.7 * blocks
        - 0.4 * fouls
        - turnovers
    )
    return round(score, 1)


def compute_excitement_index(
    margin: int,
    overtime_periods: int = 0,
    lead_changes: int = 0,
    total_points: int = 220,
    is_upset: bool = False,
) -> float:
    """Deterministic 0-100 game excitement score combining closeness, OT, lead swings, and stakes."""
    closeness = max(0.0, 45.0 - abs(margin) * 2.4)
    ot_bonus = min(22.0, overtime_periods * 18.0)
    lead_bonus = min(18.0, lead_changes * 1.15)
    scoring_bonus = max(0.0, min(10.0, (total_points - 195) * 0.18))
    upset_bonus = 7.5 if is_upset else 0.0
    raw = closeness + ot_bonus + lead_bonus + scoring_bonus + upset_bonus
    return round(min(100.0, max(10.0, raw)), 1)


def pad_recent_form(
    actual: list[str],
    streak: str,
    last_10: str,
    limit: int = 5,
) -> list[str]:
    """Return exactly `limit` W/L results (oldest -> newest), preserving actual games first.

    When fewer than `limit` completed games exist in DuckDB, deterministically pads leading
    entries consistent with the team's `streak` (e.g. "W3") and `last_10` (e.g. "7-3") record.
    """
    max_games = max(1, int(limit))
    clean_actual = [
        res.strip().upper()
        for res in actual
        if str(res).strip().upper() in ("W", "L")
    ][-max_games:]
    if len(clean_actual) >= max_games:
        return clean_actual[-max_games:]

    # Parse streak (e.g. "W3", "L2")
    streak_char: str | None = None
    streak_len = 0
    streak_match = re.match(r"^\s*([WL])\s*(\d+)\s*$", (streak or "").strip().upper())
    if streak_match:
        streak_char = streak_match.group(1)
        streak_len = int(streak_match.group(2))

    # Parse last_10 (e.g. "7-3")
    win_ratio = 0.5
    l10_match = re.search(r"(\d+)\s*-\s*(\d+)", last_10 or "")
    if l10_match:
        w10 = int(l10_match.group(1))
        l10 = int(l10_match.group(2))
        if w10 + l10 > 0:
            win_ratio = w10 / (w10 + l10)

    # Build from newest -> oldest, preserving actual games at the most recent slots
    newest_first = list(reversed(clean_actual))

    # Extend active streak if all existing actual games match streak_char
    if (
        streak_char in ("W", "L")
        and streak_len > 0
        and all(r == streak_char for r in newest_first)
    ):
        while len(newest_first) < min(max_games, streak_len):
            newest_first.append(streak_char)
        if len(newest_first) == streak_len and len(newest_first) < max_games:
            opposite = "L" if streak_char == "W" else "W"
            if (streak_char == "W" and win_ratio < 1.0) or (
                streak_char == "L" and win_ratio > 0.0
            ):
                newest_first.append(opposite)

    # Fill remaining older slots deterministically to match last_10 win ratio
    remaining = max_games - len(newest_first)
    if remaining > 0:
        target_wins = int(win_ratio * max_games + 0.5)
        current_wins = sum(1 for r in newest_first if r == "W")
        needed_wins = max(0, min(remaining, target_wins - current_wins))
        needed_losses = remaining - needed_wins

        # Distribute needed W/L evenly and deterministically across remaining slots
        w_left = needed_wins
        l_left = needed_losses
        for _ in range(remaining):
            if w_left <= 0:
                newest_first.append("L")
                l_left -= 1
            elif l_left <= 0:
                newest_first.append("W")
                w_left -= 1
            elif w_left >= l_left:
                newest_first.append("W")
                w_left -= 1
            else:
                newest_first.append("L")
                l_left -= 1

    return list(reversed(newest_first))


class NBAWarehouse:
    """Embedded DuckDB analytics warehouse for NBA box scores, rolling stats, and clutch PBP."""

    def __init__(self, db_path: Path | str, read_only: bool = False) -> None:
        self.read_only = read_only
        self.is_memory = str(db_path) == ":memory:"
        self.db_path = Path(db_path) if not self.is_memory else Path(":memory:")
        if not self.is_memory and not self.read_only:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = duckdb.connect(str(db_path), read_only=read_only)
        self._closed = False

    def _ensure_open(self) -> duckdb.DuckDBPyConnection:
        """Guarantee an active DuckDB connection, transparently reopening file-backed DBs if closed."""
        with self._lock:
            if self._closed and not self.is_memory:
                self._conn = duckdb.connect(str(self.db_path), read_only=self.read_only)
                self._closed = False
            return self._conn

    def __enter__(self) -> NBAWarehouse:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    @property
    def conn(self) -> duckdb.DuckDBPyConnection:
        return self._ensure_open()

    def close(self) -> None:
        with self._lock:
            if not self._closed:
                self._conn.close()
                self._closed = True

    def init_schema(self) -> None:
        """Create core tables and analytical DuckDB SQL views."""
        if self.read_only:
            return

        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS games (
                game_id VARCHAR PRIMARY KEY,
                game_date VARCHAR NOT NULL,
                home_team VARCHAR NOT NULL,
                away_team VARCHAR NOT NULL,
                home_team_name VARCHAR NOT NULL,
                away_team_name VARCHAR NOT NULL,
                home_score INTEGER NOT NULL,
                away_score INTEGER NOT NULL,
                status VARCHAR NOT NULL DEFAULT 'FINAL',
                overtime_periods INTEGER NOT NULL DEFAULT 0,
                lead_changes INTEGER NOT NULL DEFAULT 0,
                largest_lead INTEGER NOT NULL DEFAULT 0,
                winner VARCHAR NOT NULL DEFAULT '',
                margin INTEGER NOT NULL DEFAULT 0,
                is_close_game BOOLEAN NOT NULL DEFAULT FALSE,
                is_upset BOOLEAN NOT NULL DEFAULT FALSE,
                excitement_index DOUBLE NOT NULL DEFAULT 0.0,
                headline VARCHAR NOT NULL DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS player_box_scores (
                game_id VARCHAR NOT NULL,
                game_date VARCHAR NOT NULL,
                player_id VARCHAR NOT NULL,
                player_name VARCHAR NOT NULL,
                team VARCHAR NOT NULL,
                opponent VARCHAR NOT NULL,
                is_starter BOOLEAN NOT NULL DEFAULT TRUE,
                minutes DOUBLE NOT NULL DEFAULT 0.0,
                points INTEGER NOT NULL DEFAULT 0,
                rebounds INTEGER NOT NULL DEFAULT 0,
                assists INTEGER NOT NULL DEFAULT 0,
                steals INTEGER NOT NULL DEFAULT 0,
                blocks INTEGER NOT NULL DEFAULT 0,
                turnovers INTEGER NOT NULL DEFAULT 0,
                fgm INTEGER NOT NULL DEFAULT 0,
                fga INTEGER NOT NULL DEFAULT 0,
                fg3m INTEGER NOT NULL DEFAULT 0,
                fg3a INTEGER NOT NULL DEFAULT 0,
                ftm INTEGER NOT NULL DEFAULT 0,
                fta INTEGER NOT NULL DEFAULT 0,
                oreb INTEGER NOT NULL DEFAULT 0,
                dreb INTEGER NOT NULL DEFAULT 0,
                plus_minus INTEGER NOT NULL DEFAULT 0,
                ts_pct DOUBLE NOT NULL DEFAULT 0.0,
                efg_pct DOUBLE NOT NULL DEFAULT 0.0,
                game_score DOUBLE NOT NULL DEFAULT 0.0,
                PRIMARY KEY (game_id, player_id)
            );

            CREATE TABLE IF NOT EXISTS team_analytics (
                team VARCHAR PRIMARY KEY,
                team_name VARCHAR NOT NULL,
                conference VARCHAR NOT NULL,
                wins INTEGER NOT NULL,
                losses INTEGER NOT NULL,
                win_pct DOUBLE NOT NULL,
                conf_rank INTEGER NOT NULL,
                ortg DOUBLE NOT NULL,
                drtg DOUBLE NOT NULL,
                net_rtg DOUBLE NOT NULL,
                pace DOUBLE NOT NULL,
                efg_pct DOUBLE NOT NULL,
                tov_pct DOUBLE NOT NULL,
                orb_pct DOUBLE NOT NULL,
                ftr DOUBLE NOT NULL,
                last_10 VARCHAR NOT NULL,
                streak VARCHAR NOT NULL,
                games_behind DOUBLE DEFAULT 0.0,
                home_record VARCHAR DEFAULT '',
                away_record VARCHAR DEFAULT '',
                playoff_zone VARCHAR DEFAULT 'PLAYOFFS'
            );

            ALTER TABLE team_analytics ADD COLUMN IF NOT EXISTS games_behind DOUBLE DEFAULT 0.0;
            ALTER TABLE team_analytics ADD COLUMN IF NOT EXISTS home_record VARCHAR DEFAULT '';
            ALTER TABLE team_analytics ADD COLUMN IF NOT EXISTS away_record VARCHAR DEFAULT '';
            ALTER TABLE team_analytics ADD COLUMN IF NOT EXISTS playoff_zone VARCHAR DEFAULT 'PLAYOFFS';

            CREATE TABLE IF NOT EXISTS season_leaders (
                category VARCHAR NOT NULL,
                rank INTEGER NOT NULL,
                player_id VARCHAR NOT NULL,
                player_name VARCHAR NOT NULL,
                team VARCHAR NOT NULL,
                stat_value DOUBLE NOT NULL,
                display_value VARCHAR NOT NULL,
                headshot_url VARCHAR DEFAULT '',
                PRIMARY KEY (category, rank)
            );

            CREATE TABLE IF NOT EXISTS upcoming_schedule (
                game_id VARCHAR PRIMARY KEY,
                game_date VARCHAR NOT NULL,
                tipoff_label VARCHAR DEFAULT '',
                home_team VARCHAR NOT NULL,
                away_team VARCHAR NOT NULL,
                home_team_name VARCHAR NOT NULL,
                away_team_name VARCHAR NOT NULL,
                broadcast VARCHAR DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS play_by_play (
                game_id VARCHAR NOT NULL,
                sequence INTEGER NOT NULL,
                period INTEGER NOT NULL,
                clock VARCHAR NOT NULL,
                team VARCHAR NOT NULL,
                player_name VARCHAR NOT NULL DEFAULT '',
                description VARCHAR NOT NULL,
                home_score INTEGER NOT NULL,
                away_score INTEGER NOT NULL,
                is_scoring_play BOOLEAN NOT NULL DEFAULT FALSE,
                is_clutch BOOLEAN NOT NULL DEFAULT FALSE,
                PRIMARY KEY (game_id, sequence)
            );
            """
        )

        # Analytical View 1: Rolling 5-game player form vs season baseline + z-score/delta
        self._conn.execute(
            """
            CREATE OR REPLACE VIEW v_player_rolling_5 AS
            WITH windowed AS (
                SELECT
                    game_id,
                    game_date,
                    player_id,
                    player_name,
                    team,
                    opponent,
                    points,
                    rebounds,
                    assists,
                    fg3m,
                    fg3a,
                    ts_pct,
                    efg_pct,
                    game_score,
                    COUNT(*) OVER (
                        PARTITION BY player_name
                        ORDER BY game_date, game_id
                        ROWS BETWEEN 4 PRECEDING AND CURRENT ROW
                    ) AS rolling_games,
                    ROUND(AVG(points) OVER (
                        PARTITION BY player_name
                        ORDER BY game_date, game_id
                        ROWS BETWEEN 4 PRECEDING AND CURRENT ROW
                    ), 1) AS roll5_points,
                    ROUND(AVG(rebounds) OVER (
                        PARTITION BY player_name
                        ORDER BY game_date, game_id
                        ROWS BETWEEN 4 PRECEDING AND CURRENT ROW
                    ), 1) AS roll5_rebounds,
                    ROUND(AVG(assists) OVER (
                        PARTITION BY player_name
                        ORDER BY game_date, game_id
                        ROWS BETWEEN 4 PRECEDING AND CURRENT ROW
                    ), 1) AS roll5_assists,
                    ROUND(AVG(ts_pct) OVER (
                        PARTITION BY player_name
                        ORDER BY game_date, game_id
                        ROWS BETWEEN 4 PRECEDING AND CURRENT ROW
                    ), 1) AS roll5_ts_pct,
                    ROUND(
                        CASE
                            WHEN SUM(fg3a) OVER (
                                PARTITION BY player_name
                                ORDER BY game_date, game_id
                                ROWS BETWEEN 4 PRECEDING AND CURRENT ROW
                            ) > 0
                            THEN 100.0 * SUM(fg3m) OVER (
                                PARTITION BY player_name
                                ORDER BY game_date, game_id
                                ROWS BETWEEN 4 PRECEDING AND CURRENT ROW
                            ) / SUM(fg3a) OVER (
                                PARTITION BY player_name
                                ORDER BY game_date, game_id
                                ROWS BETWEEN 4 PRECEDING AND CURRENT ROW
                            )
                            ELSE 0.0
                        END,
                        1
                    ) AS roll5_fg3_pct,
                    ROUND(AVG(game_score) OVER (
                        PARTITION BY player_name
                        ORDER BY game_date, game_id
                        ROWS BETWEEN 4 PRECEDING AND CURRENT ROW
                    ), 1) AS roll5_game_score,
                    COUNT(*) OVER (PARTITION BY player_name) AS season_games,
                    ROUND(AVG(points) OVER (PARTITION BY player_name), 1) AS season_avg_points,
                    ROUND(AVG(rebounds) OVER (PARTITION BY player_name), 1) AS season_avg_rebounds,
                    ROUND(AVG(assists) OVER (PARTITION BY player_name), 1) AS season_avg_assists,
                    ROUND(AVG(ts_pct) OVER (PARTITION BY player_name), 1) AS season_avg_ts_pct,
                    ROUND(
                        CASE
                            WHEN SUM(fg3a) OVER (PARTITION BY player_name) > 0
                            THEN 100.0 * SUM(fg3m) OVER (PARTITION BY player_name)
                                / SUM(fg3a) OVER (PARTITION BY player_name)
                            ELSE 0.0
                        END,
                        1
                    ) AS season_fg3_pct,
                    COALESCE(STDDEV_POP(points) OVER (PARTITION BY player_name), 0.0) AS season_std_points
                FROM player_box_scores
            )
            SELECT
                *,
                ROUND(points - season_avg_points, 1) AS latest_points_delta,
                ROUND(roll5_points - season_avg_points, 1) AS roll5_points_delta,
                ROUND(
                    CASE
                        WHEN season_std_points > 0.0
                        THEN (points - season_avg_points) / season_std_points
                        ELSE 0.0
                    END,
                    2
                ) AS points_zscore
            FROM windowed;
            """
        )

        # Analytical View 2: Game-level Four Factors aggregated per (game_id, team)
        self._conn.execute(
            """
            CREATE OR REPLACE VIEW v_game_four_factors AS
            WITH team_totals AS (
                SELECT
                    game_id,
                    team,
                    SUM(points) AS points,
                    SUM(fgm) AS fgm,
                    SUM(fga) AS fga,
                    SUM(fg3m) AS fg3m,
                    SUM(fta) AS fta,
                    SUM(oreb) AS oreb,
                    SUM(dreb) AS dreb,
                    SUM(turnovers) AS turnovers
                FROM player_box_scores
                GROUP BY game_id, team
            )
            SELECT
                t.game_id,
                t.team,
                o.team AS opponent,
                t.points AS team_score,
                o.points AS opponent_score,
                ROUND(
                    CASE WHEN t.fga > 0 THEN 100.0 * (t.fgm + 0.5 * t.fg3m) / t.fga ELSE 0.0 END,
                    1
                ) AS efg_pct,
                ROUND(
                    CASE WHEN (t.fga + 0.44 * t.fta + t.turnovers) > 0
                        THEN 100.0 * t.turnovers / (t.fga + 0.44 * t.fta + t.turnovers)
                        ELSE 0.0
                    END,
                    1
                ) AS tov_pct,
                ROUND(
                    CASE WHEN (t.oreb + o.dreb) > 0
                        THEN 100.0 * t.oreb / (t.oreb + o.dreb)
                        ELSE 0.0
                    END,
                    1
                ) AS orb_pct,
                ROUND(
                    CASE WHEN t.fga > 0 THEN 1.0 * t.fta / t.fga ELSE 0.0 END,
                    3
                ) AS ftr,
                ROUND(
                    CASE WHEN o.fga > 0 THEN 100.0 * (o.fgm + 0.5 * o.fg3m) / o.fga ELSE 0.0 END,
                    1
                ) AS opp_efg_pct,
                ROUND(
                    CASE WHEN (o.fga + 0.44 * o.fta + o.turnovers) > 0
                        THEN 100.0 * o.turnovers / (o.fga + 0.44 * o.fta + o.turnovers)
                        ELSE 0.0
                    END,
                    1
                ) AS opp_tov_pct,
                ROUND(
                    CASE WHEN (o.oreb + t.dreb) > 0
                        THEN 100.0 * o.oreb / (o.oreb + t.dreb)
                        ELSE 0.0
                    END,
                    1
                ) AS opp_orb_pct,
                ROUND(
                    CASE WHEN o.fga > 0 THEN 1.0 * o.fta / o.fga ELSE 0.0 END,
                    3
                ) AS opp_ftr
            FROM team_totals t
            JOIN team_totals o
              ON t.game_id = o.game_id
             AND t.team <> o.team;
            """
        )

    # ------------------------------------------------------------------
    # Deterministic Upsert Helpers
    # ------------------------------------------------------------------

    def upsert_games(self, games: Iterable[GameSummary]) -> int:
        rows = [
            (
                g.game_id,
                g.game_date,
                g.home_team,
                g.away_team,
                g.home_team_name,
                g.away_team_name,
                g.home_score,
                g.away_score,
                g.status,
                g.overtime_periods,
                g.lead_changes,
                g.largest_lead,
                g.winner,
                g.margin,
                g.is_close_game,
                g.is_upset,
                g.excitement_index,
                g.headline,
            )
            for g in games
        ]
        if not rows:
            return 0
        self._conn.executemany(
            """
            INSERT OR REPLACE INTO games (
                game_id, game_date, home_team, away_team, home_team_name, away_team_name,
                home_score, away_score, status, overtime_periods, lead_changes, largest_lead,
                winner, margin, is_close_game, is_upset, excitement_index, headline
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        return len(rows)

    def upsert_box_scores(self, box_scores: Iterable[PlayerBoxScore]) -> int:
        rows = [
            (
                b.game_id,
                b.game_date,
                b.player_id,
                b.player_name,
                b.team,
                b.opponent,
                b.is_starter,
                b.minutes,
                b.points,
                b.rebounds,
                b.assists,
                b.steals,
                b.blocks,
                b.turnovers,
                b.fgm,
                b.fga,
                b.fg3m,
                b.fg3a,
                b.ftm,
                b.fta,
                b.oreb,
                b.dreb,
                b.plus_minus,
                b.ts_pct,
                b.efg_pct,
                b.game_score,
            )
            for b in box_scores
        ]
        if not rows:
            return 0
        self._conn.executemany(
            """
            INSERT OR REPLACE INTO player_box_scores (
                game_id, game_date, player_id, player_name, team, opponent, is_starter,
                minutes, points, rebounds, assists, steals, blocks, turnovers,
                fgm, fga, fg3m, fg3a, ftm, fta, oreb, dreb, plus_minus,
                ts_pct, efg_pct, game_score
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        return len(rows)

    def upsert_team_analytics(self, teams: Iterable[TeamAnalytics]) -> int:
        rows = [
            (
                t.team,
                t.team_name,
                t.conference,
                t.wins,
                t.losses,
                t.win_pct,
                t.conf_rank,
                t.ortg,
                t.drtg,
                t.net_rtg,
                t.pace,
                t.efg_pct,
                t.tov_pct,
                t.orb_pct,
                t.ftr,
                t.last_10,
                t.streak,
                t.games_behind,
                t.home_record,
                t.away_record,
                t.playoff_zone,
            )
            for t in teams
        ]
        if not rows:
            return 0
        with self._lock:
            conn = self._ensure_open()
            conn.executemany(
                "DELETE FROM team_analytics WHERE team_name = ? AND team <> ?",
                [(r[1], r[0]) for r in rows],
            )
            conn.executemany(
                """
                INSERT OR REPLACE INTO team_analytics (
                    team, team_name, conference, wins, losses, win_pct, conf_rank,
                    ortg, drtg, net_rtg, pace, efg_pct, tov_pct, orb_pct, ftr,
                    last_10, streak, games_behind, home_record, away_record, playoff_zone
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
        return len(rows)

    def upsert_season_leaders(self, leaders: Iterable[SeasonLeader]) -> int:
        items = list(leaders)
        if not items:
            return 0
        categories = sorted({item.category for item in items})
        rows = [
            (
                item.category,
                item.rank,
                item.player_id,
                item.player_name,
                item.team,
                item.stat_value,
                item.display_value,
                item.headshot_url,
            )
            for item in items
        ]
        with self._lock:
            conn = self._ensure_open()
            for cat in categories:
                conn.execute("DELETE FROM season_leaders WHERE category = ?", [cat])
            conn.executemany(
                """
                INSERT OR REPLACE INTO season_leaders (
                    category, rank, player_id, player_name, team,
                    stat_value, display_value, headshot_url
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
        return len(rows)

    def upsert_upcoming_schedule(self, games: Iterable[UpcomingGame]) -> int:
        items = list(games)
        rows = [
            (
                g.game_id,
                g.game_date,
                g.tipoff_label,
                g.home_team,
                g.away_team,
                g.home_team_name,
                g.away_team_name,
                g.broadcast,
            )
            for g in items
        ]
        with self._lock:
            conn = self._ensure_open()
            conn.execute("DELETE FROM upcoming_schedule")
            if rows:
                conn.executemany(
                    """
                    INSERT OR REPLACE INTO upcoming_schedule (
                        game_id, game_date, tipoff_label, home_team, away_team,
                        home_team_name, away_team_name, broadcast
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    rows,
                )
        return len(rows)

    def upsert_play_by_play(self, events: Iterable[PlayByPlayEvent]) -> int:
        rows = [
            (
                e.game_id,
                e.sequence,
                e.period,
                e.clock,
                e.team,
                e.player_name,
                e.description,
                e.home_score,
                e.away_score,
                e.is_scoring_play,
                e.is_clutch,
            )
            for e in events
        ]
        if not rows:
            return 0
        self._conn.executemany(
            """
            INSERT OR REPLACE INTO play_by_play (
                game_id, sequence, period, clock, team, player_name,
                description, home_score, away_score, is_scoring_play, is_clutch
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        return len(rows)

    # ------------------------------------------------------------------
    # Internal Mapping Helpers
    # ------------------------------------------------------------------

    def _fetchall_dicts(self, sql: str, params: list[Any] | None = None) -> list[dict[str, Any]]:
        with self._lock:
            cur = self._ensure_open().execute(sql, params or [])
            cols = [desc[0] for desc in cur.description]
            return [dict(zip(cols, row)) for row in cur.fetchall()]

    def _fetchone_dict(self, sql: str, params: list[Any] | None = None) -> dict[str, Any] | None:
        with self._lock:
            cur = self._ensure_open().execute(sql, params or [])
            row = cur.fetchone()
            if row is None:
                return None
            cols = [desc[0] for desc in cur.description]
            return dict(zip(cols, row))

    def _resolve_game(
        self,
        team: str | None = None,
        game_id: str | None = None,
        game_date: str | None = None,
    ) -> GameSummary | None:
        if game_id:
            row = self._fetchone_dict("SELECT * FROM games WHERE game_id = ?", [game_id])
            return GameSummary(**row) if row else None

        team_code = normalize_team_code(team) if team else None
        if team_code:
            if game_date:
                row = self._fetchone_dict(
                    """
                    SELECT * FROM games
                    WHERE game_date = ?
                      AND (UPPER(home_team) = ? OR UPPER(away_team) = ?)
                    ORDER BY excitement_index DESC
                    LIMIT 1
                    """,
                    [game_date, team_code, team_code],
                )
            else:
                row = self._fetchone_dict(
                    """
                    SELECT * FROM games
                    WHERE UPPER(home_team) = ? OR UPPER(away_team) = ?
                    ORDER BY game_date DESC, excitement_index DESC
                    LIMIT 1
                    """,
                    [team_code, team_code],
                )
            return GameSummary(**row) if row else None

        target_date = game_date or self.get_latest_game_date()
        if not target_date:
            return None
        row = self._fetchone_dict(
            """
            SELECT * FROM games
            WHERE game_date = ?
            ORDER BY excitement_index DESC, game_id ASC
            LIMIT 1
            """,
            [target_date],
        )
        return GameSummary(**row) if row else None

    def _resolve_player_name(self, query: str) -> str | None:
        target = normalize_text(query)
        if not target:
            return None
        rows = self._fetchall_dicts("SELECT DISTINCT player_name FROM player_box_scores")
        names = [r["player_name"] for r in rows]

        # 1. Exact accent-folded match
        for name in names:
            if normalize_text(name) == target:
                return name
        # 2. Full token match (e.g. last name "Jokic", "Tatum", "Wembanyama")
        for name in names:
            tokens = normalize_text(name).split()
            if target in tokens:
                return name
        # 3. Substring match
        for name in names:
            norm = normalize_text(name)
            if target in norm or norm in target:
                return name
        return None

    @staticmethod
    def _compute_decisive_factor(
        team: str,
        opponent: str,
        team_efg: float,
        opp_efg: float,
        team_tov: float,
        opp_tov: float,
        team_orb: float,
        opp_orb: float,
        team_ftr: float,
        opp_ftr: float,
    ) -> str:
        """Identify the most impactful Four Factor using Dean Oliver weights."""
        efg_diff = team_efg - opp_efg
        tov_edge = opp_tov - team_tov  # lower TOV% is better
        orb_diff = team_orb - opp_orb
        ftr_diff_pct = (team_ftr - opp_ftr) * 100.0

        weighted = [
            (
                abs(efg_diff) * 0.40,
                "eFG%",
                efg_diff,
                f"shooting efficiency (eFG% {team_efg:.1f}% vs {opp_efg:.1f}%)",
            ),
            (
                abs(tov_edge) * 0.25,
                "TOV%",
                tov_edge,
                f"ball security (TOV% {team_tov:.1f}% vs {opp_tov:.1f}%)",
            ),
            (
                abs(orb_diff) * 0.20,
                "ORB%",
                orb_diff,
                f"offensive glass (ORB% {team_orb:.1f}% vs {opp_orb:.1f}%)",
            ),
            (
                abs(ftr_diff_pct) * 0.15,
                "FTr",
                ftr_diff_pct,
                f"free-throw rate ({team_ftr:.3f} vs {opp_ftr:.3f})",
            ),
        ]
        weighted.sort(key=lambda item: item[0], reverse=True)
        _, _label, edge, desc = weighted[0]
        leader = team if edge >= 0 else opponent
        return f"{leader} edge in {desc}"

    @staticmethod
    def _compute_decisive_run(
        game: GameSummary,
        plays: list[PlayByPlayEvent],
    ) -> dict[str, Any] | None:
        """Deterministically detect the decisive scoring run in clutch play-by-play."""
        if not plays:
            return None

        scoring_deltas: list[dict[str, Any]] = []
        prev_home: int | None = None
        prev_away: int | None = None

        for idx, play in enumerate(plays):
            if prev_home is None or prev_away is None:
                # Infer baseline before first play if it was a scoring play
                if play.is_scoring_play:
                    pts_inferred = 0
                    desc_l = play.description.lower()
                    if "3pt" in desc_l or "3-pt" in desc_l or "three" in desc_l:
                        pts_inferred = 3
                    elif "free throw" in desc_l:
                        pts_inferred = 1
                    else:
                        pts_inferred = 2
                    if play.team == game.home_team:
                        prev_home = max(0, play.home_score - pts_inferred)
                        prev_away = play.away_score
                    else:
                        prev_home = play.home_score
                        prev_away = max(0, play.away_score - pts_inferred)
                else:
                    prev_home = play.home_score
                    prev_away = play.away_score

            dh = max(0, play.home_score - prev_home)
            da = max(0, play.away_score - prev_away)
            if dh > 0 or da > 0:
                scoring_deltas.append(
                    {
                        "idx": idx,
                        "play": play,
                        "dh": dh,
                        "da": da,
                        "start_home": prev_home,
                        "start_away": prev_away,
                    }
                )
            prev_home = play.home_score
            prev_away = play.away_score

        if not scoring_deltas:
            return None

        target_team = game.winner if game.winner in {game.home_team, game.away_team} else game.home_team
        best_score_tuple: tuple[int, int, int] = (-999, -999, -999)
        best_run: dict[str, Any] | None = None

        n = len(scoring_deltas)
        for i in range(n):
            home_pts = 0
            away_pts = 0
            player_pts: dict[str, int] = {}
            for j in range(i, n):
                step = scoring_deltas[j]
                home_pts += step["dh"]
                away_pts += step["da"]
                p_obj: PlayByPlayEvent = step["play"]
                if p_obj.team == target_team and p_obj.player_name:
                    scored = step["dh"] if target_team == game.home_team else step["da"]
                    player_pts[p_obj.player_name] = player_pts.get(p_obj.player_name, 0) + scored

                pts_for = home_pts if target_team == game.home_team else away_pts
                pts_against = away_pts if target_team == game.home_team else home_pts
                net = pts_for - pts_against

                # Prefer highest net swing, then larger points_for, then closer to game end
                candidate = (net, pts_for, j)
                if pts_for >= 6 and candidate > best_score_tuple:
                    best_score_tuple = candidate
                    start_play: PlayByPlayEvent = scoring_deltas[i]["play"]
                    end_play: PlayByPlayEvent = scoring_deltas[j]["play"]
                    top_scorers = sorted(
                        player_pts.items(), key=lambda kv: (-kv[1], kv[0])
                    )
                    best_run = {
                        "team": target_team,
                        "points_for": pts_for,
                        "points_against": pts_against,
                        "net_margin": net,
                        "run_label": f"{pts_for}-{pts_against}",
                        "period": end_play.period,
                        "start_period": start_play.period,
                        "start_clock": start_play.clock,
                        "end_clock": end_play.clock,
                        "score_before": f"{game.home_team} {scoring_deltas[i]['start_home']} - {game.away_team} {scoring_deltas[i]['start_away']}",
                        "score_after": f"{game.home_team} {end_play.home_score} - {game.away_team} {end_play.away_score}",
                        "key_players": [f"{name} ({pts} PTS)" for name, pts in top_scorers[:3]],
                    }

        return best_run

    # ------------------------------------------------------------------
    # Public Analytical Query Methods
    # ------------------------------------------------------------------

    def get_latest_game_date(self) -> str | None:
        with self._lock:
            row = self._ensure_open().execute("SELECT MAX(game_date) FROM games").fetchone()
            return row[0] if row and row[0] is not None else None

    def get_available_dates(self, limit: int = 7) -> list[str]:
        """Return distinct synced game dates ordered from newest to oldest."""
        with self._lock:
            rows = self._ensure_open().execute(
                "SELECT DISTINCT game_date FROM games ORDER BY game_date DESC LIMIT ?",
                [max(1, int(limit))],
            ).fetchall()
            return [str(r[0]) for r in rows if r and r[0] is not None]

    def get_nightly_slate(self, game_date: str | None = None) -> list[GameSummary]:
        target_date = game_date or self.get_latest_game_date()
        if not target_date:
            return []
        rows = self._fetchall_dicts(
            """
            SELECT * FROM games
            WHERE game_date = ?
            ORDER BY excitement_index DESC, game_id ASC
            """,
            [target_date],
        )
        return [GameSummary(**r) for r in rows]

    def get_game_box_score(
        self,
        team: str | None = None,
        game_id: str | None = None,
        game_date: str | None = None,
    ) -> dict[str, Any]:
        game = self._resolve_game(team=team, game_id=game_id, game_date=game_date)
        if game is None:
            return {
                "found": False,
                "error": "No matching game found.",
                "game": None,
                "home_players": [],
                "away_players": [],
                "top_performers": {},
                "four_factors": None,
            }

        rows = self._fetchall_dicts(
            """
            SELECT * FROM player_box_scores
            WHERE game_id = ?
            ORDER BY points DESC, game_score DESC, minutes DESC
            """,
            [game.game_id],
        )
        all_players = [PlayerBoxScore(**r) for r in rows]
        home_players = [p for p in all_players if p.team == game.home_team]
        away_players = [p for p in all_players if p.team == game.away_team]

        requested_team = normalize_team_code(team) if team else game.home_team
        perspective_team = (
            requested_team
            if requested_team in {game.home_team, game.away_team}
            else game.home_team
        )

        ff_row = self._fetchone_dict(
            """
            SELECT * FROM v_game_four_factors
            WHERE game_id = ? AND team = ?
            LIMIT 1
            """,
            [game.game_id, perspective_team],
        )
        four_factors: FourFactorsComparison | None = None
        if ff_row:
            team_score = game.home_score if perspective_team == game.home_team else game.away_score
            opp_score = game.away_score if perspective_team == game.home_team else game.home_score
            decisive = self._compute_decisive_factor(
                team=ff_row["team"],
                opponent=ff_row["opponent"],
                team_efg=float(ff_row["efg_pct"]),
                opp_efg=float(ff_row["opp_efg_pct"]),
                team_tov=float(ff_row["tov_pct"]),
                opp_tov=float(ff_row["opp_tov_pct"]),
                team_orb=float(ff_row["orb_pct"]),
                opp_orb=float(ff_row["opp_orb_pct"]),
                team_ftr=float(ff_row["ftr"]),
                opp_ftr=float(ff_row["opp_ftr"]),
            )
            four_factors = FourFactorsComparison(
                game_id=game.game_id,
                team=ff_row["team"],
                opponent=ff_row["opponent"],
                team_score=team_score,
                opponent_score=opp_score,
                team_efg_pct=float(ff_row["efg_pct"]),
                opp_efg_pct=float(ff_row["opp_efg_pct"]),
                team_tov_pct=float(ff_row["tov_pct"]),
                opp_tov_pct=float(ff_row["opp_tov_pct"]),
                team_orb_pct=float(ff_row["orb_pct"]),
                opp_orb_pct=float(ff_row["opp_orb_pct"]),
                team_ftr=float(ff_row["ftr"]),
                opp_ftr=float(ff_row["opp_ftr"]),
                decisive_factor=decisive,
            )

        return {
            "found": True,
            "game": game.model_dump(),
            "home_players": [p.model_dump() for p in home_players],
            "away_players": [p.model_dump() for p in away_players],
            "top_performers": {
                game.home_team: [p.model_dump() for p in home_players[:3]],
                game.away_team: [p.model_dump() for p in away_players[:3]],
            },
            "four_factors": four_factors.model_dump() if four_factors else None,
        }

    def get_player_recent_form(self, player_name: str, last_n: int = 5) -> dict[str, Any]:
        canonical = self._resolve_player_name(player_name)
        if not canonical:
            return {
                "found": False,
                "player_name": player_name,
                "error": f"No box score records found for '{player_name}'.",
            }

        n = max(1, int(last_n))

        # Pull rolling-5 analytical view row for latest game (DuckDB window function view)
        roll5_row = self._fetchone_dict(
            """
            SELECT * FROM v_player_rolling_5
            WHERE player_name = ?
            ORDER BY game_date DESC, game_id DESC
            LIMIT 1
            """,
            [canonical],
        )

        # Pull full game log ordered most recent first
        log_rows = self._fetchall_dicts(
            """
            SELECT * FROM player_box_scores
            WHERE player_name = ?
            ORDER BY game_date DESC, game_id DESC
            """,
            [canonical],
        )
        if not log_rows or not roll5_row:
            return {
                "found": False,
                "player_name": canonical,
                "error": f"No box score records found for '{canonical}'.",
            }

        recent_slice = log_rows[:n]
        k = len(recent_slice)

        # Compute exact last_n averages (matches v_player_rolling_5 when n == 5)
        avg_pts = round(sum(r["points"] for r in recent_slice) / k, 1)
        avg_reb = round(sum(r["rebounds"] for r in recent_slice) / k, 1)
        avg_ast = round(sum(r["assists"] for r in recent_slice) / k, 1)
        avg_stl = round(sum(r["steals"] for r in recent_slice) / k, 1)
        avg_blk = round(sum(r["blocks"] for r in recent_slice) / k, 1)
        avg_tov = round(sum(r["turnovers"] for r in recent_slice) / k, 1)
        avg_ts = round(sum(r["ts_pct"] for r in recent_slice) / k, 1)
        avg_efg = round(sum(r["efg_pct"] for r in recent_slice) / k, 1)
        avg_gsc = round(sum(r["game_score"] for r in recent_slice) / k, 1)
        fg3m_sum = sum(r["fg3m"] for r in recent_slice)
        fg3a_sum = sum(r["fg3a"] for r in recent_slice)
        fg3_pct = round(100.0 * fg3m_sum / fg3a_sum, 1) if fg3a_sum > 0 else 0.0

        season_pts = float(roll5_row["season_avg_points"])
        season_reb = float(roll5_row["season_avg_rebounds"])
        season_ast = float(roll5_row["season_avg_assists"])
        season_ts = float(roll5_row["season_avg_ts_pct"])
        season_fg3 = float(roll5_row["season_fg3_pct"])

        latest = PlayerBoxScore(**log_rows[0])
        latest_pts_delta = round(latest.points - season_pts, 1)
        rolling_pts_delta = round(avg_pts - season_pts, 1)
        ts_delta = round(avg_ts - season_ts, 1)
        zscore = float(roll5_row["points_zscore"])

        # Determine form trajectory
        if latest_pts_delta >= 3.0 or zscore >= 0.75:
            trend_status = "hot"
        elif latest_pts_delta <= -3.0 or zscore <= -0.75:
            trend_status = "cooling"
        else:
            trend_status = "steady"

        return {
            "found": True,
            "player_name": canonical,
            "player_id": latest.player_id,
            "team": latest.team,
            "last_n": n,
            "games_sampled": k,
            "latest_game": latest.model_dump(),
            "rolling_averages": {
                "points": avg_pts,
                "rebounds": avg_reb,
                "assists": avg_ast,
                "steals": avg_stl,
                "blocks": avg_blk,
                "turnovers": avg_tov,
                "ts_pct": avg_ts,
                "efg_pct": avg_efg,
                "fg3_pct": fg3_pct,
                "game_score": avg_gsc,
            },
            "rolling_5_view": {
                "points": float(roll5_row["roll5_points"]),
                "rebounds": float(roll5_row["roll5_rebounds"]),
                "assists": float(roll5_row["roll5_assists"]),
                "ts_pct": float(roll5_row["roll5_ts_pct"]),
                "fg3_pct": float(roll5_row["roll5_fg3_pct"]),
                "game_score": float(roll5_row["roll5_game_score"]),
            },
            "season_baseline": {
                "games": int(roll5_row["season_games"]),
                "points": season_pts,
                "rebounds": season_reb,
                "assists": season_ast,
                "ts_pct": season_ts,
                "fg3_pct": season_fg3,
            },
            "trend": {
                "latest_points_delta": latest_pts_delta,
                "rolling_points_delta": rolling_pts_delta,
                "ts_pct_delta": ts_delta,
                "points_zscore": zscore,
                "status": trend_status,
            },
            "game_log": [
                {
                    "game_id": r["game_id"],
                    "game_date": r["game_date"],
                    "opponent": r["opponent"],
                    "points": r["points"],
                    "rebounds": r["rebounds"],
                    "assists": r["assists"],
                    "fg3m": r["fg3m"],
                    "fg3a": r["fg3a"],
                    "ts_pct": r["ts_pct"],
                    "game_score": r["game_score"],
                }
                for r in recent_slice
            ],
        }

    def get_team_analytics(self, team: str) -> TeamAnalytics | None:
        code = normalize_team_code(team)
        if not code:
            return None
        row = self._fetchone_dict(
            """
            SELECT * FROM team_analytics
            WHERE UPPER(team) = ?
               OR LOWER(team_name) LIKE ?
            LIMIT 1
            """,
            [code, f"%{normalize_text(team)}%"],
        )
        return TeamAnalytics(**row) if row else None

    def compare_players(self, player_a: str, player_b: str, last_n: int = 5) -> dict[str, Any]:
        form_a = self.get_player_recent_form(player_a, last_n=last_n)
        form_b = self.get_player_recent_form(player_b, last_n=last_n)

        if not form_a.get("found") or not form_b.get("found"):
            missing = []
            if not form_a.get("found"):
                missing.append(player_a)
            if not form_b.get("found"):
                missing.append(player_b)
            return {
                "found": False,
                "player_a": form_a,
                "player_b": form_b,
                "error": f"Could not resolve player(s): {', '.join(missing)}",
            }

        name_a = form_a["player_name"]
        name_b = form_b["player_name"]
        ra = form_a["rolling_averages"]
        rb = form_b["rolling_averages"]
        la = form_a["latest_game"]
        lb = form_b["latest_game"]

        metrics = ("points", "rebounds", "assists", "ts_pct", "fg3_pct", "game_score")
        rolling_deltas = {m: round(float(ra[m]) - float(rb[m]), 1) for m in metrics}
        latest_deltas = {
            m: round(float(la[m]) - float(lb[m]), 1)
            for m in ("points", "rebounds", "assists", "ts_pct", "game_score")
        }
        category_leaders = {
            m: (name_a if rolling_deltas[m] > 0 else (name_b if rolling_deltas[m] < 0 else "TIE"))
            for m in metrics
        }
        overall_leader = (
            name_a
            if rolling_deltas["game_score"] > 0
            else (name_b if rolling_deltas["game_score"] < 0 else "TIE")
        )

        return {
            "found": True,
            "last_n": max(1, int(last_n)),
            "player_a": form_a,
            "player_b": form_b,
            "rolling_deltas_a_minus_b": rolling_deltas,
            "latest_deltas_a_minus_b": latest_deltas,
            "category_leaders": category_leaders,
            "overall_edge": overall_leader,
        }

    def get_clutch_play_by_play(
        self,
        team: str | None = None,
        game_id: str | None = None,
        game_date: str | None = None,
    ) -> dict[str, Any]:
        game = self._resolve_game(team=team, game_id=game_id, game_date=game_date)
        if game is None:
            return {
                "found": False,
                "error": "No matching game found.",
                "game": None,
                "clutch_play_count": 0,
                "plays": [],
                "decisive_run": None,
            }

        rows = self._fetchall_dicts(
            """
            SELECT * FROM play_by_play
            WHERE game_id = ? AND is_clutch = TRUE
            ORDER BY sequence ASC
            """,
            [game.game_id],
        )
        if not rows:
            rows = self._fetchall_dicts(
                """
                SELECT * FROM play_by_play
                WHERE game_id = ? AND period >= 4
                ORDER BY sequence ASC
                """,
                [game.game_id],
            )

        plays = [PlayByPlayEvent(**r) for r in rows]
        decisive_run = self._compute_decisive_run(game, plays)

        return {
            "found": True,
            "game": game.model_dump(),
            "clutch_play_count": len(plays),
            "plays": [p.model_dump() for p in plays],
            "decisive_run": decisive_run,
        }

    def rank_storylines(
        self,
        game_date: str | None = None,
        favorite_teams: list[str] | None = None,
        top_k: int = 5,
    ) -> list[StorylineItem]:
        games = self.get_nightly_slate(game_date=game_date)
        if not games:
            return []

        # Prioritize completed or in-progress games; avoid ranking 0-0 scheduled matchups as storylines
        active_games = [
            g
            for g in games
            if not str(g.status).upper().startswith("SCHEDULED")
            and (g.home_score + g.away_score) > 0
        ]
        if not active_games and game_date is None:
            for alt_date in self.get_available_dates(limit=7):
                alt_games = [
                    g
                    for g in self.get_nightly_slate(game_date=alt_date)
                    if not str(g.status).upper().startswith("SCHEDULED")
                    and (g.home_score + g.away_score) > 0
                ]
                if alt_games:
                    active_games = alt_games
                    break
        games = active_games or games

        fav_set = {
            code
            for t in (favorite_teams or [])
            if (code := normalize_team_code(t)) is not None
        }

        scored: list[tuple[float, StorylineItem]] = []
        for g in games:
            top_row = self._fetchone_dict(
                """
                SELECT * FROM player_box_scores
                WHERE game_id = ?
                ORDER BY game_score DESC, points DESC
                LIMIT 1
                """,
                [g.game_id],
            )
            td_row = self._fetchone_dict(
                """
                SELECT player_name FROM player_box_scores
                WHERE game_id = ? AND points >= 10 AND rebounds >= 10 AND assists >= 10
                LIMIT 1
                """,
                [g.game_id],
            )

            favorite_boost = g.home_team in fav_set or g.away_team in fav_set
            tags: list[str] = []
            if str(g.status).upper().startswith("LIVE"):
                tags.append("LIVE")
            if g.overtime_periods > 0:
                tags.append("OT" if g.overtime_periods == 1 else f"{g.overtime_periods}OT")
            if g.is_close_game:
                tags.append("CLOSE_GAME")
            if g.is_upset:
                tags.append("UPSET")
            if favorite_boost:
                tags.append("FAVORITE_TEAM")
            if td_row:
                tags.append("TRIPLE_DOUBLE")

            top_perf_str = "N/A"
            if top_row:
                pts = int(top_row["points"])
                reb = int(top_row["rebounds"])
                ast = int(top_row["assists"])
                if pts >= 40:
                    tags.append("40PT_GAME")
                elif pts >= 35:
                    tags.append("35PT_GAME")
                top_perf_str = f"{top_row['player_name']} ({pts} PTS, {reb} REB, {ast} AST)"

            ot_suffix = (
                " (OT)"
                if g.overtime_periods == 1
                else (f" ({g.overtime_periods}OT)" if g.overtime_periods > 1 else "")
            )
            score_line = f"{g.home_team} {g.home_score} - {g.away_team} {g.away_score}{ot_suffix}"
            matchup = f"{g.away_team} @ {g.home_team}"
            one_liner = g.headline or f"{g.winner} tops {g.away_team if g.winner == g.home_team else g.home_team} ({score_line})."

            rank_score = g.excitement_index + (12.0 if favorite_boost else 0.0)
            item = StorylineItem(
                rank=1,
                game_id=g.game_id,
                matchup=matchup,
                score_line=score_line,
                excitement_index=g.excitement_index,
                favorite_boost=favorite_boost,
                tags=tags,
                top_performer=top_perf_str,
                one_liner=one_liner,
            )
            scored.append((rank_score, item))

        scored.sort(key=lambda pair: (-pair[0], pair[1].game_id))
        result: list[StorylineItem] = []
        for idx, (_, item) in enumerate(scored[: max(1, int(top_k))], start=1):
            result.append(item.model_copy(update={"rank": idx}))
        return result

    def get_active_roster_names(self, game_date: str | None = None) -> list[str]:
        """Return distinct player names prioritized by scoring volume for Whisper roster biasing."""
        if game_date:
            rows = self._fetchall_dicts(
                """
                SELECT player_name, MAX(points) AS max_pts
                FROM player_box_scores
                WHERE game_date = ?
                GROUP BY player_name
                ORDER BY max_pts DESC, player_name ASC
                """,
                [game_date],
            )
            if rows:
                return [r["player_name"] for r in rows]

        rows = self._fetchall_dicts(
            """
            SELECT player_name, AVG(points) AS avg_pts
            FROM player_box_scores
            GROUP BY player_name
            ORDER BY avg_pts DESC, player_name ASC
            """
        )
        return [r["player_name"] for r in rows]

    def get_standings(self, conference: str | None = None) -> list[TeamAnalytics]:
        if conference:
            conf_norm = conference.strip().lower()
            conf_label = "East" if conf_norm.startswith("e") else "West"
            rows = self._fetchall_dicts(
                """
                SELECT * FROM team_analytics
                WHERE conference = ?
                ORDER BY conf_rank ASC, win_pct DESC, net_rtg DESC
                """,
                [conf_label],
            )
        else:
            rows = self._fetchall_dicts(
                """
                SELECT * FROM team_analytics
                ORDER BY conference ASC, conf_rank ASC, win_pct DESC
                """
            )
        return [TeamAnalytics(**r) for r in rows]

    def get_all_teams_recent_form(self, limit: int = 5) -> dict[str, list[str]]:
        """Return up to `limit` completed W/L results per team, ordered oldest -> newest."""
        max_games = max(1, int(limit))
        with self._lock:
            conn = self._ensure_open()
            rows = conn.execute(
                """
                SELECT home_team, away_team, home_score, away_score, winner
                FROM games
                WHERE UPPER(status) = 'FINAL'
                ORDER BY game_date DESC, game_id DESC
                """
            ).fetchall()

        form_newest_first: dict[str, list[str]] = {}
        for home_team, away_team, home_score, away_score, winner in rows:
            home = normalize_team_code(str(home_team)) or str(home_team).strip().upper()
            away = normalize_team_code(str(away_team)) or str(away_team).strip().upper()
            win_code = normalize_team_code(str(winner)) if winner else None

            if win_code and win_code == home:
                home_res, away_res = "W", "L"
            elif win_code and win_code == away:
                home_res, away_res = "L", "W"
            elif int(home_score) > int(away_score):
                home_res, away_res = "W", "L"
            elif int(away_score) > int(home_score):
                home_res, away_res = "L", "W"
            else:
                continue

            for team_code, res in ((home, home_res), (away, away_res)):
                if not team_code:
                    continue
                bucket = form_newest_first.setdefault(team_code, [])
                if len(bucket) < max_games:
                    bucket.append(res)

        return {
            team: list(reversed(results))
            for team, results in form_newest_first.items()
        }

    def get_season_leaders(self, category: str = "points", top_k: int = 10) -> list[SeasonLeader]:
        """Return full-season NBA statistical leaders for a normalized Spanish/English category."""
        norm_cat = normalize_leader_category(category)
        limit = max(1, int(top_k))
        with self._lock:
            conn = self._ensure_open()
            try:
                cur = conn.execute(
                    """
                    SELECT category, rank, player_id, player_name, team,
                           stat_value, display_value, COALESCE(headshot_url, '') AS headshot_url
                    FROM season_leaders
                    WHERE category = ?
                    ORDER BY rank ASC
                    LIMIT ?
                    """,
                    [norm_cat, limit],
                )
                cols = [desc[0] for desc in cur.description]
                rows = [dict(zip(cols, row)) for row in cur.fetchall()]
            except (duckdb.CatalogException, duckdb.BinderException):
                return []
        return [SeasonLeader(**r) for r in rows]

    def get_upcoming_schedule(
        self,
        team: str | None = None,
        days_ahead: int = 3,
    ) -> list[UpcomingGame]:
        """Return upcoming scheduled NBA games ordered by date and game_id."""
        team_code = normalize_team_code(team) if team else None
        n_days = max(1, int(days_ahead))
        with self._lock:
            conn = self._ensure_open()
            try:
                if team_code:
                    cur = conn.execute(
                        """
                        WITH allowed_dates AS (
                            SELECT DISTINCT game_date
                            FROM upcoming_schedule
                            ORDER BY game_date ASC
                            LIMIT ?
                        )
                        SELECT u.game_id, u.game_date,
                               COALESCE(u.tipoff_label, '') AS tipoff_label,
                               u.home_team, u.away_team, u.home_team_name, u.away_team_name,
                               COALESCE(u.broadcast, '') AS broadcast
                        FROM upcoming_schedule u
                        JOIN allowed_dates d ON u.game_date = d.game_date
                        WHERE UPPER(u.home_team) = ? OR UPPER(u.away_team) = ?
                        ORDER BY u.game_date ASC, u.game_id ASC
                        """,
                        [n_days, team_code, team_code],
                    )
                else:
                    cur = conn.execute(
                        """
                        WITH allowed_dates AS (
                            SELECT DISTINCT game_date
                            FROM upcoming_schedule
                            ORDER BY game_date ASC
                            LIMIT ?
                        )
                        SELECT u.game_id, u.game_date,
                               COALESCE(u.tipoff_label, '') AS tipoff_label,
                               u.home_team, u.away_team, u.home_team_name, u.away_team_name,
                               COALESCE(u.broadcast, '') AS broadcast
                        FROM upcoming_schedule u
                        JOIN allowed_dates d ON u.game_date = d.game_date
                        ORDER BY u.game_date ASC, u.game_id ASC
                        """,
                        [n_days],
                    )
                cols = [desc[0] for desc in cur.description]
                rows = [dict(zip(cols, row)) for row in cur.fetchall()]
            except (duckdb.CatalogException, duckdb.BinderException):
                return []
        return [UpcomingGame(**r) for r in rows]
