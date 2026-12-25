"""Tool Registry & Dispatcher wrapping DuckDB NBAWarehouse and HybridRetriever."""

from __future__ import annotations

import re
import time
from typing import Any, Literal

from nba_voice_agent.retrieval import HybridRetriever
from nba_voice_agent.schemas import ToolCallRecord
from nba_voice_agent.warehouse import NBAWarehouse, normalize_team_code

_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_RELATIVE_DATE_TOKENS: frozenset[str] = frozenset(
    {
        "last_night",
        "yesterday",
        "today",
        "this_week",
        "latest",
        "anoche",
        "ayer",
        "hoy",
        "esta_semana",
    }
)


def _normalize_game_date(value: Any) -> str | None:
    """Keep explicit YYYY-MM-DD dates; map relative tokens or blanks to None (latest slate)."""
    if value is None:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    if raw.lower().replace(" ", "_") in _RELATIVE_DATE_TOKENS:
        return None
    if _ISO_DATE_RE.match(raw):
        return raw
    # Compact YYYYMMDD normalization
    if len(raw) == 8 and raw.isdigit():
        return f"{raw[:4]}-{raw[4:6]}-{raw[6:8]}"
    return None


def _coerce_int(value: Any, default: int, *, minimum: int = 1, maximum: int = 50) -> int:
    if value is None:
        return default
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, parsed))


def _coerce_str(value: Any) -> str | None:
    if value is None:
        return None
    cleaned = str(value).strip()
    return cleaned if cleaned else None


_LEADER_CATEGORY_ALIASES: dict[str, str] = {
    "points": "points",
    "point": "points",
    "pts": "points",
    "ppg": "points",
    "scoring": "points",
    "scorers": "points",
    "puntos": "points",
    "anotacion": "points",
    "rebounds": "rebounds",
    "rebound": "rebounds",
    "reb": "rebounds",
    "rpg": "rebounds",
    "rebotes": "rebounds",
    "assists": "assists",
    "assist": "assists",
    "ast": "assists",
    "apg": "assists",
    "asistencias": "assists",
    "steals": "steals",
    "steal": "steals",
    "stl": "steals",
    "spg": "steals",
    "robos": "steals",
    "blocks": "blocks",
    "block": "blocks",
    "blk": "blocks",
    "bpg": "blocks",
    "tapones": "blocks",
    "three_pointers": "three_pointers",
    "threes": "three_pointers",
    "3pm": "three_pointers",
    "3pt": "three_pointers",
    "fg3m": "three_pointers",
    "triples": "three_pointers",
    "fg_pct": "fg_pct",
    "fg%": "fg_pct",
    "fg3_pct": "fg3_pct",
    "3p%": "fg3_pct",
    "per": "per",
}


def _normalize_leader_category(value: Any) -> str:
    raw = _coerce_str(value)
    if not raw:
        return "points"
    key = raw.lower().replace("-", "_").replace(" ", "_")
    return _LEADER_CATEGORY_ALIASES.get(key, key)


def _coerce_str_list(value: Any) -> list[str] | None:
    if value is None:
        return None
    if isinstance(value, str):
        items = [part.strip() for part in value.split(",") if part.strip()]
        return items or None
    if isinstance(value, (list, tuple, set)):
        items = [str(item).strip() for item in value if str(item).strip()]
        return items or None
    return None


