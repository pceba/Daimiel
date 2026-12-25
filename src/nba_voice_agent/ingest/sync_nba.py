"""Live NBA ETL fetching games, box scores, clutch PBP, standings, injuries, and news from ESPN public JSON."""

from __future__ import annotations

import argparse
import email.utils
import hashlib
import json
import re
import time
import xml.etree.ElementTree as ET
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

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
    normalize_team_code,
    normalize_text,
)

ESPN_SCOREBOARD_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard"
ESPN_SUMMARY_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary"
ESPN_NEWS_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/news"
ESPN_STANDINGS_URL = "https://site.api.espn.com/apis/v2/sports/basketball/nba/standings"
ESPN_LEADERS_URL = "https://site.api.espn.com/apis/site/v3/sports/basketball/nba/leaders"
ESPN_RSS_URL = "https://www.espn.com/espn/rss/nba/news"
CBS_RSS_URL = "https://www.cbssports.com/rss/headlines/nba/"

ESPN_LEADER_CATEGORY_MAP: dict[str, str] = {
    "pointsPerGame": "points",
    "reboundsPerGame": "rebounds",
    "assistsPerGame": "assists",
    "stealsPerGame": "steals",
    "blocksPerGame": "blocks",
    "3PointsMadePerGame": "three_pointers",
    "fieldGoalPercentage": "fg_pct",
    "3PointPct": "fg3_pct",
    "PER": "per",
}

# Unambiguous team keywords for clean RSS entity detection (excludes short 2-3 letter codes)
RSS_TEAM_KEYWORDS: list[tuple[str, str]] = [
    ("boston", "BOS"),
    ("celtics", "BOS"),
    ("new york", "NYK"),
    ("knicks", "NYK"),
    ("denver", "DEN"),
    ("nuggets", "DEN"),
    ("los angeles lakers", "LAL"),
    ("lakers", "LAL"),
    ("oklahoma city", "OKC"),
    ("thunder", "OKC"),
    ("san antonio", "SAS"),
    ("spurs", "SAS"),
    ("dallas", "DAL"),
    ("mavericks", "DAL"),
    ("mavs", "DAL"),
    ("golden state", "GSW"),
    ("warriors", "GSW"),
    ("milwaukee", "MIL"),
    ("bucks", "MIL"),
    ("philadelphia", "PHI"),
    ("sixers", "PHI"),
    ("76ers", "PHI"),
    ("cleveland", "CLE"),
    ("cavaliers", "CLE"),
    ("cavs", "CLE"),
    ("orlando", "ORL"),
    ("magic", "ORL"),
    ("miami", "MIA"),
    ("heat", "MIA"),
    ("phoenix", "PHX"),
    ("suns", "PHX"),
    ("minnesota", "MIN"),
    ("timberwolves", "MIN"),
    ("wolves", "MIN"),
    ("indiana", "IND"),
    ("pacers", "IND"),
    ("houston", "HOU"),
    ("rockets", "HOU"),
    ("memphis", "MEM"),
    ("grizzlies", "MEM"),
    ("sacramento", "SAC"),
    ("kings", "SAC"),
    ("clippers", "LAC"),
    ("atlanta", "ATL"),
    ("hawks", "ATL"),
    ("chicago", "CHI"),
    ("bulls", "CHI"),
    ("brooklyn", "BKN"),
    ("nets", "BKN"),
    ("toronto", "TOR"),
    ("raptors", "TOR"),
    ("detroit", "DET"),
    ("pistons", "DET"),
    ("charlotte", "CHA"),
    ("hornets", "CHA"),
    ("washington", "WAS"),
    ("wizards", "WAS"),
    ("new orleans", "NOP"),
    ("pelicans", "NOP"),
    ("portland", "POR"),
    ("trail blazers", "POR"),
    ("blazers", "POR"),
    ("utah", "UTA"),
    ("jazz", "UTA"),
]

ESPN_HEADERS = {
    "User-Agent": "nba-voice-agent/0.1 (+https://github.com/nba-voice-agent)",
    "Accept": "application/json",
}


def _fetch_json(
    client: httpx.Client,
    url: str,
    params: dict[str, Any] | None = None,
    max_retries: int = 3,
    backoff_base: float = 0.8,
) -> dict[str, Any]:
    """Polite HTTP GET with exponential backoff for ESPN public JSON endpoints."""
    last_exc: Exception | None = None
    for attempt in range(max_retries):
        try:
            resp = client.get(url, params=params, headers=ESPN_HEADERS)
            if resp.status_code in (429, 500, 502, 503, 504):
                raise httpx.HTTPStatusError(
                    f"Retryable status {resp.status_code}",
                    request=resp.request,
                    response=resp,
                )
            resp.raise_for_status()
            return resp.json()
        except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError) as exc:
            last_exc = exc
            if attempt < max_retries - 1:
                time.sleep(backoff_base * (2**attempt))
    raise RuntimeError(f"Failed fetching {url} after {max_retries} attempts: {last_exc}")


