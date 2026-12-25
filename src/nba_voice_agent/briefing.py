"""Interactive 4-Chapter Morning Briefing Generator with Watchlist, Tone, Grounding & Audio Cache."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any, Literal

from nba_voice_agent.config import Settings
from nba_voice_agent.providers.llm import LLMProvider
from nba_voice_agent.providers.tts import TTSProvider, create_tts_provider
from nba_voice_agent.retrieval import HybridRetriever
from nba_voice_agent.schemas import (
    BriefingChapter,
    MorningBriefing,
    StorylineItem,
    ToolCallRecord,
)
from nba_voice_agent.tools import NBAToolbox
from nba_voice_agent.verifier import sanitize_for_voice, split_into_sentences, verify_grounding
from nba_voice_agent.warehouse import NBAWarehouse, normalize_team_code

BriefingTone = Literal["express", "radio", "analytic"]
ChapterId = Literal["favorites", "top_game", "watchlist", "around_league"]

_TOP_PERF_RE = re.compile(
    r"^(?P<name>.+?)\s*\((?P<pts>\d+)\s*PTS,\s*(?P<reb>\d+)\s*REB,\s*(?P<ast>\d+)\s*AST\)$"
)
_SCORE_LINE_RE = re.compile(
    r"^(?P<home>[A-Z]{2,3})\s+(?P<hscore>\d+)\s*-\s*(?P<away>[A-Z]{2,3})\s+(?P<ascore>\d+)"
)
_MATCHUP_RE = re.compile(r"^(?P<away>[A-Z]{2,3})\s*@\s*(?P<home>[A-Z]{2,3})$")

_CHAPTER_TITLES: dict[ChapterId, dict[Literal["es", "en"], str]] = {
    "favorites": {
        "es": "Tus equipos favoritos",
        "en": "Your favorite teams",
    },
    "top_game": {
        "es": "El partidazo de la jornada",
        "en": "Game of the night",
    },
    "watchlist": {
        "es": "Tu Watchlist y estrellas",
        "en": "Your Watchlist & stars",
    },
    "around_league": {
        "es": "Lesiones, clasificación y próximos partidos",
        "en": "Injuries, standings & up next",
    },
}


def _extract_storyline_teams(item: StorylineItem) -> list[str]:
    m = _MATCHUP_RE.match(item.matchup.strip())
    if m:
        return [m.group("away"), m.group("home")]
    m2 = _SCORE_LINE_RE.match(item.score_line.strip())
    if m2:
        return [m2.group("home"), m2.group("away")]
    return []


def _extract_top_performer_name(top_perf: str) -> str | None:
    m = _TOP_PERF_RE.match(top_perf.strip())
    if m:
        return m.group("name").strip()
    return None


def _format_storyline_score(item: StorylineItem, language: Literal["es", "en"]) -> str:
    """Convert 'BOS 124 - NYK 121 (OT)' into natural spoken score phrasing."""
    m = _SCORE_LINE_RE.match(item.score_line.strip())
    if not m:
        return item.score_line
    home, h_sc = m.group("home"), int(m.group("hscore"))
    away, a_sc = m.group("away"), int(m.group("ascore"))
    if h_sc >= a_sc:
        winner, loser, w_sc, l_sc = home, away, h_sc, a_sc
    else:
        winner, loser, w_sc, l_sc = away, home, a_sc, h_sc

    ot_note = ""
    if "OT" in item.tags or "2OT" in item.tags:
        ot_note = " en prórroga" if language == "es" else " in overtime"

    if language == "es":
        return f"{winner} venció a {loser} {w_sc} a {l_sc}{ot_note}"
    return f"{winner} beat {loser} {w_sc} to {l_sc}{ot_note}"


def _format_top_performer(
    top_perf: str,
    language: Literal["es", "en"],
    *,
    compact: bool = False,
) -> str:
    """Format 'Player (38 PTS, 9 REB, 6 AST)' for spoken radio delivery."""
    m = _TOP_PERF_RE.match(top_perf.strip())
    if not m:
        return top_perf
    name = m.group("name").strip()
    pts = m.group("pts")
    reb = m.group("reb")
    ast = m.group("ast")
    if compact:
        if language == "es":
            return f"{name} con {pts} puntos"
        return f"{name} with {pts} points"
    if language == "es":
        return f"{name} con {pts} puntos, {reb} rebotes y {ast} asistencias"
    return f"{name} with {pts} points, {reb} rebounds, and {ast} assists"


def _first_clean_sentence(
    text: str,
    max_words: int = 20,
    language: Literal["es", "en"] = "es",
) -> str:
    """Extract the first crisp spoken sentence from a RAG snippet, bounded in word count."""
    cleaned = text.strip()
    if ";" in cleaned and "(" in cleaned:
        items = [part.strip() for part in cleaned.split(";") if part.strip()][:1]
        spoken_items: list[str] = []
        for item in items:
            m = re.match(r"^(.+?)\s*\(([^)]+)\)\s*:\s*(.+)$", item)
            if m:
                player, status, reason = (
                    m.group(1).strip(),
                    m.group(2).strip(),
                    m.group(3).strip(),
                )
                if language == "es":
                    status_es = (
                        "es baja" if status.lower() == "out" else f"está {status.lower()}"
                    )
                    spoken_items.append(f"{player} {status_es} por {reason.lower()}")
                else:
                    spoken_items.append(f"{player} is {status.lower()} with {reason.lower()}")
            else:
                spoken_items.append(item)
        if spoken_items:
            joiner = " y " if language == "es" else " and "
            return joiner.join(spoken_items) + "."

    sents = split_into_sentences(cleaned)
    if not sents:
        return ""
    first = sents[0].strip()
    words = first.split()
    if len(words) <= max_words:
        return first
    trimmed = " ".join(words[:max_words]).rstrip(",;:")
    return trimmed if trimmed.endswith((".", "!", "?")) else f"{trimmed}."


def _dedupe_preserve(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for raw in items:
        cleaned = str(raw).strip()
        if not cleaned:
            continue
        key = cleaned.lower()
        if key not in seen:
            seen.add(key)
            out.append(cleaned)
    return out


class MorningBriefingService:
    """Generates, grounds, caches, and voices the interactive 4-Chapter NBA Morning Briefing."""

    def __init__(
        self,
        settings: Settings,
        warehouse: NBAWarehouse,
        retriever: HybridRetriever,
        tts_provider: TTSProvider | None = None,
        llm_provider: LLMProvider | None = None,
    ) -> None:
        self.settings = settings
        self.warehouse = warehouse
        self.retriever = retriever
        self.tts_provider: TTSProvider = tts_provider or create_tts_provider(settings)
        self.llm_provider: LLMProvider | None = llm_provider
        self.toolbox = NBAToolbox(warehouse=warehouse, retriever=retriever)

    def _resolve_tts_voice(self, language: Literal["es", "en"]) -> str:
        if self.settings.tts_provider == "gemini":
            return self.settings.gemini_tts_voice
        return self.settings.tts_voice_es if language == "es" else self.settings.tts_voice_en

    @staticmethod
    def _cache_key(
        game_date: str,
        language: Literal["es", "en"],
        favorite_teams: list[str],
        watchlist_players: list[str] | None = None,
        tone: BriefingTone = "radio",
        tts_provider: str = "edge",
        tts_voice: str = "",
        llm_provider: str = "mock",
    ) -> str:
        norm_favs = sorted({t.upper() for t in favorite_teams if t})
        fav_payload = ",".join(norm_favs) if norm_favs else "none"
        fav_hash = hashlib.sha256(fav_payload.encode("utf-8")).hexdigest()[:8]

        norm_watch = sorted({" ".join(p.split()).lower() for p in (watchlist_players or []) if p.strip()})
        watch_payload = ",".join(norm_watch) if norm_watch else "none"
        watchlist_hash = hashlib.sha256(watch_payload.encode("utf-8")).hexdigest()[:8]

        voice_hash = hashlib.sha256((tts_voice or "default").encode("utf-8")).hexdigest()[:8]
        return (
            f"{game_date}_{language}_{tone}_{fav_hash}_{watchlist_hash}_"
            f"{tts_provider}_{voice_hash}_{llm_provider}"
        )

    def _build_favorites_chapter(
        self,
        storylines: list[StorylineItem],
        favs: list[str],
        *,
        language: Literal["es", "en"],
        tone: BriefingTone,
    ) -> tuple[str, list[str], list[str]]:
        if not storylines:
            msg = (
                "Buenos días. No hay partidos finalizados disponibles en la jornada seleccionada."
                if language == "es"
                else "Good morning. No completed NBA games are available for the selected slate."
            )
            return msg, [], []

        fav_set = set(favs)
        fav_games = [
            s
            for s in storylines
            if s.favorite_boost or any(t in fav_set for t in _extract_storyline_teams(s))
        ]
        teams: list[str] = []
        players: list[str] = []

        if fav_games:
            primary = fav_games[0]
            teams.extend(_extract_storyline_teams(primary))
            if (pname := _extract_top_performer_name(primary.top_performer)) is not None:
                players.append(pname)
            s1 = _format_storyline_score(primary, language)

            if tone == "express":
                if language == "es":
                    return f"Buenos días, tu resumen NBA: {s1}.", _dedupe_preserve(teams), _dedupe_preserve(players)
                return f"Good morning, your NBA update: {s1}.", _dedupe_preserve(teams), _dedupe_preserve(players)

            if len(fav_games) >= 2:
                second = fav_games[1]
                teams.extend(_extract_storyline_teams(second))
                if (p2 := _extract_top_performer_name(second.top_performer)) is not None:
                    players.append(p2)
                s2 = _format_storyline_score(second, language)
                if tone == "analytic":
                    p1_txt = _format_top_performer(primary.top_performer, language, compact=True)
                    if language == "es":
                        text = f"Buenos días, resumen NBA. En tus favoritos, {s1} con {p1_txt}, y {s2}."
                    else:
                        text = f"Good morning, your NBA briefing. For your favorites, {s1} behind {p1_txt}, and {s2}."
                else:
                    if language == "es":
                        text = f"Buenos días, tu resumen NBA. En clave de tus favoritos, {s1} y además {s2}."
                    else:
                        text = f"Good morning, your NBA briefing. For your favorite teams, {s1} and {s2}."
                return text, _dedupe_preserve(teams), _dedupe_preserve(players)

            p1_txt = _format_top_performer(primary.top_performer, language, compact=(tone == "radio"))
            if language == "es":
                text = f"Buenos días, tu resumen NBA. Entre tus favoritos, {s1} con {p1_txt}."
            else:
                text = f"Good morning, your NBA briefing. Among your favorites, {s1} led by {p1_txt}."
            return text, _dedupe_preserve(teams), _dedupe_preserve(players)

        # Fallback when no favorite team played
        lead = storylines[0]
        teams.extend(_extract_storyline_teams(lead))
        if (pname := _extract_top_performer_name(lead.top_performer)) is not None:
            players.append(pname)
        lead_score = _format_storyline_score(lead, language)
        if language == "es":
            text = f"Buenos días, tus favoritos descansaron, pero la jornada arrancó con {lead_score}."
        else:
            text = f"Good morning, your favorites were off, but the slate opened with {lead_score}."
        return text, _dedupe_preserve(teams), _dedupe_preserve(players)

    def _build_top_game_chapter(
        self,
        top_storyline: StorylineItem | None,
        box_output: dict[str, Any],
        clutch_output: dict[str, Any],
        *,
        language: Literal["es", "en"],
        tone: BriefingTone,
    ) -> tuple[str, list[str], list[str]]:
        if top_storyline is None:
            msg = (
                "Sin partido destacado disponible en esta jornada."
                if language == "es"
                else "No featured game is available for this slate."
            )
            return msg, [], []

        teams = _extract_storyline_teams(top_storyline)
        players: list[str] = []
        if (pname := _extract_top_performer_name(top_storyline.top_performer)) is not None:
            players.append(pname)

        game = box_output.get("game") if isinstance(box_output.get("game"), dict) else None
        ff = (
            box_output.get("four_factors")
            if isinstance(box_output.get("four_factors"), dict)
            else None
        )
        run = (
            clutch_output.get("decisive_run")
            if isinstance(clutch_output.get("decisive_run"), dict)
            else None
        )

        if game:
            home = str(game.get("home_team_name") or game.get("home_team"))
            away = str(game.get("away_team_name") or game.get("away_team"))
            h_sc = int(game.get("home_score", 0))
            a_sc = int(game.get("away_score", 0))
            if h_sc >= a_sc:
                winner, loser, w_sc, l_sc = home, away, h_sc, a_sc
            else:
                winner, loser, w_sc, l_sc = away, home, a_sc, h_sc
            ot = int(game.get("overtime_periods", 0))
            ot_txt = (
                (" en prórroga" if language == "es" else " in overtime") if ot > 0 else ""
            )
            score_phrase = (
                f"{winner} venció a {loser} {w_sc} a {l_sc}{ot_txt}"
                if language == "es"
                else f"{winner} beat {loser} {w_sc} to {l_sc}{ot_txt}"
            )
        else:
            score_phrase = _format_storyline_score(top_storyline, language)

        perf_compact = _format_top_performer(top_storyline.top_performer, language, compact=True)
        perf_full = _format_top_performer(top_storyline.top_performer, language, compact=False)

        parts: list[str] = []
        if tone == "express":
            if ff:
                t_code = ff.get("team", "")
                t_efg = float(ff.get("team_efg_pct", 0.0))
                o_efg = float(ff.get("opp_efg_pct", 0.0))
                if language == "es":
                    parts.append(
                        f"El partidazo fue {score_phrase}, con {perf_compact} y {t_code} en {t_efg:.1f}% de tiro efectivo ante {o_efg:.1f}%."
                    )
                else:
                    parts.append(
                        f"Game of the night: {score_phrase}, led by {perf_compact} as {t_code} posted {t_efg:.1f}% effective shooting versus {o_efg:.1f}%."
                    )
            else:
                if language == "es":
                    parts.append(f"El partidazo fue {score_phrase}, con {perf_compact}.")
                else:
                    parts.append(f"Game of the night: {score_phrase}, led by {perf_compact}.")
        elif tone == "radio":
            if language == "es":
                parts.append(f"En el partidazo, {score_phrase}, con {perf_full}.")
            else:
                parts.append(f"Game of the night: {score_phrase}, powered by {perf_full}.")
            if ff:
                t_code = ff.get("team", "")
                o_code = ff.get("opponent", "")
                t_efg = float(ff.get("team_efg_pct", 0.0))
                o_efg = float(ff.get("opp_efg_pct", 0.0))
                t_tov = float(ff.get("team_tov_pct", 0.0))
                o_tov = float(ff.get("opp_tov_pct", 0.0))
                if language == "es":
                    parts.append(
                        f"En cuatro factores, {t_code} firmó {t_efg:.1f}% en tiro efectivo ante {o_efg:.1f}% de {o_code} y {t_tov:.1f}% contra {o_tov:.1f}% en pérdidas."
                    )
                else:
                    parts.append(
                        f"Four Factors: {t_code} shot {t_efg:.1f}% effective field goal against {o_efg:.1f}% for {o_code}, with {t_tov:.1f}% versus {o_tov:.1f}% turnovers."
                    )
        else:  # analytic
            if language == "es":
                parts.append(f"En el partidazo, {score_phrase}, con {perf_full}.")
            else:
                parts.append(f"In the marquee game, {score_phrase}, led by {perf_full}.")
            if ff:
                t_code = ff.get("team", "")
                t_efg = float(ff.get("team_efg_pct", 0.0))
                o_efg = float(ff.get("opp_efg_pct", 0.0))
                t_tov = float(ff.get("team_tov_pct", 0.0))
                o_tov = float(ff.get("opp_tov_pct", 0.0))
                t_orb = float(ff.get("team_orb_pct", 0.0))
                o_orb = float(ff.get("opp_orb_pct", 0.0))
                if language == "es":
                    parts.append(
                        f"Cuatro factores: {t_code} marcó {t_efg:.1f}% ante {o_efg:.1f}% en tiro efectivo, {t_tov:.1f}% contra {o_tov:.1f}% en pérdidas y {t_orb:.1f}% ante {o_orb:.1f}% en rebote ofensivo."
                    )
                else:
                    parts.append(
                        f"Four Factors: {t_code} posted {t_efg:.1f}% vs {o_efg:.1f}% effective shooting, {t_tov:.1f}% vs {o_tov:.1f}% turnovers, and {t_orb:.1f}% vs {o_orb:.1f}% offensive rebounds."
                    )
            if run and run.get("points_for") is not None and run.get("points_against") is not None:
                r_team = str(run.get("team") or "")
                p_for = run["points_for"]
                p_against = run["points_against"]
                if language == "es":
                    parts.append(f"En el clutch, {r_team} cerró con parcial {p_for} a {p_against}.")
                else:
                    parts.append(f"In clutch time, {r_team} closed on a {p_for} to {p_against} run.")

        return " ".join(parts), _dedupe_preserve(teams), _dedupe_preserve(players)

    def _build_watchlist_chapter(
        self,
        watchlist_forms: list[dict[str, Any]],
        storylines: list[StorylineItem],
        *,
        language: Literal["es", "en"],
        tone: BriefingTone,
    ) -> tuple[str, list[str], list[str]]:
        teams: list[str] = []
        players: list[str] = []

        if watchlist_forms:
            limit = 1 if tone == "express" else 2
            selected = watchlist_forms[:limit]
            parts: list[str] = []
            for idx, form in enumerate(selected):
                latest = form.get("latest_game") or {}
                roll = form.get("rolling_averages") or form.get("averages") or {}
                name = str(form.get("player_name") or latest.get("player_name") or "").strip()
                team = str(form.get("team") or latest.get("team") or "").strip()
                if team:
                    teams.append(team)
                if name:
                    players.append(name)

                pts = latest.get("points")
                reb = latest.get("rebounds")
                ast = latest.get("assists")
                ts = latest.get("ts_pct")
                avg_pts = roll.get("points")

                if tone == "express":
                    if language == "es":
                        parts.append(
                            f"En tu watchlist, {name} sumó {pts} puntos, {reb} rebotes y {ast} asistencias."
                        )
                    else:
                        parts.append(
                            f"On your watchlist, {name} posted {pts} points, {reb} rebounds, and {ast} assists."
                        )
                elif tone == "radio":
                    prefix_es = "En tu watchlist, " if idx == 0 else "Mientras tanto, "
                    prefix_en = "On your watchlist, " if idx == 0 else "Meanwhile, "
                    if language == "es":
                        parts.append(
                            f"{prefix_es}{name} brilló con {pts} puntos, {reb} rebotes y {ast} asistencias."
                        )
                    else:
                        parts.append(
                            f"{prefix_en}{name} delivered {pts} points, {reb} rebounds, and {ast} assists."
                        )
                else:  # analytic
                    prefix_es = "En tu watchlist, " if idx == 0 else "Además, "
                    prefix_en = "On your watchlist, " if idx == 0 else "Also, "
                    if language == "es":
                        line = f"{prefix_es}{name} sumó {pts} puntos, {reb} rebotes y {ast} asistencias"
                        if ts is not None:
                            line += f" con {float(ts):.1f}% de eficiencia"
                        if avg_pts is not None:
                            line += f" y media de {float(avg_pts):.1f}"
                        parts.append(line + ".")
                    else:
                        line = f"{prefix_en}{name} had {pts} points, {reb} rebounds, and {ast} assists"
                        if ts is not None:
                            line += f" on {float(ts):.1f}% true shooting"
                        if avg_pts is not None:
                            line += f", averaging {float(avg_pts):.1f}"
                        parts.append(line + ".")
            return " ".join(parts), _dedupe_preserve(teams), _dedupe_preserve(players)

        # Fallback to secondary storyline star if no watchlist player had data
        fallback_items = storylines[1:3] if len(storylines) > 1 else storylines[:1]
        if fallback_items:
            s = fallback_items[0]
            teams.extend(_extract_storyline_teams(s))
            if (pname := _extract_top_performer_name(s.top_performer)) is not None:
                players.append(pname)
            perf_txt = _format_top_performer(s.top_performer, language, compact=(tone == "express"))
            if language == "es":
                return f"Entre las estrellas de la jornada destacó {perf_txt}.", _dedupe_preserve(teams), _dedupe_preserve(players)
            return f"Among the night's stars, {perf_txt} stood out.", _dedupe_preserve(teams), _dedupe_preserve(players)

        msg = (
            "Sin novedades recientes en tu lista de jugadores seguidos."
            if language == "es"
            else "No recent games found for players on your watchlist."
        )
        return msg, [], []

    def _build_around_league_chapter(
        self,
        injury_hits: list[dict[str, Any]],
        standings: list[dict[str, Any]],
        upcoming_games: list[dict[str, Any]],
        favs: list[str],
        *,
        language: Literal["es", "en"],
        tone: BriefingTone,
    ) -> tuple[str, list[str], list[str]]:
        parts: list[str] = []
        teams: list[str] = []
        players: list[str] = []

        # 1. Top injury / news note
        if injury_hits:
            top_hit = injury_hits[0]
            snippet = str(top_hit.get("snippet") or "").strip()
            max_w = 13 if tone in ("express", "analytic") else 15
            note = _first_clean_sentence(snippet, max_words=max_w, language=language)
            teams.extend(str(t) for t in (top_hit.get("teams") or []))
            players.extend(str(p) for p in (top_hit.get("players") or []))
            if note:
                if language == "es":
                    parts.append(f"Parte médico: {note}")
                else:
                    parts.append(f"Injury note: {note}")

        # 2. Standings leader hook (included in analytic, or in radio/express when no upcoming games)
        if standings and (tone == "analytic" or not upcoming_games):
            top_team = standings[0]
            t_code = str(top_team.get("team") or "")
            t_name = str(top_team.get("team_name") or t_code)
            wins = top_team.get("wins")
            losses = top_team.get("losses")
            net_rtg = top_team.get("net_rtg")
            if t_code:
                teams.append(t_code)
            if tone == "analytic" and net_rtg is not None:
                if language == "es":
                    parts.append(
                        f"En la tabla manda {t_name} con {wins} y {losses}, y {float(net_rtg):.1f} de net rating."
                    )
                else:
                    parts.append(
                        f"Atop the standings, {t_name} sit at {wins} and {losses} with {float(net_rtg):.1f} net rating."
                    )
            elif wins is not None and losses is not None:
                if language == "es":
                    parts.append(f"En la clasificación manda {t_name} con {wins} y {losses}.")
                else:
                    parts.append(f"Atop the standings sit {t_name} at {wins} and {losses}.")

        # 3. Upcoming schedule preview
        if upcoming_games:
            fav_set = set(favs)
            chosen = next(
                (
                    g
                    for g in upcoming_games
                    if str(g.get("home_team", "")).upper() in fav_set
                    or str(g.get("away_team", "")).upper() in fav_set
                ),
                upcoming_games[0],
            )
            away_code = str(chosen.get("away_team") or "")
            home_code = str(chosen.get("home_team") or "")
            away = str(chosen.get("away_team_name") or away_code)
            home = str(chosen.get("home_team_name") or home_code)
            if away_code:
                teams.append(away_code)
            if home_code:
                teams.append(home_code)
            if language == "es":
                parts.append(f"Próximo duelo: {away} ante {home}.")
            else:
                parts.append(f"Up next: {away} at {home}.")

        if not parts:
            msg = (
                "Sin alertas médicas ni partidos próximos registrados por ahora."
                if language == "es"
                else "No injury alerts or upcoming matchups listed right now."
            )
            return msg, [], []

        return " ".join(parts), _dedupe_preserve(teams), _dedupe_preserve(players)

    def _build_chapters(
        self,
        *,
        storylines: list[StorylineItem],
        top_storyline: StorylineItem | None,
        box_output: dict[str, Any],
        clutch_output: dict[str, Any],
        watchlist_forms: list[dict[str, Any]],
        injury_hits: list[dict[str, Any]],
        standings: list[dict[str, Any]],
        upcoming_games: list[dict[str, Any]],
        favs: list[str],
        language: Literal["es", "en"],
        tone: BriefingTone,
    ) -> list[BriefingChapter]:
        raw_specs: list[tuple[ChapterId, tuple[str, list[str], list[str]]]] = [
            (
                "favorites",
                self._build_favorites_chapter(
                    storylines, favs, language=language, tone=tone
                ),
            ),
            (
                "top_game",
                self._build_top_game_chapter(
                    top_storyline,
                    box_output,
                    clutch_output,
                    language=language,
                    tone=tone,
                ),
            ),
            (
                "watchlist",
                self._build_watchlist_chapter(
                    watchlist_forms, storylines, language=language, tone=tone
                ),
            ),
            (
                "around_league",
                self._build_around_league_chapter(
                    injury_hits,
                    standings,
                    upcoming_games,
                    favs,
                    language=language,
                    tone=tone,
                ),
            ),
        ]

        chapters: list[BriefingChapter] = []
        cursor = 0
        for ch_id, (raw_script, ch_teams, ch_players) in raw_specs:
            clean_script = sanitize_for_voice(raw_script, language=language)
            ch_sentences = split_into_sentences(clean_script)
            chapters.append(
                BriefingChapter(
                    chapter_id=ch_id,
                    title=_CHAPTER_TITLES[ch_id][language],
                    script=clean_script,
                    sentences=ch_sentences,
                    teams=ch_teams,
                    players=ch_players,
                    start_sentence_index=cursor,
                )
            )
            cursor += len(ch_sentences)
        return chapters

    async def _synthesize_and_save_audio(
        self,
        script: str,
        cache_key: str,
        language: Literal["es", "en"],
    ) -> str | None:
        voice = self._resolve_tts_voice(language)
        audio_bytes, mime_type, _latency_ms = await self.tts_provider.synthesize_bytes(
            script, voice=voice
        )
        if not audio_bytes:
            return None
        ext = ".mp3" if "mpeg" in mime_type else ".wav"
        cache_dir = self.settings.briefing_cache_dir
        cache_dir.mkdir(parents=True, exist_ok=True)
        audio_path = cache_dir / f"{cache_key}{ext}"
        audio_path.write_bytes(audio_bytes)
        return str(audio_path)

    async def synthesize_chapter_audio(
        self,
        chapter: BriefingChapter,
        *,
        language: Literal["es", "en"] = "es",
    ) -> tuple[bytes, str]:
        """Synthesize (or load cached) audio bytes for a single briefing chapter."""
        voice = self._resolve_tts_voice(language)
        text = sanitize_for_voice(chapter.script or chapter.title, language=language)
        if not text:
            return b"", "audio/wav"

        voice_hash = hashlib.sha256((voice or "default").encode("utf-8")).hexdigest()[:8]
        text_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()[:10]
        cache_dir = self.settings.briefing_cache_dir
        stem = f"chapter_{chapter.chapter_id}_{language}_{self.settings.tts_provider}_{voice_hash}_{text_hash}"

        for ext, mime in ((".mp3", "audio/mpeg"), (".wav", "audio/wav")):
            candidate = cache_dir / f"{stem}{ext}"
            if candidate.is_file():
                return candidate.read_bytes(), mime

        audio_bytes, mime_type, _latency_ms = await self.tts_provider.synthesize_bytes(
            text, voice=voice
        )
        if audio_bytes:
            ext = ".mp3" if "mpeg" in mime_type else ".wav"
            cache_dir.mkdir(parents=True, exist_ok=True)
            (cache_dir / f"{stem}{ext}").write_bytes(audio_bytes)
        return audio_bytes, mime_type

    async def generate_briefing(
        self,
        game_date: str | None = None,
        *,
        language: Literal["es", "en"] = "es",
        favorite_teams: list[str] | None = None,
        watchlist_players: list[str] | None = None,
        tone: BriefingTone | None = None,
        with_audio: bool = False,
        force_refresh: bool = False,
    ) -> tuple[MorningBriefing, bool]:
        """Generate or load a cached 4-chapter morning briefing; returns (MorningBriefing, was_cached)."""
        target_date = game_date or self.warehouse.get_latest_game_date() or "latest"
        raw_favs = (
            favorite_teams if favorite_teams is not None else list(self.settings.favorite_teams)
        )
        favs = _dedupe_preserve(
            [
                code
                for t in raw_favs
                if (code := normalize_team_code(t)) is not None
            ]
        )

        raw_watch = (
            watchlist_players
            if watchlist_players is not None
            else list(self.settings.watchlist_players)
        )
        watchlist = _dedupe_preserve([" ".join(str(p).split()) for p in raw_watch if str(p).strip()])
        resolved_tone: BriefingTone = tone or self.settings.briefing_tone

        llm_tag = self.llm_provider.name if self.llm_provider is not None else "mock"
        tts_voice = self._resolve_tts_voice(language)
        cache_key = self._cache_key(
            target_date,
            language,
            favs,
            watchlist_players=watchlist,
            tone=resolved_tone,
            tts_provider=self.settings.tts_provider,
            tts_voice=tts_voice,
            llm_provider=llm_tag,
        )
        cache_dir = self.settings.briefing_cache_dir
        json_path = cache_dir / f"{cache_key}.json"

        # Fast-path cache load (<10ms)
        if not force_refresh and json_path.exists():
            try:
                cached = MorningBriefing.model_validate_json(
                    json_path.read_text(encoding="utf-8")
                )
                if len(cached.chapters) == 4:
                    if not with_audio:
                        return cached, True
                    if cached.audio_path and Path(cached.audio_path).is_file():
                        return cached, True
                    audio_path = await self._synthesize_and_save_audio(
                        cached.script, cache_key, language
                    )
                    updated = cached.model_copy(update={"audio_path": audio_path})
                    json_path.write_text(updated.model_dump_json(indent=2), encoding="utf-8")
                    return updated, False
            except Exception:
                # Corrupt or legacy cache file -> regenerate cleanly
                pass

        # Cache miss: gather grounded tool outputs for all 4 chapters
        tool_records: list[ToolCallRecord] = []

        # 1. Ranked storylines
        storylines_rec = self.toolbox.execute(
            "rank_storylines",
            {
                "game_date": target_date if target_date != "latest" else None,
                "favorite_teams": favs,
                "top_k": 5,
            },
        )
        tool_records.append(storylines_rec)
        storylines = [
            StorylineItem.model_validate(item)
            for item in (storylines_rec.output.get("storylines") or [])
        ]

        # 2. Top game box score (+ clutch PBP for analytic tone)
        top_storyline: StorylineItem | None = (
            max(storylines, key=lambda s: s.excitement_index) if storylines else None
        )
        box_output: dict[str, Any] = {}
        clutch_output: dict[str, Any] = {}
        if top_storyline is not None:
            box_rec = self.toolbox.execute(
                "get_game_box_score",
                {"game_id": top_storyline.game_id},
            )
            tool_records.append(box_rec)
            if box_rec.success:
                box_output = box_rec.output

            if resolved_tone == "analytic":
                clutch_rec = self.toolbox.execute(
                    "get_clutch_play_by_play",
                    {"game_id": top_storyline.game_id},
                )
                tool_records.append(clutch_rec)
                if clutch_rec.success:
                    clutch_output = clutch_rec.output

        # 3. Watchlist player recent form
        recent_same_date: list[dict[str, Any]] = []
        recent_other_date: list[dict[str, Any]] = []
        for player_name in watchlist[:6]:
            form_rec = self.toolbox.execute(
                "get_player_recent_form",
                {"player_name": player_name, "last_n": 5},
            )
            tool_records.append(form_rec)
            if form_rec.success and form_rec.output.get("found") and form_rec.output.get("latest_game"):
                latest_game = form_rec.output["latest_game"]
                if target_date != "latest" and latest_game.get("game_date") == target_date:
                    recent_same_date.append(form_rec.output)
                else:
                    recent_other_date.append(form_rec.output)
        watchlist_forms = recent_same_date + recent_other_date

        # 4. Around the league: injuries/news RAG + standings + upcoming schedule
        injury_query = f"injury status {' '.join(favs)}".strip()
        injury_rec = self.toolbox.execute(
            "search_nba_context",
            {
                "query": injury_query,
                "top_k": 2,
                "mode": "hybrid",
                "doc_type": "injury",
            },
        )
        if not injury_rec.output.get("hits"):
            injury_rec = self.toolbox.execute(
                "search_nba_context",
                {
                    "query": "injury report knee ankle out",
                    "top_k": 2,
                    "mode": "hybrid",
                    "doc_type": "injury",
                },
            )
        tool_records.append(injury_rec)
        injury_hits = list(injury_rec.output.get("hits") or [])

        standings_rec = self.toolbox.execute("get_standings", {})
        tool_records.append(standings_rec)
        standings = list(standings_rec.output.get("standings") or [])
        standings.sort(key=lambda t: (-float(t.get("win_pct", 0.0)), -float(t.get("net_rtg", 0.0))))

        upcoming_rec = self.toolbox.execute("get_upcoming_schedule", {"days_ahead": 3})
        tool_records.append(upcoming_rec)
        upcoming_games = list(upcoming_rec.output.get("games") or [])

        # Build 4 structured chapters and aligned joined script/sentences
        chapters = self._build_chapters(
            storylines=storylines,
            top_storyline=top_storyline,
            box_output=box_output,
            clutch_output=clutch_output,
            watchlist_forms=watchlist_forms,
            injury_hits=injury_hits,
            standings=standings,
            upcoming_games=upcoming_games,
            favs=favs,
            language=language,
            tone=resolved_tone,
        )

        script = " ".join(ch.script for ch in chapters if ch.script)
        sentences = [s for ch in chapters for s in ch.sentences]
        grounding = verify_grounding(script, tool_records, max_spoken_words=190)

        audio_path: str | None = None
        if with_audio:
            audio_path = await self._synthesize_and_save_audio(script, cache_key, language)

        briefing = MorningBriefing(
            briefing_date=target_date,
            language=language,
            favorite_teams=favs,
            watchlist_players=watchlist,
            tone=resolved_tone,
            storylines=storylines,
            chapters=chapters,
            script=script,
            sentences=sentences,
            audio_path=audio_path,
            grounding=grounding,
        )

        cache_dir.mkdir(parents=True, exist_ok=True)
        json_path.write_text(briefing.model_dump_json(indent=2), encoding="utf-8")
        return briefing, False
