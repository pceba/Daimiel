"""FastAPI REST & Real-Time WebSocket Streaming Voice Server for NBA Morning Voice Agent."""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import mimetypes
import os
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import httpx
from fastapi import (
    FastAPI,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from nba_voice_agent.agent import NBAVoiceAgent
from nba_voice_agent.briefing import MorningBriefingService
from nba_voice_agent.config import PROJECT_ROOT, Settings, get_settings
from nba_voice_agent.entities import NBAEntityResolver
from nba_voice_agent.ingest.snapshot_builder import build_eval_snapshot
from nba_voice_agent.ingest.sync_nba import sync_nba_data
from nba_voice_agent.profile_store import UserProfileStore
from nba_voice_agent.providers.llm import create_llm_provider
from nba_voice_agent.providers.stt import create_stt_provider
from nba_voice_agent.providers.tts import VOICE_CATALOG, create_tts_provider
from nba_voice_agent.retrieval import HybridRetriever
from nba_voice_agent.schemas import TurnResponse, UserProfile
from nba_voice_agent.telemetry import TelemetryStore, summarize_latencies
from nba_voice_agent.tools import NBAToolbox
from nba_voice_agent.warehouse import (
    NBAWarehouse,
    normalize_leader_category,
    pad_recent_form,
)

mimetypes.add_type("application/manifest+json", ".webmanifest")

logger = logging.getLogger(__name__)

_MIME_TO_FILENAME: dict[str, str] = {
    "audio/webm": "audio.webm",
    "audio/ogg": "audio.ogg",
    "audio/mp4": "audio.mp4",
    "audio/mpeg": "audio.mp3",
    "audio/mp3": "audio.mp3",
    "audio/wav": "audio.wav",
    "audio/x-wav": "audio.wav",
}


# ---------------------------------------------------------------------------
# Request / Response Models
# ---------------------------------------------------------------------------


class ChatRequest(BaseModel):
    message: str
    session_id: str | None = None
    language: Literal["es", "en"] | None = None
    with_audio: bool = False


class SyncRequest(BaseModel):
    date: str | None = None
    source: Literal["espn", "snapshot"] = "espn"


_ESPN_LOGO_CODE: dict[str, str] = {
    "GSW": "gs",
    "NOP": "no",
    "NYK": "ny",
    "SAS": "sa",
    "UTA": "utah",
    "WAS": "wsh",
}

_PROVIDER_MODEL_PRESETS: dict[str, list[dict[str, str]]] = {
    "gemini": [
        {"id": "gemini-helium", "label": "Gemini Helium (modelo avanzado)"},
        {"id": "gemini-3-flash-preview", "label": "Gemini 3 Flash (Preview · rápido)"},
        {"id": "gemini-3.1-pro-preview", "label": "Gemini 3.1 Pro (Preview · razonamiento)"},
        {"id": "gemini-3.1-flash-lite-preview", "label": "Gemini 3.1 Flash-Lite (ultra-rápido)"},
        {"id": "gemini-2.5-pro", "label": "Gemini 2.5 Pro (alta precisión)"},
        {"id": "gemini-2.5-flash", "label": "Gemini 2.5 Flash (equilibrado)"},
    ],
    "groq": [
        {"id": "llama-3.3-70b-versatile", "label": "Llama 3.3 70B Versatile (Gratis · ~150ms)"},
        {"id": "llama-3.1-8b-instant", "label": "Llama 3.1 8B Instant (Ultra-rápido)"},
        {"id": "qwen/qwen3-32b", "label": "Qwen 3 32B"},
    ],
    "openai": [
        {"id": "gpt-4.1-mini", "label": "GPT-4.1 Mini"},
        {"id": "gpt-4.1", "label": "GPT-4.1"},
        {"id": "gpt-4o-mini", "label": "GPT-4o Mini"},
        {"id": "gpt-4o", "label": "GPT-4o"},
    ],
    "ollama": [
        {"id": "qwen3.5:4b", "label": "Qwen 3.5 4B (local rápido)"},
        {"id": "qwen3.5:9b", "label": "Qwen 3.5 9B (local avanzado)"},
        {"id": "gemma4:e4b-it-qat", "label": "Gemma 4 E4B (local)"},
    ],
    "mock": [
        {"id": "mock-deterministic", "label": "Mock determinista ($0 offline)"},
    ],
}


def _team_logo_url(team_code: str) -> str:
    code = (team_code or "").strip().upper()
    slug = _ESPN_LOGO_CODE.get(code, code.lower())
    return f"https://a.espncdn.com/i/teamlogos/nba/500/scoreboard/{slug}.png"


class ModelCatalogRequest(BaseModel):
    provider: Literal["mock", "groq", "gemini", "ollama", "openai"]
    api_key: str | None = None
    ollama_base_url: str | None = None
class FavoritesConfigRequest(BaseModel):
    favorite_teams: list[str] = Field(default_factory=list)
    language: Literal["es", "en"] | None = None


class ProviderConfigRequest(BaseModel):
    llm_provider: Literal["mock", "groq", "gemini", "ollama", "openai"]
    api_key: str | None = None
    model: str | None = None
    stt_provider: Literal["mock", "groq", "faster_whisper"] | None = None
    tts_provider: Literal["mock", "edge", "gemini", "local"] | None = None
    tts_voice: str | None = None
    ollama_base_url: str | None = None
    persist_env: bool = True


class ProfileUpdateRequest(BaseModel):
    favorite_teams: list[str] | None = None
    watchlist_players: list[str] | None = None
    briefing_tone: Literal["express", "radio", "analytic"] | None = None
    language: Literal["es", "en"] | None = None


class ChapterBriefingRequest(BaseModel):
    chapter_id: Literal["favorites", "top_game", "watchlist", "around_league"]
    date: str | None = None
    language: Literal["es", "en"] | None = None
    tone: Literal["express", "radio", "analytic"] | None = None
    with_audio: bool = True


# ---------------------------------------------------------------------------
# Internal Helpers
# ---------------------------------------------------------------------------


def _normalize_language(
    value: str | None, *, default: Literal["es", "en"] | None = None
) -> Literal["es", "en"] | None:
    if value is None:
        return default
    cleaned = value.strip().lower()
    if not cleaned:
        return default
    if cleaned in ("es", "en"):
        return cleaned  # type: ignore[return-value]
    raise HTTPException(status_code=422, detail=f"Unsupported language: {value!r}")


def _filename_from_mime(mime_type: str | None) -> str:
    if not mime_type:
        return "audio.webm"
    base_mime = mime_type.split(";", 1)[0].strip().lower()
    return _MIME_TO_FILENAME.get(base_mime, "audio.webm")


def _audio_mime_for_path(audio_path: Path) -> str:
    ext = audio_path.suffix.lower()
    if ext == ".mp3":
        return "audio/mpeg"
    if ext == ".wav":
        return "audio/wav"
    if ext == ".ogg":
        return "audio/ogg"
    return "audio/mpeg"


def _active_model_name(st: Settings) -> str:
    if st.llm_provider == "groq":
        return st.groq_model
    if st.llm_provider == "gemini":
        return st.gemini_model
    if st.llm_provider == "ollama":
        return st.ollama_model
    if st.llm_provider == "openai":
        return st.openai_model
    return "mock-deterministic"


def _persist_env_updates(updates: dict[str, str]) -> None:
    """Safely upsert key=value pairs into project .env (gitignored)."""
    env_path = PROJECT_ROOT / ".env"
    existing_lines: list[str] = []
    if env_path.is_file():
        existing_lines = env_path.read_text(encoding="utf-8").splitlines()

    seen: set[str] = set()
    new_lines: list[str] = []
    for line in existing_lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            k = stripped.split("=", 1)[0].strip()
            if k in updates:
                new_lines.append(f"{k}={updates[k]}")
                seen.add(k)
                continue
        new_lines.append(line)

    for k, v in updates.items():
        if k not in seen:
            new_lines.append(f"{k}={v}")

    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


def _bootstrap_if_missing(settings: Settings) -> None:
    """Sync live ESPN NBA data for nba_live.duckdb, or build deterministic eval snapshot."""
    if not settings.db_path.exists():
        # Never block container startup on external ESPN network calls in Cloud Run
        # or when NBA_AGENT_SKIP_LIVE_BOOTSTRAP=true; start immediately with snapshot.
        on_cloud_run = bool(os.environ.get("K_SERVICE"))
        if (
            settings.db_path.name == "nba_live.duckdb"
            and not settings.skip_live_bootstrap
            and not on_cloud_run
        ):
            try:
                logger.info("Bootstrapping live ESPN NBA data at %s", settings.db_path)
                sync_nba_data(
                    db_path=settings.db_path,
                    corpus_path=settings.corpus_path,
                    days_back=4,
                )
                return
            except Exception as exc:
                logger.warning("Live ESPN bootstrap failed (%s); falling back to snapshot.", exc)
        logger.info("Bootstrapping NBA eval snapshot at %s", settings.db_path)
        build_eval_snapshot(db_path=settings.db_path, corpus_path=settings.corpus_path)


def _reload_data_services(app: FastAPI) -> None:
    """Re-open DuckDB warehouse & reload HybridRetriever + entity resolver on app.state."""
    settings: Settings = app.state.settings
    _bootstrap_if_missing(settings)

    warehouse = NBAWarehouse(db_path=settings.db_path, read_only=True)
    retriever = HybridRetriever.from_jsonl(settings.corpus_path)

    app.state.warehouse = warehouse
    app.state.retriever = retriever

    agent: NBAVoiceAgent = app.state.agent
    agent.warehouse = warehouse
    agent.retriever = retriever
    agent.toolbox = NBAToolbox(
        warehouse=warehouse,
        retriever=retriever,
        default_rag_mode=agent.rag_mode,
    )
    agent.entity_resolver = NBAEntityResolver(
        known_players=warehouse.get_active_roster_names()
    )

    briefing_service: MorningBriefingService = app.state.briefing_service
    briefing_service.warehouse = warehouse
    briefing_service.retriever = retriever
    briefing_service.toolbox = NBAToolbox(warehouse=warehouse, retriever=retriever)


# ---------------------------------------------------------------------------
# FastAPI Application Factory
# ---------------------------------------------------------------------------


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and wire the FastAPI REST + WebSocket NBA Voice Agent application."""
    active_settings = settings.model_copy(deep=True) if settings is not None else get_settings()
    _bootstrap_if_missing(active_settings)

    profile_store = UserProfileStore(active_settings.profile_path)
    if active_settings.profile_path.is_file():
        persisted_profile = profile_store.load(active_settings)
        active_settings.favorite_teams = list(persisted_profile.favorite_teams)
        active_settings.watchlist_players = list(persisted_profile.watchlist_players)
        active_settings.briefing_tone = persisted_profile.briefing_tone
        active_settings.language = persisted_profile.language

    warehouse = NBAWarehouse(db_path=active_settings.db_path, read_only=True)
    retriever = HybridRetriever.from_jsonl(active_settings.corpus_path)
    telemetry = TelemetryStore(active_settings.trace_path)
    agent = NBAVoiceAgent(
        settings=active_settings,
        warehouse=warehouse,
        retriever=retriever,
        telemetry=telemetry,
    )
    briefing_service = MorningBriefingService(
        settings=active_settings,
        warehouse=warehouse,
        retriever=retriever,
        tts_provider=agent.tts_provider,
        llm_provider=agent.llm_provider,
    )

    @asynccontextmanager
    async def lifespan(fastapi_app: FastAPI) -> AsyncIterator[None]:
        if getattr(fastapi_app.state.warehouse, "_closed", False):
            _reload_data_services(fastapi_app)
        try:
            yield
        finally:
            wh = getattr(fastapi_app.state, "warehouse", None)
            if wh is not None:
                with suppress(Exception):
                    wh.close()

    fastapi_app = FastAPI(
        title="NBA Morning Voice Agent",
        description="Real-time streaming NBA Morning Voice Agent with DuckDB analytics, Hybrid RAG, grounding verification, and telemetry.",
        version="0.1.0",
        lifespan=lifespan,
    )

    fastapi_app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @fastapi_app.middleware("http")
    async def pwa_headers_middleware(request: Request, call_next: Any) -> Any:
        response = await call_next(request)
        if request.url.path == "/sw.js":
            response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
            response.headers["Service-Worker-Allowed"] = "/"
        return response

    fastapi_app.state.settings = active_settings
    fastapi_app.state.profile_store = profile_store
    fastapi_app.state.warehouse = warehouse
    fastapi_app.state.retriever = retriever
    fastapi_app.state.telemetry = telemetry
    fastapi_app.state.agent = agent
    fastapi_app.state.briefing_service = briefing_service
    fastapi_app.state.sync_lock = asyncio.Lock()
    fastapi_app.state.eval_summary_path = PROJECT_ROOT / "reports" / "eval_summary.json"

    # -----------------------------------------------------------------------
    # REST Endpoints
    # -----------------------------------------------------------------------

    @fastapi_app.get("/health")
    async def health() -> dict[str, Any]:
        st: Settings = fastapi_app.state.settings
        wh: NBAWarehouse = fastapi_app.state.warehouse
        return {
            "status": "ok",
            "latest_date": wh.get_latest_game_date(),
            "providers": {
                "llm": st.llm_provider,
                "model": _active_model_name(st),
                "stt": st.stt_provider,
                "tts": st.tts_provider,
                "tts_voice": st.active_tts_voice,
            },
            "favorite_teams": list(st.favorite_teams),
            "watchlist_players": list(st.watchlist_players),
            "briefing_tone": st.briefing_tone,
            "language": st.language,
        }

    @fastapi_app.get("/api/slate")
    async def get_slate(date: str | None = Query(default=None)) -> dict[str, Any]:
        st: Settings = fastapi_app.state.settings
        wh: NBAWarehouse = fastapi_app.state.warehouse
        available_dates = wh.get_available_dates(limit=7)
        target_date = date.strip() if date and date.strip() else wh.get_latest_game_date()
        games = wh.get_nightly_slate(target_date)
        storylines = wh.rank_storylines(
            game_date=target_date,
            favorite_teams=list(st.favorite_teams),
            top_k=12,
        )
        story_by_gid = {s.game_id: s for s in storylines}
        enriched_games: list[dict[str, Any]] = []
        for g in games:
            gd = g.model_dump()
            gd["home_logo"] = _team_logo_url(g.home_team)
            gd["away_logo"] = _team_logo_url(g.away_team)
            st_item = story_by_gid.get(g.game_id)
            gd["top_performer"] = st_item.top_performer if st_item else ""
            gd["tags"] = st_item.tags if st_item else []
            enriched_games.append(gd)

        upcoming_rows = wh.get_upcoming_schedule(days_ahead=3)
        enriched_upcoming: list[dict[str, Any]] = []
        for u in upcoming_rows:
            ud = u.model_dump()
            ud["home_logo"] = _team_logo_url(u.home_team)
            ud["away_logo"] = _team_logo_url(u.away_team)
            enriched_upcoming.append(ud)

        return {
            "date": target_date,
            "available_dates": available_dates,
            "games": enriched_games,
            "storylines": [s.model_dump() for s in storylines],
            "upcoming": enriched_upcoming,
        }

    @fastapi_app.get("/api/standings")
    async def get_standings() -> dict[str, Any]:
        wh: NBAWarehouse = fastapi_app.state.warehouse
        recent_by_team = wh.get_all_teams_recent_form(limit=5)
        east = [
            {
                **t.model_dump(),
                "logo": _team_logo_url(t.team),
                "recent_form": pad_recent_form(
                    recent_by_team.get(t.team.upper(), []),
                    streak=t.streak,
                    last_10=t.last_10,
                    limit=5,
                ),
            }
            for t in wh.get_standings(conference="East")
        ]
        west = [
            {
                **t.model_dump(),
                "logo": _team_logo_url(t.team),
                "recent_form": pad_recent_form(
                    recent_by_team.get(t.team.upper(), []),
                    streak=t.streak,
                    last_10=t.last_10,
                    limit=5,
                ),
            }
            for t in wh.get_standings(conference="West")
        ]
        return {"east": east, "west": west}

    @fastapi_app.get("/api/leaders")
    async def get_leaders(
        category: str = Query(default="points"),
        top_k: int = Query(default=10, ge=1, le=25),
    ) -> dict[str, Any]:
        wh: NBAWarehouse = fastapi_app.state.warehouse
        norm_cat = normalize_leader_category(category)
        leaders = [
            {**item.model_dump(), "team_logo": _team_logo_url(item.team)}
            for item in wh.get_season_leaders(category=norm_cat, top_k=top_k)
        ]
        return {
            "category": norm_cat,
            "categories": [
                "points",
                "rebounds",
                "assists",
                "three_pointers",
                "blocks",
                "steals",
                "fg_pct",
                "fg3_pct",
                "per",
            ],
            "leaders": leaders,
        }

    @fastapi_app.get("/api/profile")
    async def get_profile() -> dict[str, Any]:
        st: Settings = fastapi_app.state.settings
        return UserProfile(
            favorite_teams=list(st.favorite_teams),
            watchlist_players=list(st.watchlist_players),
            briefing_tone=st.briefing_tone,
            language=st.language,
        ).model_dump()

    @fastapi_app.post("/api/profile")
    async def update_profile(req: ProfileUpdateRequest) -> dict[str, Any]:
        st: Settings = fastapi_app.state.settings
        store: UserProfileStore = fastapi_app.state.profile_store
        updates: dict[str, Any] = {}
        if req.favorite_teams is not None:
            updates["favorite_teams"] = req.favorite_teams
        if req.watchlist_players is not None:
            updates["watchlist_players"] = req.watchlist_players
        if req.briefing_tone is not None:
            updates["briefing_tone"] = req.briefing_tone
        if req.language is not None:
            updates["language"] = req.language

        saved = store.update(default_settings=st, **updates)
        st.favorite_teams = list(saved.favorite_teams)
        st.watchlist_players = list(saved.watchlist_players)
        st.briefing_tone = saved.briefing_tone
        st.language = saved.language
        return saved.model_dump()

    @fastapi_app.get("/api/config/voices")
    async def get_voices() -> dict[str, Any]:
        return {"voices": VOICE_CATALOG}

    @fastapi_app.get("/api/briefing")
    async def get_briefing(
        date: str | None = Query(default=None),
        language: str | None = Query(default=None),
        tone: Literal["express", "radio", "analytic"] | None = Query(default=None),
        with_audio: bool = Query(default=True),
        refresh: bool = Query(default=False),
    ) -> dict[str, Any]:
        st: Settings = fastapi_app.state.settings
        svc: MorningBriefingService = fastapi_app.state.briefing_service

        target_date = date.strip() if date and date.strip() else None
        resolved_lang = _normalize_language(language, default=st.language) or st.language
        resolved_tone = tone or st.briefing_tone

        t0 = time.perf_counter()
        briefing, was_cached = await svc.generate_briefing(
            game_date=target_date,
            language=resolved_lang,
            favorite_teams=list(st.favorite_teams),
            watchlist_players=list(st.watchlist_players),
            tone=resolved_tone,
            with_audio=with_audio,
            force_refresh=refresh,
        )

        audio_b64: str | None = None
        audio_mime: str | None = None
        if with_audio and briefing.audio_path:
            apath = Path(briefing.audio_path)
            if apath.is_file():
                raw_audio = apath.read_bytes()
                if raw_audio:
                    audio_b64 = base64.b64encode(raw_audio).decode("ascii")
                    audio_mime = _audio_mime_for_path(apath)

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return {
            "briefing": briefing.model_dump(),
            "audio_b64": audio_b64,
            "audio_mime": audio_mime,
            "cached": was_cached,
            "load_ms": round(elapsed_ms, 2),
        }

    @fastapi_app.post("/api/briefing/chapter")
    async def play_briefing_chapter(req: ChapterBriefingRequest) -> dict[str, Any]:
        st: Settings = fastapi_app.state.settings
        svc: MorningBriefingService = fastapi_app.state.briefing_service

        target_date = req.date.strip() if req.date and req.date.strip() else None
        resolved_lang = _normalize_language(req.language, default=st.language) or st.language
        resolved_tone = req.tone or st.briefing_tone

        briefing, _ = await svc.generate_briefing(
            game_date=target_date,
            language=resolved_lang,
            favorite_teams=list(st.favorite_teams),
            watchlist_players=list(st.watchlist_players),
            tone=resolved_tone,
            with_audio=False,
            force_refresh=False,
        )
        chapter = next(
            (c for c in briefing.chapters if c.chapter_id == req.chapter_id),
            None,
        )
        if chapter is None:
            raise HTTPException(
                status_code=404, detail=f"Briefing chapter {req.chapter_id!r} not found."
            )

        audio_b64: str | None = None
        audio_mime: str | None = None
        if req.with_audio:
            raw_bytes, mime = await svc.synthesize_chapter_audio(
                chapter, language=resolved_lang
            )
            if raw_bytes:
                audio_b64 = base64.b64encode(raw_bytes).decode("ascii")
                audio_mime = mime

        return {
            "chapter": chapter.model_dump(),
            "audio_b64": audio_b64,
            "audio_mime": audio_mime,
        }

    @fastapi_app.post("/api/chat", response_model=TurnResponse)
    async def post_chat(req: ChatRequest) -> TurnResponse:
        text = req.message.strip()
        if not text:
            raise HTTPException(status_code=400, detail="Message must not be empty.")
        sid = (req.session_id or "default").strip() or "default"
        ag: NBAVoiceAgent = fastapi_app.state.agent
        return await ag.run_turn(
            text,
            session_id=sid,
            language=req.language,
            with_audio=req.with_audio,
        )

    @fastapi_app.post("/api/voice/turn", response_model=TurnResponse)
    async def post_voice_turn(
        audio: UploadFile = File(...),
        session_id: str = Form("default"),
        language: str | None = Form(None),
        with_audio: bool = Form(True),
    ) -> TurnResponse:
        audio_bytes = await audio.read()
        if not audio_bytes:
            raise HTTPException(status_code=400, detail="Uploaded audio file is empty.")

        resolved_lang = _normalize_language(language, default=None)
        sid = (session_id or "default").strip() or "default"
        filename = audio.filename or _filename_from_mime(audio.content_type)
        ag: NBAVoiceAgent = fastapi_app.state.agent
        return await ag.run_voice_turn(
            audio_bytes,
            session_id=sid,
            language=resolved_lang,
            with_audio=with_audio,
            filename=filename,
        )

    @fastapi_app.post("/api/sync")
    async def post_sync(req: SyncRequest) -> dict[str, Any]:
        st: Settings = fastapi_app.state.settings
        lock: asyncio.Lock = fastapi_app.state.sync_lock

        async with lock:
            # Close read-only handle before DuckDB write/rebuild (critical on Windows)
            with suppress(Exception):
                fastapi_app.state.warehouse.close()

            try:
                if req.source == "snapshot":
                    counts = await asyncio.to_thread(
                        build_eval_snapshot,
                        st.db_path,
                        st.corpus_path,
                    )
                else:
                    dates = [req.date.strip()] if req.date and req.date.strip() else None
                    counts = await asyncio.to_thread(
                        sync_nba_data,
                        db_path=st.db_path,
                        corpus_path=st.corpus_path,
                        dates=dates,
                        days_back=4,
                    )
            except Exception as exc:
                raise HTTPException(
                    status_code=502,
                    detail=f"NBA data sync ({req.source}) failed: {exc}",
                ) from exc
            finally:
                _reload_data_services(fastapi_app)

            latest_date = fastapi_app.state.warehouse.get_latest_game_date()
            return {
                "status": "ok",
                "counts": counts,
                "latest_date": latest_date,
            }

    @fastapi_app.post("/api/sync/live")
    async def post_sync_live() -> dict[str, Any]:
        st: Settings = fastapi_app.state.settings
        lock: asyncio.Lock = fastapi_app.state.sync_lock
        today_iso = datetime.now(UTC).strftime("%Y-%m-%d")

        async with lock:
            # Close read-only handle before DuckDB write (critical on Windows)
            with suppress(Exception):
                fastapi_app.state.warehouse.close()

            try:
                counts = await asyncio.to_thread(
                    sync_nba_data,
                    db_path=st.db_path,
                    corpus_path=st.corpus_path,
                    dates=[today_iso],
                )
            except Exception as exc:
                raise HTTPException(
                    status_code=502,
                    detail=f"NBA live sync ({today_iso}) failed: {exc}",
                ) from exc
            finally:
                _reload_data_services(fastapi_app)

            return {
                "status": "ok",
                "date": today_iso,
                "counts": counts,
            }

    @fastapi_app.get("/api/traces")
    async def get_traces(limit: int = Query(default=25, ge=1, le=500)) -> dict[str, Any]:
        store: TelemetryStore = fastapi_app.state.telemetry
        traces = store.get_recent_traces(limit=limit)
        return {
            "traces": [t.model_dump() for t in traces],
            "summary": summarize_latencies(traces),
        }

    @fastapi_app.get("/api/evals/latest")
    async def get_latest_evals() -> dict[str, Any]:
        eval_path: Path = Path(fastapi_app.state.eval_summary_path)
        if not eval_path.is_file():
            return {
                "available": False,
                "variants": [],
                "generated_at_utc": None,
            }
        try:
            payload = json.loads(eval_path.read_text(encoding="utf-8"))
        except Exception as exc:
            logger.warning("Failed to parse eval summary at %s: %s", eval_path, exc)
            return {
                "available": False,
                "variants": [],
                "generated_at_utc": None,
            }
        if isinstance(payload, dict):
            payload.setdefault("available", True)
            payload.setdefault("variants", [])
            payload.setdefault("generated_at_utc", None)
            return payload
        return {
            "available": False,
            "variants": [],
            "generated_at_utc": None,
        }

    @fastapi_app.post("/api/config/favorites")
    async def update_favorites(req: FavoritesConfigRequest) -> dict[str, Any]:
        st: Settings = fastapi_app.state.settings
        deduped: list[str] = []
        seen: set[str] = set()
        for team in req.favorite_teams:
            code = str(team).strip().upper()
            if code and code not in seen:
                seen.add(code)
                deduped.append(code)

        st.favorite_teams = deduped
        if req.language in ("es", "en"):
            st.language = req.language

        return {
            "favorite_teams": list(st.favorite_teams),
            "language": st.language,
        }

    @fastapi_app.post("/api/config/provider")
    async def update_provider(req: ProviderConfigRequest) -> dict[str, Any]:
        st: Settings = fastapi_app.state.settings
        env_updates: dict[str, str] = {"NBA_AGENT_LLM_PROVIDER": req.llm_provider}

        st.llm_provider = req.llm_provider
        key = (req.api_key or "").strip()
        model = (req.model or "").strip()

        if req.llm_provider == "groq":
            if key:
                st.groq_api_key = key
                env_updates["GROQ_API_KEY"] = key
            if model:
                st.groq_model = model
                env_updates["NBA_AGENT_GROQ_MODEL"] = model
            if req.stt_provider is None and st.groq_api_key:
                st.stt_provider = "groq"
                env_updates["NBA_AGENT_STT_PROVIDER"] = "groq"
        elif req.llm_provider == "gemini":
            if key:
                st.gemini_api_key = key
                env_updates["GEMINI_API_KEY"] = key
            if model:
                st.gemini_model = model
                env_updates["NBA_AGENT_GEMINI_MODEL"] = model
        elif req.llm_provider == "openai":
            if key:
                st.openai_api_key = key
                env_updates["OPENAI_API_KEY"] = key
            if model:
                st.openai_model = model
                env_updates["NBA_AGENT_OPENAI_MODEL"] = model
        elif req.llm_provider == "ollama":
            if req.ollama_base_url and req.ollama_base_url.strip():
                st.ollama_base_url = req.ollama_base_url.strip()
                env_updates["NBA_AGENT_OLLAMA_BASE_URL"] = st.ollama_base_url
            if model:
                st.ollama_model = model
                env_updates["NBA_AGENT_OLLAMA_MODEL"] = model

        if req.stt_provider is not None:
            st.stt_provider = req.stt_provider
            env_updates["NBA_AGENT_STT_PROVIDER"] = req.stt_provider
        if req.tts_provider is not None:
            st.tts_provider = req.tts_provider
            env_updates["NBA_AGENT_TTS_PROVIDER"] = req.tts_provider
        if req.tts_voice and req.tts_voice.strip():
            chosen_voice = req.tts_voice.strip()
            if st.tts_provider == "gemini":
                st.gemini_tts_voice = chosen_voice
                env_updates["NBA_AGENT_GEMINI_TTS_VOICE"] = chosen_voice
            else:
                st.tts_voice_es = chosen_voice
                st.tts_voice_en = chosen_voice
                env_updates["NBA_AGENT_TTS_VOICE_ES"] = chosen_voice
                env_updates["NBA_AGENT_TTS_VOICE_EN"] = chosen_voice

        ag: NBAVoiceAgent = fastapi_app.state.agent
        ag.llm_provider = create_llm_provider(st)
        ag.stt_provider = create_stt_provider(st)
        ag.tts_provider = create_tts_provider(st)

        svc: MorningBriefingService = fastapi_app.state.briefing_service
        svc.tts_provider = ag.tts_provider
        svc.llm_provider = ag.llm_provider

        if req.persist_env:
            with suppress(Exception):
                _persist_env_updates(env_updates)

        return {
            "status": "ok",
            "providers": {
                "llm": st.llm_provider,
                "model": _active_model_name(st),
                "stt": st.stt_provider,
                "tts": st.tts_provider,
                "tts_voice": st.active_tts_voice,
            },
        }

    @fastapi_app.post("/api/config/models")
    async def list_provider_models(req: ModelCatalogRequest) -> dict[str, Any]:
        """Return curated presets plus live-discovered models from the user's provider API."""
        st: Settings = fastapi_app.state.settings
        presets = list(_PROVIDER_MODEL_PRESETS.get(req.provider, []))
        discovered: list[dict[str, str]] = []
        live_fetched = False
        error_msg: str | None = None

        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                if req.provider == "gemini":
                    key = (req.api_key or st.gemini_api_key or "").strip()
                    if key:
                        resp = await client.get(
                            "https://generativelanguage.googleapis.com/v1beta/models",
                            params={"key": key},
                        )
                        resp.raise_for_status()
                        for item in resp.json().get("models", []) or []:
                            methods = item.get("supportedGenerationMethods") or []
                            if "generateContent" not in methods:
                                continue
                            raw_name = str(item.get("name", ""))
                            mid = raw_name.removeprefix("models/")
                            if (
                                not mid
                                or "embedding" in mid.lower()
                                or "imagen" in mid.lower()
                                or "-tts" in mid.lower()
                                or "-image" in mid.lower()
                            ):
                                continue
                            display = str(item.get("displayName") or mid)
                            discovered.append({"id": mid, "label": f"{display} ({mid})"})
                        live_fetched = True
                elif req.provider == "groq":
                    key = (req.api_key or st.groq_api_key or "").strip()
                    if key:
                        resp = await client.get(
                            "https://api.groq.com/openai/v1/models",
                            headers={"Authorization": f"Bearer {key}"},
                        )
                        resp.raise_for_status()
                        for item in resp.json().get("data", []) or []:
                            mid = str(item.get("id", ""))
                            if mid and "whisper" not in mid.lower() and "tts" not in mid.lower():
                                discovered.append({"id": mid, "label": mid})
                        live_fetched = True
                elif req.provider == "openai":
                    key = (req.api_key or st.openai_api_key or "").strip()
                    if key:
                        resp = await client.get(
                            f"{st.openai_base_url.rstrip('/')}/models",
                            headers={"Authorization": f"Bearer {key}"},
                        )
                        resp.raise_for_status()
                        for item in resp.json().get("data", []) or []:
                            mid = str(item.get("id", ""))
                            if mid.startswith(("gpt-", "o1", "o3", "o4")):
                                discovered.append({"id": mid, "label": mid})
                        live_fetched = True
                elif req.provider == "ollama":
                    base = (req.ollama_base_url or st.ollama_base_url).rstrip("/")
                    ollama_root = base[:-3] if base.endswith("/v1") else base
                    resp = await client.get(f"{ollama_root}/api/tags")
                    resp.raise_for_status()
                    for item in resp.json().get("models", []) or []:
                        mid = str(item.get("name", ""))
                        if mid:
                            discovered.append({"id": mid, "label": f"{mid} (Ollama local)"})
                    live_fetched = True
        except Exception as exc:
            error_msg = str(exc)

        # Merge live-discovered models with presets (deduped by id, live first when fetched)
        merged: list[dict[str, str]] = []
        seen: set[str] = set()
        for entry in (discovered + presets) if live_fetched else (presets + discovered):
            mid = entry["id"]
            if mid not in seen:
                seen.add(mid)
                merged.append(entry)

        return {
            "provider": req.provider,
            "live_fetched": live_fetched,
            "models": merged,
            "error": error_msg,
        }

    # -----------------------------------------------------------------------
    # WebSocket Streaming Voice Endpoint: WS /ws/voice/{session_id}
    # -----------------------------------------------------------------------

    @fastapi_app.websocket("/ws/voice/{session_id}")
    async def ws_voice(websocket: WebSocket, session_id: str) -> None:
        await websocket.accept()

        send_lock = asyncio.Lock()
        active_task: asyncio.Task[None] | None = None
        active_cancel_event: asyncio.Event | None = None

        async def _safe_send(payload: dict[str, Any]) -> bool:
            async with send_lock:
                try:
                    await websocket.send_json(payload)
                    return True
                except (WebSocketDisconnect, RuntimeError):
                    return False

        async def _cancel_active_task() -> None:
            nonlocal active_task, active_cancel_event
            if active_cancel_event is not None:
                active_cancel_event.set()
            task = active_task
            active_task = None
            active_cancel_event = None
            if task is not None and not task.done():
                task.cancel()
                with suppress(asyncio.CancelledError, Exception):
                    await task

        async def _stream_agent_turn(
            user_text: str,
            *,
            lang: Literal["es", "en"] | None,
            with_audio: bool,
            stt_ms: float,
            cancel_event: asyncio.Event,
        ) -> None:
            ag: NBAVoiceAgent = fastapi_app.state.agent
            await _safe_send(
                {"type": "status", "stage": "thinking", "detail": "Processing NBA query"}
            )
            async for event in ag.stream_turn(
                user_text,
                session_id=session_id,
                language=lang,
                with_audio=with_audio,
                stt_ms=stt_ms,
                cancel_event=cancel_event,
            ):
                if cancel_event.is_set():
                    return

                etype = event.get("type")
                if etype == "tool_call":
                    rec = event["record"]
                    await _safe_send(
                        {"type": "status", "stage": "tools", "detail": rec.tool_name}
                    )
                    await _safe_send({"type": "tool_call", "record": rec.model_dump()})
                elif etype == "sentence":
                    idx = int(event["index"])
                    await _safe_send(
                        {
                            "type": "status",
                            "stage": "speaking",
                            "detail": f"Sentence {idx + 1}",
                        }
                    )
                    await _safe_send(
                        {
                            "type": "sentence",
                            "index": idx,
                            "text": event["text"],
                            "audio_b64": event.get("audio_b64"),
                            "audio_mime": event.get("audio_mime"),
                            "ttfa_ms": event.get("ttfa_ms"),
                        }
                    )
                elif etype == "interrupted":
                    return
                elif etype == "turn_complete":
                    resp: TurnResponse = event["response"]
                    await _safe_send(
                        {"type": "turn_complete", "response": resp.model_dump()}
                    )
                    await _safe_send(
                        {"type": "status", "stage": "idle", "detail": "turn_complete"}
                    )

        async def _run_text_turn(
            user_text: str,
            lang: Literal["es", "en"] | None,
            with_audio: bool,
            cancel_event: asyncio.Event,
        ) -> None:
            try:
                await _stream_agent_turn(
                    user_text,
                    lang=lang,
                    with_audio=with_audio,
                    stt_ms=0.0,
                    cancel_event=cancel_event,
                )
            except asyncio.CancelledError:
                return
            except Exception as exc:
                if not cancel_event.is_set():
                    await _safe_send({"type": "error", "message": str(exc)})
                    await _safe_send({"type": "status", "stage": "idle", "detail": "error"})

        async def _run_audio_turn(
            audio_b64: str,
            mime_type: str | None,
            lang: Literal["es", "en"] | None,
            with_audio: bool,
            cancel_event: asyncio.Event,
        ) -> None:
            try:
                st: Settings = fastapi_app.state.settings
                ag: NBAVoiceAgent = fastapi_app.state.agent
                wh: NBAWarehouse = fastapi_app.state.warehouse

                await _safe_send(
                    {"type": "status", "stage": "stt", "detail": "Transcribing audio"}
                )
                try:
                    audio_bytes = base64.b64decode(audio_b64, validate=False)
                except Exception as exc:
                    await _safe_send(
                        {"type": "error", "message": f"Invalid base64 audio payload: {exc}"}
                    )
                    await _safe_send({"type": "status", "stage": "idle", "detail": "error"})
                    return

                if not audio_bytes:
                    await _safe_send({"type": "error", "message": "Empty audio payload."})
                    await _safe_send({"type": "status", "stage": "idle", "detail": "error"})
                    return

                roster_names = wh.get_active_roster_names()
                stt_lang = lang or st.language
                filename = _filename_from_mime(mime_type)
                stt_res = await ag.stt_provider.transcribe(
                    audio_bytes,
                    language=stt_lang,
                    roster_names=roster_names,
                    filename=filename,
                )
                if cancel_event.is_set():
                    return

                await _safe_send(
                    {
                        "type": "transcript",
                        "text": stt_res.text,
                        "stt_ms": stt_res.latency_ms,
                        "roster_prompt_used": stt_res.roster_prompt_used,
                    }
                )
                if not stt_res.text.strip():
                    await _safe_send(
                        {"type": "error", "message": "Empty transcription from STT provider."}
                    )
                    await _safe_send({"type": "status", "stage": "idle", "detail": "error"})
                    return

                await _stream_agent_turn(
                    stt_res.text,
                    lang=lang,
                    with_audio=with_audio,
                    stt_ms=stt_res.latency_ms,
                    cancel_event=cancel_event,
                )
            except asyncio.CancelledError:
                return
            except Exception as exc:
                if not cancel_event.is_set():
                    await _safe_send({"type": "error", "message": str(exc)})
                    await _safe_send({"type": "status", "stage": "idle", "detail": "error"})

        async def _run_briefing_stream(
            game_date: str | None,
            lang: Literal["es", "en"],
            with_audio: bool,
            refresh: bool,
            cancel_event: asyncio.Event,
        ) -> None:
            try:
                st: Settings = fastapi_app.state.settings
                svc: MorningBriefingService = fastapi_app.state.briefing_service
                ag: NBAVoiceAgent = fastapi_app.state.agent

                t0 = time.perf_counter()
                await _safe_send(
                    {
                        "type": "status",
                        "stage": "thinking",
                        "detail": "Loading morning briefing",
                    }
                )
                briefing, _was_cached = await svc.generate_briefing(
                    game_date=game_date,
                    language=lang,
                    favorite_teams=list(st.favorite_teams),
                    with_audio=False,
                    force_refresh=refresh,
                )
                if cancel_event.is_set():
                    return

                session = ag.get_session(session_id)
                session.active_turn_sentences = []
                tts_voice = st.tts_voice_es if lang == "es" else st.tts_voice_en

                for idx, sentence in enumerate(briefing.sentences):
                    if cancel_event.is_set():
                        return

                    sent_audio_parts: list[bytes] = []
                    sent_mime: str | None = None
                    ttfa_ms: float | None = None

                    if with_audio:
                        first_chunk = idx == 0
                        async for chunk in svc.tts_provider.synthesize_stream(
                            sentence,
                            voice=tts_voice,
                            sentence_index=idx,
                        ):
                            if cancel_event.is_set():
                                return
                            sent_audio_parts.append(chunk.audio_bytes)
                            sent_mime = chunk.mime_type
                            if first_chunk:
                                ttfa_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                                first_chunk = False
                    elif idx == 0:
                        ttfa_ms = round((time.perf_counter() - t0) * 1000.0, 2)

                    sent_audio = b"".join(sent_audio_parts)
                    session.active_turn_sentences.append(sentence)

                    await _safe_send(
                        {
                            "type": "status",
                            "stage": "speaking",
                            "detail": f"Briefing sentence {idx + 1}",
                        }
                    )
                    await _safe_send(
                        {
                            "type": "sentence",
                            "index": idx,
                            "text": sentence,
                            "audio_b64": (
                                base64.b64encode(sent_audio).decode("ascii")
                                if sent_audio
                                else None
                            ),
                            "audio_mime": sent_mime if sent_audio else None,
                            "ttfa_ms": ttfa_ms,
                        }
                    )

                if not cancel_event.is_set():
                    await _safe_send(
                        {
                            "type": "status",
                            "stage": "idle",
                            "detail": "briefing_complete",
                        }
                    )
            except asyncio.CancelledError:
                return
            except Exception as exc:
                if not cancel_event.is_set():
                    await _safe_send({"type": "error", "message": str(exc)})
                    await _safe_send({"type": "status", "stage": "idle", "detail": "error"})

        try:
            while True:
                raw_msg = await websocket.receive_text()
                try:
                    msg = json.loads(raw_msg)
                except json.JSONDecodeError:
                    await _safe_send({"type": "error", "message": "Invalid JSON message."})
                    continue

                if not isinstance(msg, dict):
                    await _safe_send(
                        {"type": "error", "message": "WebSocket payload must be a JSON object."}
                    )
                    continue

                msg_type = msg.get("type")

                if msg_type == "barge_in":
                    try:
                        completed = max(0, int(msg.get("spoken_sentences_completed", 0)))
                    except (TypeError, ValueError):
                        completed = 0
                    await _cancel_active_task()
                    ag: NBAVoiceAgent = fastapi_app.state.agent
                    truncated = ag.handle_barge_in(session_id, completed)
                    await _safe_send(
                        {
                            "type": "interrupted",
                            "kept_sentences": completed,
                            "truncated_text": truncated,
                        }
                    )
                    await _safe_send(
                        {
                            "type": "status",
                            "stage": "idle",
                            "detail": f"interrupted_at_{completed}",
                        }
                    )
                    continue

                if msg_type == "text_turn":
                    text = str(msg.get("text") or "").strip()
                    if not text:
                        await _safe_send(
                            {"type": "error", "message": "text_turn requires non-empty 'text'."}
                        )
                        continue
                    raw_lang = msg.get("language")
                    lang: Literal["es", "en"] | None = (
                        raw_lang if raw_lang in ("es", "en") else None
                    )
                    with_audio = bool(msg.get("with_audio", True))

                    await _cancel_active_task()
                    cancel_event = asyncio.Event()
                    active_cancel_event = cancel_event
                    active_task = asyncio.create_task(
                        _run_text_turn(text, lang, with_audio, cancel_event)
                    )
                    continue

                if msg_type == "audio_turn":
                    audio_b64 = msg.get("audio_b64")
                    if not isinstance(audio_b64, str) or not audio_b64.strip():
                        await _safe_send(
                            {
                                "type": "error",
                                "message": "audio_turn requires non-empty base64 'audio_b64'.",
                            }
                        )
                        continue
                    raw_lang = msg.get("language")
                    lang = raw_lang if raw_lang in ("es", "en") else None
                    mime_type = str(msg.get("mime_type") or "audio/webm")
                    with_audio = bool(msg.get("with_audio", True))

                    await _cancel_active_task()
                    cancel_event = asyncio.Event()
                    active_cancel_event = cancel_event
                    active_task = asyncio.create_task(
                        _run_audio_turn(
                            audio_b64, mime_type, lang, with_audio, cancel_event
                        )
                    )
                    continue

                if msg_type == "briefing":
                    st: Settings = fastapi_app.state.settings
                    raw_lang = msg.get("language")
                    b_lang: Literal["es", "en"] = (
                        raw_lang if raw_lang in ("es", "en") else st.language
                    )
                    with_audio = bool(msg.get("with_audio", True))
                    refresh = bool(msg.get("refresh", False))
                    raw_date = msg.get("date")
                    b_date = (
                        str(raw_date).strip()
                        if isinstance(raw_date, str) and raw_date.strip()
                        else None
                    )

                    await _cancel_active_task()
                    cancel_event = asyncio.Event()
                    active_cancel_event = cancel_event
                    active_task = asyncio.create_task(
                        _run_briefing_stream(
                            b_date, b_lang, with_audio, refresh, cancel_event
                        )
                    )
                    continue

                await _safe_send(
                    {"type": "error", "message": f"Unsupported message type: {msg_type!r}"}
                )
        except WebSocketDisconnect:
            pass
        finally:
            await _cancel_active_task()

    # -----------------------------------------------------------------------
    # Static Frontend Serving (registered LAST so API & WS routes take priority)
    # -----------------------------------------------------------------------

    web_dir = PROJECT_ROOT / "web"
    if web_dir.is_dir():
        fastapi_app.mount(
            "/",
            StaticFiles(directory=str(web_dir), html=True),
            name="web",
        )

    return fastapi_app


app = create_app()