def _safe_int(value: Any, default: int = 0) -> int:
    if value is None:
        return default
    s = str(value).strip()
    if not s or s in {"-", "--", "DNP", "N/A"}:
        return default
    try:
        return int(float(s.replace("+", "")))
    except ValueError:
        return default


def _safe_float(value: Any, default: float = 0.0) -> float:
    if value is None:
        return default
    s = str(value).strip()
    if not s or s in {"-", "--", "DNP", "N/A"}:
        return default
    if ":" in s:
        # Handle MM:SS minutes format
        parts = s.split(":")
        try:
            return round(int(parts[0]) + int(parts[1]) / 60.0, 1)
        except (ValueError, IndexError):
            return default
    try:
        return float(s.replace("+", ""))
    except ValueError:
        return default


def _parse_made_attempted(value: Any) -> tuple[int, int]:
    if not value:
        return (0, 0)
    s = str(value).strip()
    if "-" not in s:
        return (0, 0)
    parts = s.split("-", 1)
    return (_safe_int(parts[0]), _safe_int(parts[1]))


def _clock_to_seconds(clock: str) -> float:
    """Parse ESPN game clock strings like '4:32', '0:41.5', or '28.4' into seconds remaining."""
    s = (clock or "").strip()
    if not s:
        return 720.0
    if ":" in s:
        parts = s.split(":", 1)
        return _safe_float(parts[0], 12.0) * 60.0 + _safe_float(parts[1], 0.0)
    return _safe_float(s, 720.0)


def _strip_html(text: str) -> str:
    cleaned = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", cleaned).strip()


def _parse_standings(payload: dict[str, Any]) -> list[TeamAnalytics]:
    """Parse ESPN standings payload into TeamAnalytics rows."""
    results: list[TeamAnalytics] = []
    children = payload.get("children", [])

    for conf_group in children:
        conf_name_raw = str(conf_group.get("name", ""))
        conference = "East" if "east" in conf_name_raw.lower() else "West"
        entries = conf_group.get("standings", {}).get("entries", [])

        parsed_conf: list[dict[str, Any]] = []
        for entry in entries:
            team_info = entry.get("team", {})
            raw_abbr = str(team_info.get("abbreviation", "")).upper()
            team_code = normalize_team_code(raw_abbr) or raw_abbr
            team_name = str(team_info.get("displayName", team_code))

            stats_map: dict[str, Any] = {}
            for st in entry.get("stats", []):
                key = str(st.get("name", ""))
                if key:
                    stats_map[key] = st.get("displayValue", st.get("value"))

            wins = _safe_int(stats_map.get("wins"), 0)
            losses = _safe_int(stats_map.get("losses"), 0)
            total_g = max(1, wins + losses)
            win_pct = round(_safe_float(stats_map.get("winPercent"), wins / total_g), 3)

            ppg = _safe_float(stats_map.get("avgPointsFor"), 114.0)
            oppg = _safe_float(stats_map.get("avgPointsAgainst"), 114.0)
            diff = _safe_float(stats_map.get("differential", stats_map.get("pointDifferential")), ppg - oppg)
            # Approximate per-100 ratings from PPG/OPPG using league average pace 99.0
            pace = 99.0
            ortg = round((ppg / pace) * 100.0, 1)
            drtg = round((oppg / pace) * 100.0, 1)
            net_rtg = round(ortg - drtg, 1) if abs(ortg - drtg) > 0 else round(diff, 1)

            last_10 = str(stats_map.get("Last Ten Games", stats_map.get("lastTen", "5-5")))
            streak = str(stats_map.get("streak", "W1"))
            games_behind = round(_safe_float(stats_map.get("gamesBehind"), 0.0), 1)
            home_record = str(stats_map.get("Home", stats_map.get("home", "")) or "").strip()
            away_record = str(
                stats_map.get("Road", stats_map.get("road", stats_map.get("Away", ""))) or ""
            ).strip()

            parsed_conf.append(
                {
                    "team": team_code,
                    "team_name": team_name,
                    "conference": conference,
                    "wins": wins,
                    "losses": losses,
                    "win_pct": win_pct,
                    "ortg": ortg,
                    "drtg": drtg,
                    "net_rtg": net_rtg,
                    "pace": pace,
                    "last_10": last_10,
                    "streak": streak,
                    "games_behind": games_behind,
                    "home_record": home_record,
                    "away_record": away_record,
                }
            )

        parsed_conf.sort(key=lambda r: (-r["win_pct"], -r["wins"], -r["net_rtg"]))
        for rank_idx, row in enumerate(parsed_conf, start=1):
            if rank_idx <= 6:
                playoff_zone = "PLAYOFFS"
            elif rank_idx <= 10:
                playoff_zone = "PLAY_IN"
            else:
                playoff_zone = "LOTTERY"
            results.append(
                TeamAnalytics(
                    team=row["team"],
                    team_name=row["team_name"],
                    conference=row["conference"],  # type: ignore[arg-type]
                    wins=row["wins"],
                    losses=row["losses"],
                    win_pct=row["win_pct"],
                    conf_rank=rank_idx,
                    ortg=row["ortg"],
                    drtg=row["drtg"],
                    net_rtg=row["net_rtg"],
                    pace=row["pace"],
                    efg_pct=55.0,
                    tov_pct=12.5,
                    orb_pct=25.0,
                    ftr=0.240,
                    last_10=row["last_10"],
                    streak=row["streak"],
                    games_behind=row["games_behind"],
                    home_record=row["home_record"],
                    away_record=row["away_record"],
                    playoff_zone=playoff_zone,  # type: ignore[arg-type]
                )
            )
    return results