class NBAToolbox:
    """OpenAI-compatible tool registry and deterministic dispatcher for the NBA Voice Agent."""

    def __init__(
        self,
        warehouse: NBAWarehouse,
        retriever: HybridRetriever,
        *,
        default_rag_mode: Literal["hybrid", "bm25", "dense"] = "hybrid",
    ) -> None:
        self.warehouse = warehouse
        self.retriever = retriever
        self.default_rag_mode = default_rag_mode

    def get_openai_tool_schemas(self, include_rag: bool = True) -> list[dict[str, Any]]:
        """Return exact OpenAI function-calling JSON schemas for all NBA analytics & RAG tools."""
        schemas: list[dict[str, Any]] = [
            {
                "type": "function",
                "function": {
                    "name": "get_nightly_slate",
                    "description": (
                        "Return all NBA games from a nightly slate ordered by excitement index."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "game_date": {
                                "type": "string",
                                "description": (
                                    "Optional date in YYYY-MM-DD format. Omit for the latest slate."
                                ),
                            }
                        },
                        "required": [],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "get_game_box_score",
                    "description": (
                        "Return full game summary, player box scores, top performers, and "
                        "Dean Oliver Four Factors comparison for a specific NBA game."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "team": {
                                "type": "string",
                                "description": "Team code, city, or nickname (e.g. BOS, Celtics).",
                            },
                            "game_id": {
                                "type": "string",
                                "description": "Optional explicit NBA game_id.",
                            },
                            "game_date": {
                                "type": "string",
                                "description": "Optional game date in YYYY-MM-DD format.",
                            },
                        },
                        "required": [],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "get_player_recent_form",
                    "description": (
                        "Return a player's latest box score, rolling last-N averages, "
                        "season baseline, and hot/cold trend from DuckDB analytical views."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "player_name": {
                                "type": "string",
                                "description": "Canonical player name (e.g. Nikola Jokic).",
                            },
                            "last_n": {
                                "type": "integer",
                                "description": "Number of recent games to average (default 5).",
                                "default": 5,
                            },
                        },
                        "required": ["player_name"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "get_team_analytics",
                    "description": (
                        "Return season team advanced analytics: record, conference rank, "
                        "ORtg, DRtg, NetRtg, Pace, Four Factors, Last 10, and streak."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "team": {
                                "type": "string",
                                "description": "Team abbreviation, city, or nickname.",
                            }
                        },
                        "required": ["team"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "compare_players",
                    "description": (
                        "Compare two NBA players head-to-head across recent rolling averages, "
                        "latest game stats, true shooting percentage, and Game Score."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "player_a": {
                                "type": "string",
                                "description": "First player's name.",
                            },
                            "player_b": {
                                "type": "string",
                                "description": "Second player's name.",
                            },
                            "last_n": {
                                "type": "integer",
                                "description": "Number of recent games to compare (default 5).",
                                "default": 5,
                            },
                        },
                        "required": ["player_a", "player_b"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "get_clutch_play_by_play",
                    "description": (
                        "Return clutch fourth-quarter and overtime play-by-play events plus "
                        "the decisive scoring run for a game."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "team": {
                                "type": "string",
                                "description": "Team abbreviation, city, or nickname.",
                            },
                            "game_id": {
                                "type": "string",
                                "description": "Optional explicit NBA game_id.",
                            },
                            "game_date": {
                                "type": "string",
                                "description": "Optional game date in YYYY-MM-DD format.",
                            },
                        },
                        "required": [],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "rank_storylines",
                    "description": (
                        "Rank the top NBA storylines from a slate using Excitement Index, "
                        "overtime/upset/triple-double tags, and favorite-team boosts."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "game_date": {
                                "type": "string",
                                "description": "Optional date in YYYY-MM-DD format.",
                            },
                            "favorite_teams": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": "Optional list of favorite 3-letter team codes.",
                            },
                            "top_k": {
                                "type": "integer",
                                "description": "Maximum storylines to return (default 5).",
                                "default": 5,
                            },
                        },
                        "required": [],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "get_standings",
                    "description": (
                        "Return NBA standings ordered by conference rank with Net Rating "
                        "and recent form."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "conference": {
                                "type": "string",
                                "enum": ["East", "West"],
                                "description": "Optional conference filter (East or West).",
                            }
                        },
                        "required": [],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "get_season_leaders",
                    "description": (
                        "Return NBA season statistical leaders for a category such as "
                        "points, rebounds, assists, steals, blocks, three_pointers, fg_pct, fg3_pct, or per."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "category": {
                                "type": "string",
                                "enum": [
                                    "points",
                                    "rebounds",
                                    "assists",
                                    "steals",
                                    "blocks",
                                    "three_pointers",
                                    "fg_pct",
                                    "fg3_pct",
                                    "per",
                                ],
                                "description": "Statistical category (default points).",
                                "default": "points",
                            },
                            "top_k": {
                                "type": "integer",
                                "description": "Maximum number of leaders to return (default 8).",
                                "default": 8,
                            },
                        },
                        "required": [],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "get_upcoming_schedule",
                    "description": (
                        "Return upcoming scheduled NBA games over the next few days, "
                        "optionally filtered by team."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "team": {
                                "type": "string",
                                "description": (
                                    "Optional team abbreviation, city, or nickname (e.g. LAL, Lakers)."
                                ),
                            },
                            "days_ahead": {
                                "type": "integer",
                                "description": "Number of upcoming days to inspect (default 3).",
                                "default": 3,
                            },
                        },
                        "required": [],
                    },
                },
            },
        ]

        if include_rag:
            schemas.append(
                {
                    "type": "function",
                    "function": {
                        "name": "search_nba_context",
                        "description": (
                            "Search unstructured NBA recaps, injury reports, coach quotes, and "
                            "league news using Hybrid BM25 + dense vector retrieval with RRF."
                        ),
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "query": {
                                    "type": "string",
                                    "description": "Natural language search query.",
                                },
                                "top_k": {
                                    "type": "integer",
                                    "description": "Number of top hits to return (default 4).",
                                    "default": 4,
                                },
                                "mode": {
                                    "type": "string",
                                    "enum": ["hybrid", "bm25", "dense"],
                                    "description": "Retrieval mode (default hybrid).",
                                    "default": "hybrid",
                                },
                                "team_filter": {
                                    "type": "string",
                                    "description": "Optional 3-letter NBA team code filter.",
                                },
                                "doc_type": {
                                    "type": "string",
                                    "enum": ["recap", "injury", "news"],
                                    "description": "Optional document category filter.",
                                },
                            },
                            "required": ["query"],
                        },
                    },
                }
            )

        return schemas

    def execute(self, tool_name: str, arguments: dict[str, Any] | None = None) -> ToolCallRecord:
        """Validate arguments, invoke the target tool, and return an instrumented ToolCallRecord."""
        raw_args = dict(arguments or {})
        t0 = time.perf_counter()

        try:
            output, row_count, normalized_args = self._dispatch(tool_name, raw_args)
            duration_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            return ToolCallRecord(
                tool_name=tool_name,
                arguments=normalized_args,
                duration_ms=duration_ms,
                success=True,
                row_count=row_count,
                output=output,
                error=None,
            )
        except Exception as exc:
            duration_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            return ToolCallRecord(
                tool_name=tool_name,
                arguments=raw_args,
                duration_ms=duration_ms,
                success=False,
                row_count=0,
                output={},
                error=str(exc),
            )

    def _dispatch(
        self, tool_name: str, args: dict[str, Any]
    ) -> tuple[dict[str, Any], int, dict[str, Any]]:
        if tool_name == "get_nightly_slate":
            game_date = _normalize_game_date(args.get("game_date") or args.get("date"))
            games = self.warehouse.get_nightly_slate(game_date=game_date)
            resolved_date = (
                game_date
                or (games[0].game_date if games else None)
                or self.warehouse.get_latest_game_date()
            )
            norm_args: dict[str, Any] = {}
            if game_date:
                norm_args["game_date"] = game_date
            return (
                {
                    "game_date": resolved_date,
                    "games": [g.model_dump() for g in games],
                },
                len(games),
                norm_args,
            )

        if tool_name == "get_game_box_score":
            team = _coerce_str(args.get("team") or args.get("team_abbr") or args.get("team_code"))
            game_id = _coerce_str(args.get("game_id"))
            game_date = _normalize_game_date(args.get("game_date") or args.get("date"))
            norm_args = {
                k: v
                for k, v in (
                    ("team", normalize_team_code(team) if team else None),
                    ("game_id", game_id),
                    ("game_date", game_date),
                )
                if v is not None
            }
            res = self.warehouse.get_game_box_score(
                team=team, game_id=game_id, game_date=game_date
            )
            if res.get("found"):
                combined_players = sorted(
                    list(res.get("home_players", [])) + list(res.get("away_players", [])),
                    key=lambda p: (p.get("points", 0), p.get("game_score", 0)),
                    reverse=True,
                )
                res["players"] = combined_players
                row_count = len(combined_players)
            else:
                res["players"] = []
                row_count = 0
            return res, row_count, norm_args

        if tool_name == "get_player_recent_form":
            player_name = _coerce_str(
                args.get("player_name") or args.get("player") or args.get("name")
            )
            if not player_name:
                raise ValueError("Missing required argument 'player_name'.")
            last_n = _coerce_int(args.get("last_n") or args.get("limit"), default=5, maximum=25)
            norm_args = {"player_name": player_name, "last_n": last_n}
            res = self.warehouse.get_player_recent_form(player_name=player_name, last_n=last_n)
            if res.get("found"):
                # Provide standard aliases consumed by downstream synthesizers
                res["averages"] = dict(res.get("rolling_averages") or {})
                res["games"] = list(res.get("game_log") or [])
                row_count = int(res.get("games_sampled") or len(res["games"]))
            else:
                row_count = 0
            return res, row_count, norm_args

        if tool_name == "get_team_analytics":
            team = _coerce_str(args.get("team") or args.get("team_abbr") or args.get("team_code"))
            if not team:
                raise ValueError("Missing required argument 'team'.")
            team_code = normalize_team_code(team) or team
            norm_args = {"team": team_code}
            analytics = self.warehouse.get_team_analytics(team=team)
            if analytics is None:
                return (
                    {"found": False, "team": team_code, "error": f"No analytics found for '{team}'."},
                    0,
                    norm_args,
                )
            payload = analytics.model_dump()
            payload["found"] = True
            return payload, 1, norm_args

        if tool_name == "compare_players":
            player_a = _coerce_str(args.get("player_a") or args.get("player1"))
            player_b = _coerce_str(args.get("player_b") or args.get("player2"))
            if (not player_a or not player_b) and isinstance(args.get("players"), list):
                plist = [str(p).strip() for p in args["players"] if str(p).strip()]
                if len(plist) >= 2:
                    player_a = player_a or plist[0]
                    player_b = player_b or plist[1]
            if not player_a or not player_b:
                raise ValueError("Missing required arguments 'player_a' and 'player_b'.")
            last_n = _coerce_int(args.get("last_n") or args.get("limit"), default=5, maximum=25)
            norm_args = {"player_a": player_a, "player_b": player_b, "last_n": last_n}
            res = self.warehouse.compare_players(
                player_a=player_a, player_b=player_b, last_n=last_n
            )
            if res.get("found"):
                for side in ("player_a", "player_b"):
                    p_dict = res.get(side)
                    if isinstance(p_dict, dict) and "rolling_averages" in p_dict:
                        p_dict["averages"] = dict(p_dict["rolling_averages"])
                        p_dict["games"] = list(p_dict.get("game_log") or [])
                row_count = 2
            else:
                row_count = 0
            return res, row_count, norm_args

        if tool_name == "get_clutch_play_by_play":
            team = _coerce_str(args.get("team") or args.get("team_abbr") or args.get("team_code"))
            game_id = _coerce_str(args.get("game_id"))
            game_date = _normalize_game_date(args.get("game_date") or args.get("date"))
            norm_args = {
                k: v
                for k, v in (
                    ("team", normalize_team_code(team) if team else None),
                    ("game_id", game_id),
                    ("game_date", game_date),
                )
                if v is not None
            }
            res = self.warehouse.get_clutch_play_by_play(
                team=team, game_id=game_id, game_date=game_date
            )
            row_count = int(res.get("clutch_play_count", 0)) if res.get("found") else 0
            return res, row_count, norm_args

        if tool_name == "rank_storylines":
            game_date = _normalize_game_date(args.get("game_date") or args.get("date"))
            favs = _coerce_str_list(args.get("favorite_teams"))
            top_k = _coerce_int(args.get("top_k") or args.get("limit"), default=5, maximum=15)
            norm_args = {"top_k": top_k}
            if game_date:
                norm_args["game_date"] = game_date
            if favs:
                norm_args["favorite_teams"] = favs
            storylines = self.warehouse.rank_storylines(
                game_date=game_date, favorite_teams=favs, top_k=top_k
            )
            resolved_date = game_date or self.warehouse.get_latest_game_date()
            return (
                {
                    "game_date": resolved_date,
                    "storylines": [item.model_dump() for item in storylines],
                },
                len(storylines),
                norm_args,
            )

        if tool_name == "get_standings":
            raw_conf = _coerce_str(args.get("conference") or args.get("conf"))
            conference: str | None = None
            if raw_conf:
                low = raw_conf.lower()
                if low.startswith("e"):
                    conference = "East"
                elif low.startswith("w") or low.startswith("o"):
                    conference = "West"
            norm_args = {"conference": conference} if conference else {}
            standings = self.warehouse.get_standings(conference=conference)
            return (
                {
                    "conference": conference or "All",
                    "standings": [t.model_dump() for t in standings],
                },
                len(standings),
                norm_args,
            )

        if tool_name == "get_season_leaders":
            category = _normalize_leader_category(args.get("category") or args.get("stat"))
            top_k = _coerce_int(args.get("top_k") or args.get("limit"), default=8, maximum=25)
            norm_args = {"category": category, "top_k": top_k}
            fn = getattr(self.warehouse, "get_season_leaders", None)
            leaders = fn(category=category, top_k=top_k) if callable(fn) else []
            serialized = [
                item.model_dump() if hasattr(item, "model_dump") else dict(item)
                for item in (leaders or [])
            ]
            return (
                {
                    "found": len(serialized) > 0,
                    "category": category,
                    "leaders": serialized,
                },
                len(serialized),
                norm_args,
            )

        if tool_name == "get_upcoming_schedule":
            raw_team = _coerce_str(args.get("team") or args.get("team_abbr") or args.get("team_code"))
            team_code = normalize_team_code(raw_team) if raw_team else None
            days_ahead = _coerce_int(
                args.get("days_ahead") or args.get("days"),
                default=3,
                minimum=1,
                maximum=14,
            )
            norm_args = {"days_ahead": days_ahead}
            if team_code:
                norm_args["team"] = team_code
            fn = getattr(self.warehouse, "get_upcoming_schedule", None)
            games = fn(team=team_code, days_ahead=days_ahead) if callable(fn) else []
            serialized = [
                g.model_dump() if hasattr(g, "model_dump") else dict(g)
                for g in (games or [])
            ]
            return (
                {
                    "found": len(serialized) > 0,
                    "team": team_code,
                    "days_ahead": days_ahead,
                    "games": serialized,
                },
                len(serialized),
                norm_args,
            )

        if tool_name == "search_nba_context":
            query = _coerce_str(args.get("query") or args.get("q") or args.get("search_query"))
            if not query:
                raise ValueError("Missing required argument 'query'.")
            top_k = _coerce_int(args.get("top_k") or args.get("limit"), default=4, maximum=15)
            raw_mode = (_coerce_str(args.get("mode")) or self.default_rag_mode).lower()
            mode: Literal["hybrid", "bm25", "dense"] = (
                raw_mode if raw_mode in ("hybrid", "bm25", "dense") else self.default_rag_mode
            )  # type: ignore[assignment]
            raw_team = _coerce_str(args.get("team_filter") or args.get("team"))
            team_filter = normalize_team_code(raw_team) if raw_team else None
            raw_doc_type = _coerce_str(args.get("doc_type") or args.get("category"))
            doc_type = (
                raw_doc_type.lower()
                if raw_doc_type and raw_doc_type.lower() in ("recap", "injury", "news")
                else None
            )
            norm_args = {"query": query, "top_k": top_k, "mode": mode}
            if team_filter:
                norm_args["team_filter"] = team_filter
            if doc_type:
                norm_args["doc_type"] = doc_type

            hits = self.retriever.search(
                query=query,
                top_k=top_k,
                mode=mode,
                team_filter=team_filter,
                doc_type=doc_type,
            )
            return (
                {
                    "query": query,
                    "mode": mode,
                    "hits": [h.model_dump() for h in hits],
                },
                len(hits),
                norm_args,
            )

        raise ValueError(f"Unknown tool: '{tool_name}'")