def _parse_season_leaders(payload: dict[str, Any], top_k: int = 10) -> list[SeasonLeader]:
    """Parse ESPN v3 NBA season leaders payload into SeasonLeader rows."""
    leaders_container = payload.get("leaders")
    if isinstance(leaders_container, dict):
        categories = leaders_container.get("categories", []) or []
    else:
        categories = payload.get("categories", []) or []

    results: list[SeasonLeader] = []
    for cat in categories:
        raw_name = str(cat.get("name", "")).strip()
        canonical_cat = ESPN_LEADER_CATEGORY_MAP.get(raw_name)
        if not canonical_cat:
            continue

        entries = (cat.get("leaders", []) or [])[: max(1, int(top_k))]
        for rank_idx, entry in enumerate(entries, start=1):
            athlete = entry.get("athlete", {}) or {}
            player_id = str(athlete.get("id", "")).strip()
            player_name = str(
                athlete.get("displayName", "") or athlete.get("shortName", "")
            ).strip()
            if not player_id or not player_name:
                continue

            team_obj = entry.get("team") or athlete.get("team") or {}
            raw_team = str(team_obj.get("abbreviation", "")).upper()
            team_code = normalize_team_code(raw_team) or raw_team

            headshot_raw = athlete.get("headshot")
            if isinstance(headshot_raw, dict):
                headshot_url = str(headshot_raw.get("href", "")).strip()
            elif isinstance(headshot_raw, str):
                headshot_url = headshot_raw.strip()
            else:
                headshot_url = ""

            raw_val = _safe_float(entry.get("value"), 0.0)
            raw_disp = str(entry.get("displayValue", "")).strip()

            if canonical_cat == "fg3_pct" and 0.0 < raw_val <= 1.0:
                stat_value = round(raw_val * 100.0, 1)
                display_value = f"{stat_value:.1f}%"
            elif canonical_cat in {"fg_pct", "fg3_pct"}:
                stat_value = round(raw_val, 1)
                display_value = raw_disp if raw_disp.endswith("%") else f"{stat_value:.1f}%"
            else:
                stat_value = round(raw_val, 1)
                display_value = raw_disp or f"{stat_value:.1f}"

            results.append(
                SeasonLeader(
                    category=canonical_cat,
                    rank=rank_idx,
                    player_id=player_id,
                    player_name=player_name,
                    team=team_code,
                    stat_value=stat_value,
                    display_value=display_value,
                    headshot_url=headshot_url,
                )
            )
    return results


def _parse_upcoming_scoreboard(payload: dict[str, Any], game_date: str) -> list[UpcomingGame]:
    """Parse ESPN scoreboard JSON for upcoming dates without fetching per-game summaries."""
    games: list[UpcomingGame] = []
    for ev in payload.get("events", []) or []:
        event_id = str(ev.get("id", "")).strip()
        if not event_id:
            continue
        competitions = ev.get("competitions", []) or []
        if not competitions:
            continue
        comp = competitions[0]

        status_type = comp.get("status", {}).get("type", {}) or {}
        status_state = str(status_type.get("state", "")).lower()
        if status_state == "post":
            continue

        competitors = comp.get("competitors", []) or []
        home_comp = next((c for c in competitors if c.get("homeAway") == "home"), None)
        away_comp = next((c for c in competitors if c.get("homeAway") == "away"), None)
        if not home_comp or not away_comp:
            continue

        home_raw = str(home_comp.get("team", {}).get("abbreviation", "")).upper()
        away_raw = str(away_comp.get("team", {}).get("abbreviation", "")).upper()
        home_team = normalize_team_code(home_raw) or home_raw
        away_team = normalize_team_code(away_raw) or away_raw
        home_name = str(home_comp.get("team", {}).get("displayName", home_team))
        away_name = str(away_comp.get("team", {}).get("displayName", away_team))

        tipoff_label = str(
            status_type.get("shortDetail", "") or status_type.get("detail", "")
        ).strip()

        national_names: list[str] = []
        other_names: list[str] = []
        for bc in comp.get("broadcasts", []) or []:
            market = str(bc.get("market", "")).lower()
            names = [str(n).strip() for n in (bc.get("names", []) or []) if str(n).strip()]
            if market == "national":
                for n in names:
                    if n not in national_names:
                        national_names.append(n)
            else:
                for n in names:
                    if n not in other_names:
                        other_names.append(n)
        chosen = national_names or other_names
        broadcast = ", ".join(chosen[:3])

        games.append(
            UpcomingGame(
                game_id=event_id,
                game_date=game_date,
                tipoff_label=tipoff_label,
                home_team=home_team,
                away_team=away_team,
                home_team_name=home_name,
                away_team_name=away_name,
                broadcast=broadcast,
            )
        )
    return games


def _detect_teams_in_text(text: str) -> list[str]:
    """Detect canonical NBA team codes mentioned in free-form news headlines/descriptions."""
    norm = normalize_text(text)
    if not norm:
        return []
    found: list[str] = []
    for keyword, code in RSS_TEAM_KEYWORDS:
        if code in found:
            continue
        if re.search(rf"\b{re.escape(keyword)}\b", norm):
            found.append(code)
    return found


def _parse_rss_date(raw_date: str, default_date: str) -> str:
    cleaned = (raw_date or "").strip()
    if not cleaned:
        return default_date
    try:
        dt = email.utils.parsedate_to_datetime(cleaned)
        return dt.strftime("%Y-%m-%d")
    except Exception:
        return default_date


def _parse_rss_feed(
    xml_text: str,
    source: str,
    default_date: str,
    limit: int = 25,
) -> list[CorpusDocument]:
    """Parse an RSS XML feed into CorpusDocument news items using stdlib ElementTree."""
    root = ET.fromstring(xml_text)
    docs: list[CorpusDocument] = []
    for item in root.findall(".//item")[: max(1, int(limit))]:
        title = _strip_html(item.findtext("title") or "")
        desc = _strip_html(item.findtext("description") or "")
        if not title:
            continue
        body = desc or title
        guid = (item.findtext("guid") or item.findtext("link") or title).strip()
        pub_date = _parse_rss_date(item.findtext("pubDate") or "", default_date=default_date)
        digest = hashlib.sha1(guid.encode("utf-8")).hexdigest()[:12]
        teams = _detect_teams_in_text(f"{title} {body}")
        docs.append(
            CorpusDocument(
                doc_id=f"{source}_{digest}",
                doc_type="news",
                game_date=pub_date,
                teams=teams,
                players=[],
                title=title,
                text=body[:2400],
                source=source,
            )
        )
    return docs


def _fetch_rss_documents(
    client: httpx.Client,
    url: str,
    source: str,
    default_date: str,
    limit: int = 25,
) -> list[CorpusDocument]:
    """Fetch and parse an NBA RSS feed with standard headers."""
    resp = client.get(
        url,
        headers={
            "User-Agent": ESPN_HEADERS["User-Agent"],
            "Accept": "application/rss+xml, application/xml, text/xml",
        },
    )
    resp.raise_for_status()
    return _parse_rss_feed(resp.text, source=source, default_date=default_date, limit=limit)


def _parse_event_summary(
    event_id: str,
    game_date: str,
    scoreboard_event: dict[str, Any],
    summary: dict[str, Any],
    team_win_pct: dict[str, float],
) -> tuple[GameSummary | None, list[PlayerBoxScore], list[PlayByPlayEvent], list[CorpusDocument]]:
    """Parse ESPN event summary into GameSummary, PlayerBoxScores, clutch PlayByPlay, and CorpusDocuments."""
    competitions = scoreboard_event.get("competitions", [])
    if not competitions:
        return (None, [], [], [])
    comp = competitions[0]

    competitors = comp.get("competitors", [])
    home_comp = next((c for c in competitors if c.get("homeAway") == "home"), None)
    away_comp = next((c for c in competitors if c.get("homeAway") == "away"), None)
    if not home_comp or not away_comp:
        return (None, [], [], [])

    home_raw = str(home_comp.get("team", {}).get("abbreviation", "")).upper()
    away_raw = str(away_comp.get("team", {}).get("abbreviation", "")).upper()
    home_team = normalize_team_code(home_raw) or home_raw
    away_team = normalize_team_code(away_raw) or away_raw
    home_name = str(home_comp.get("team", {}).get("displayName", home_team))
    away_name = str(away_comp.get("team", {}).get("displayName", away_team))
    home_score = _safe_int(home_comp.get("score"), 0)
    away_score = _safe_int(away_comp.get("score"), 0)

    status_type = comp.get("status", {}).get("type", {})
    status_state = str(status_type.get("state", "")).lower()
    short_detail = str(status_type.get("shortDetail", "") or status_type.get("detail", "")).strip()
    if status_state == "post":
        status = "FINAL"
    elif status_state == "in":
        status = f"LIVE · {short_detail}" if short_detail else "LIVE"
    else:
        status = f"SCHEDULED · {short_detail}" if short_detail else "SCHEDULED"

    period_count = _safe_int(comp.get("status", {}).get("period"), 4)
    overtime_periods = max(0, period_count - 4) if status == "FINAL" else 0

    winner = home_team if home_score >= away_score else away_team
    loser = away_team if winner == home_team else home_team
    margin = abs(home_score - away_score)
    has_started = status_state in {"post", "in"} and (home_score + away_score) > 0
    is_close_game = has_started and (margin <= 6 or overtime_periods > 0)

    # Determine upset via standings win_pct difference (>= 0.12 gap)
    w_pct = team_win_pct.get(winner, 0.5)
    l_pct = team_win_pct.get(loser, 0.5)
    is_upset = (l_pct - w_pct) >= 0.12 and status == "FINAL"

    # Extract plays, lead changes, largest lead, and clutch events
    raw_plays = summary.get("plays", []) or []
    lead_changes = 0
    largest_lead = margin
    prev_leader: int = 0
    clutch_events: list[PlayByPlayEvent] = []

    team_id_to_code: dict[str, str] = {}
    for c in competitors:
        tid = str(c.get("team", {}).get("id", ""))
        abbr = str(c.get("team", {}).get("abbreviation", "")).upper()
        if tid:
            team_id_to_code[tid] = normalize_team_code(abbr) or abbr

    seq = 0
    for play in raw_plays:
        hs = _safe_int(play.get("homeScore"), 0)
        as_ = _safe_int(play.get("awayScore"), 0)
        diff = hs - as_
        if abs(diff) > largest_lead:
            largest_lead = abs(diff)
        cur_leader = 1 if diff > 0 else (-1 if diff < 0 else 0)
        if cur_leader != 0 and prev_leader != 0 and cur_leader != prev_leader:
            lead_changes += 1
        if cur_leader != 0:
            prev_leader = cur_leader

        period_num = _safe_int(play.get("period", {}).get("number"), 1)
        clock_str = str(play.get("clock", {}).get("displayValue", ""))
        seconds_left = _clock_to_seconds(clock_str)
        is_clutch = period_num >= 4 and seconds_left <= 300.0
        if not is_clutch:
            continue

        seq += 1
        play_team_id = str(play.get("team", {}).get("id", ""))
        play_team = team_id_to_code.get(play_team_id, "")
        desc = str(play.get("text", "")).strip()
        is_scoring = bool(play.get("scoringPlay", False))

        player_name = ""
        participants = play.get("participants", []) or []
        if participants:
            athlete = participants[0].get("athlete", {})
            player_name = str(athlete.get("displayName", "") or athlete.get("shortName", ""))

        clutch_events.append(
            PlayByPlayEvent(
                game_id=event_id,
                sequence=seq,
                period=period_num,
                clock=clock_str,
                team=play_team,
                player_name=player_name,
                description=desc,
                home_score=hs,
                away_score=as_,
                is_scoring_play=is_scoring,
                is_clutch=True,
            )
        )

    article = summary.get("article", {}) or {}
    headline = str(article.get("headline", "")).strip()
    if not headline:
        notes = comp.get("headlines", []) or []
        if notes:
            headline = str(notes[0].get("shortLinkText", "") or notes[0].get("description", "")).strip()

    excitement = compute_excitement_index(
        margin=margin,
        overtime_periods=overtime_periods,
        lead_changes=lead_changes,
        total_points=home_score + away_score,
        is_upset=is_upset,
    )

    game_summary = GameSummary(
        game_id=event_id,
        game_date=game_date,
        home_team=home_team,
        away_team=away_team,
        home_team_name=home_name,
        away_team_name=away_name,
        home_score=home_score,
        away_score=away_score,
        status=status,
        overtime_periods=overtime_periods,
        lead_changes=lead_changes,
        largest_lead=largest_lead,
        winner=winner if status == "FINAL" else "",
        margin=margin,
        is_close_game=is_close_game,
        is_upset=is_upset,
        excitement_index=excitement,
        headline=headline,
    )

    # Parse player box scores using verified ESPN stat keys
    box_scores: list[PlayerBoxScore] = []
    players_sections = summary.get("boxscore", {}).get("players", []) or []
    for team_section in players_sections:
        t_raw = str(team_section.get("team", {}).get("abbreviation", "")).upper()
        team_code = normalize_team_code(t_raw) or t_raw
        opp_code = away_team if team_code == home_team else home_team

        for stat_group in team_section.get("statistics", []) or []:
            keys = stat_group.get("keys", []) or stat_group.get("names", []) or []
            for athlete_entry in stat_group.get("athletes", []) or []:
                if athlete_entry.get("didNotPlay"):
                    continue
                athlete = athlete_entry.get("athlete", {}) or {}
                pid = str(athlete.get("id", "")).strip()
                pname = str(athlete.get("displayName", "")).strip()
                if not pid or not pname:
                    continue

                raw_stats = athlete_entry.get("stats", []) or []
                if not raw_stats:
                    continue
                smap = dict(zip(keys, raw_stats))

                minutes = _safe_float(smap.get("minutes"), 0.0)
                points = _safe_int(smap.get("points"), 0)
                fgm, fga = _parse_made_attempted(smap.get("fieldGoalsMade-fieldGoalsAttempted"))
                fg3m, fg3a = _parse_made_attempted(
                    smap.get("threePointFieldGoalsMade-threePointFieldGoalsAttempted")
                )
                ftm, fta = _parse_made_attempted(smap.get("freeThrowsMade-freeThrowsAttempted"))
                rebounds = _safe_int(smap.get("rebounds"), 0)
                assists = _safe_int(smap.get("assists"), 0)
                turnovers = _safe_int(smap.get("turnovers"), 0)
                steals = _safe_int(smap.get("steals"), 0)
                blocks = _safe_int(smap.get("blocks"), 0)
                oreb = _safe_int(smap.get("offensiveRebounds"), 0)
                dreb = _safe_int(smap.get("defensiveRebounds"), max(0, rebounds - oreb))
                fouls = _safe_int(smap.get("fouls"), 0)
                plus_minus = _safe_int(smap.get("plusMinus"), 0)

                ts_pct = compute_ts_pct(points=points, fga=fga, fta=fta)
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
                    fouls=fouls,
                )

                box_scores.append(
                    PlayerBoxScore(
                        game_id=event_id,
                        game_date=game_date,
                        player_id=pid,
                        player_name=pname,
                        team=team_code,
                        opponent=opp_code,
                        is_starter=bool(athlete_entry.get("starter", False)),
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
                )

    # Extract recap article and injuries into CorpusDocuments
    docs: list[CorpusDocument] = []
    story_body = _strip_html(str(article.get("story", "") or article.get("description", "")))
    if headline and story_body:
        docs.append(
            CorpusDocument(
                doc_id=f"espn_recap_{event_id}",
                doc_type="recap",
                game_date=game_date,
                teams=[home_team, away_team],
                players=[b.player_name for b in sorted(box_scores, key=lambda x: -x.points)[:6]],
                title=headline,
                text=story_body[:2400],
                source="espn",
            )
        )

    for inj_team_group in summary.get("injuries", []) or []:
        t_abbr = str(inj_team_group.get("team", {}).get("abbreviation", "")).upper()
        t_code = normalize_team_code(t_abbr) or t_abbr
        inj_items = inj_team_group.get("injuries", []) or []
        if not inj_items:
            continue
        lines: list[str] = []
        inj_players: list[str] = []
        for item in inj_items:
            ath = item.get("athlete", {}) or {}
            p_name = str(ath.get("displayName", "")).strip()
            st = str(item.get("status", "")).strip()
            details = item.get("details", {}) or {}
            reason = str(details.get("detail", "") or details.get("type", "") or item.get("shortComment", "")).strip()
            if p_name:
                inj_players.append(p_name)
                lines.append(f"{p_name} ({st}): {reason}" if reason else f"{p_name} ({st})")
        if lines:
            docs.append(
                CorpusDocument(
                    doc_id=f"espn_injury_{event_id}_{t_code}",
                    doc_type="injury",
                    game_date=game_date,
                    teams=[t_code],
                    players=inj_players,
                    title=f"{t_code} Injury Report ({game_date})",
                    text="; ".join(lines),
                    source="espn",
                )
            )

    return (game_summary, box_scores, clutch_events, docs)


def _parse_news(payload: dict[str, Any], default_date: str) -> list[CorpusDocument]:
    docs: list[CorpusDocument] = []
    for idx, art in enumerate(payload.get("articles", []) or []):
        art_id = str(art.get("dataSourceIdentifier", "") or art.get("id", f"news_{idx}"))
        title = str(art.get("headline", "")).strip()
        desc = _strip_html(str(art.get("description", "")))
        if not title or not desc:
            continue
        published = str(art.get("published", ""))[:10] or default_date
        teams: list[str] = []
        players: list[str] = []
        for cat in art.get("categories", []) or []:
            ctype = str(cat.get("type", "")).lower()
            if ctype == "team":
                abbr = str(cat.get("team", {}).get("abbreviation", "") or cat.get("description", ""))
                code = normalize_team_code(abbr)
                if code and code not in teams:
                    teams.append(code)
            elif ctype == "athlete":
                aname = str(cat.get("athlete", {}).get("displayName", "") or cat.get("description", "")).strip()
                if aname and aname not in players:
                    players.append(aname)
        docs.append(
            CorpusDocument(
                doc_id=f"espn_news_{art_id}",
                doc_type="news",
                game_date=published,
                teams=teams,
                players=players,
                title=title,
                text=desc,
                source="espn",
            )
        )
    return docs


def sync_nba_data(
    db_path: Path = PROJECT_ROOT / "data" / "live_nba.duckdb",
    corpus_path: Path = PROJECT_ROOT / "data" / "live_corpus.jsonl",
    dates: list[str] | None = None,
    days_back: int = 1,
    timeout_seconds: float = 20.0,
) -> dict[str, int]:
    """Fetch live NBA games, box scores, clutch PBP, standings, and news from ESPN into DuckDB + JSONL."""
    db_path = Path(db_path)
    corpus_path = Path(corpus_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    corpus_path.parent.mkdir(parents=True, exist_ok=True)

    if dates:
        target_dates = [d.replace("-", "") for d in dates]
    else:
        # Include today (offset=0) through days_back so live & just-finished games appear immediately
        today = datetime.now(UTC).date()
        target_dates = [
            (today - timedelta(days=offset)).strftime("%Y%m%d")
            for offset in range(0, max(1, days_back) + 1)
        ]

    all_games: list[GameSummary] = []
    all_boxes: list[PlayerBoxScore] = []
    all_pbp: list[PlayByPlayEvent] = []
    all_teams: list[TeamAnalytics] = []
    all_leaders: list[SeasonLeader] = []
    all_upcoming: list[UpcomingGame] = []
    upcoming_fetched = False
    docs_by_id: dict[str, CorpusDocument] = {}

    default_iso = (
        f"{target_dates[0][:4]}-{target_dates[0][4:6]}-{target_dates[0][6:8]}"
        if target_dates
        else datetime.now(UTC).strftime("%Y-%m-%d")
    )

    with httpx.Client(timeout=httpx.Timeout(timeout_seconds), follow_redirects=True) as client:
        # 1. Standings
        try:
            standings_json = _fetch_json(client, ESPN_STANDINGS_URL)
            all_teams = _parse_standings(standings_json)
        except Exception:
            all_teams = []

        team_win_pct = {t.team: t.win_pct for t in all_teams}

        # 2. Scoreboard + Event summaries per date
        for yyyymmdd in target_dates:
            iso_date = f"{yyyymmdd[:4]}-{yyyymmdd[4:6]}-{yyyymmdd[6:8]}"
            sb_json = _fetch_json(client, ESPN_SCOREBOARD_URL, params={"dates": yyyymmdd})
            for ev in sb_json.get("events", []) or []:
                event_id = str(ev.get("id", "")).strip()
                if not event_id:
                    continue
                summary_json = _fetch_json(client, ESPN_SUMMARY_URL, params={"event": event_id})
                game, boxes, pbp, docs = _parse_event_summary(
                    event_id=event_id,
                    game_date=iso_date,
                    scoreboard_event=ev,
                    summary=summary_json,
                    team_win_pct=team_win_pct,
                )
                if game is not None:
                    all_games.append(game)
                all_boxes.extend(boxes)
                all_pbp.extend(pbp)
                for doc in docs:
                    docs_by_id[doc.doc_id] = doc

        # 3. Full-season NBA statistical leaders
        try:
            leaders_json = _fetch_json(client, ESPN_LEADERS_URL)
            all_leaders = _parse_season_leaders(leaders_json, top_k=10)
        except Exception:
            all_leaders = []

        # 4. Upcoming 3-day schedule (scoreboard JSON only, no per-game summary calls)
        today_utc = datetime.now(UTC).date()
        for offset in (1, 2, 3):
            fut_date = today_utc + timedelta(days=offset)
            fut_yyyymmdd = fut_date.strftime("%Y%m%d")
            fut_iso = fut_date.strftime("%Y-%m-%d")
            try:
                fut_sb = _fetch_json(client, ESPN_SCOREBOARD_URL, params={"dates": fut_yyyymmdd})
                all_upcoming.extend(_parse_upcoming_scoreboard(fut_sb, game_date=fut_iso))
                upcoming_fetched = True
            except Exception:
                continue

        # 5. League news JSON + ESPN & CBS NBA RSS feeds
        try:
            news_json = _fetch_json(client, ESPN_NEWS_URL, params={"limit": 25})
            for doc in _parse_news(news_json, default_date=default_iso):
                docs_by_id[doc.doc_id] = doc
        except Exception:
            pass

        for rss_url, rss_source in ((ESPN_RSS_URL, "espn_rss"), (CBS_RSS_URL, "cbs_rss")):
            try:
                for doc in _fetch_rss_documents(
                    client,
                    url=rss_url,
                    source=rss_source,
                    default_date=default_iso,
                    limit=25,
                ):
                    docs_by_id[doc.doc_id] = doc
            except Exception:
                continue

    with NBAWarehouse(db_path=db_path, read_only=False) as wh:
        wh.init_schema()
        n_games = wh.upsert_games(all_games)
        n_boxes = wh.upsert_box_scores(all_boxes)
        n_teams = wh.upsert_team_analytics(all_teams)
        n_pbp = wh.upsert_play_by_play(all_pbp)
        n_leaders = wh.upsert_season_leaders(all_leaders)
        n_upcoming = wh.upsert_upcoming_schedule(all_upcoming) if upcoming_fetched else 0

    # Merge with existing corpus JSONL if present so repeated syncs keep prior docs
    existing_docs: dict[str, CorpusDocument] = {}
    if corpus_path.exists():
        for line in corpus_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                parsed = CorpusDocument.model_validate_json(line)
                existing_docs[parsed.doc_id] = parsed
            except Exception:
                continue
    existing_docs.update(docs_by_id)

    with corpus_path.open("w", encoding="utf-8") as fh:
        for doc in existing_docs.values():
            fh.write(doc.model_dump_json() + "\n")

    return {
        "games": n_games,
        "player_box_scores": n_boxes,
        "team_analytics": n_teams,
        "play_by_play": n_pbp,
        "season_leaders": n_leaders,
        "upcoming_schedule": n_upcoming,
        "corpus_documents": len(existing_docs),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Sync live NBA data from ESPN public JSON.")
    parser.add_argument(
        "--db-path",
        type=Path,
        default=PROJECT_ROOT / "data" / "live_nba.duckdb",
        help="Destination DuckDB file path.",
    )
    parser.add_argument(
        "--corpus-path",
        type=Path,
        default=PROJECT_ROOT / "data" / "live_corpus.jsonl",
        help="Destination JSONL corpus file path.",
    )
    parser.add_argument(
        "--dates",
        nargs="*",
        default=None,
        help="Optional list of dates (YYYY-MM-DD or YYYYMMDD).",
    )
    parser.add_argument(
        "--days-back",
        type=int,
        default=1,
        help="Number of previous days to sync when --dates is omitted.",
    )
    args = parser.parse_args()
    counts = sync_nba_data(
        db_path=args.db_path,
        corpus_path=args.corpus_path,
        dates=args.dates,
        days_back=args.days_back,
    )
    print(json.dumps({"db_path": str(args.db_path), "corpus_path": str(args.corpus_path), "counts": counts}, indent=2))


if __name__ == "__main__":
    main()
