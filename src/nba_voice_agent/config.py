"""Application configuration using Pydantic Settings ($0 stack presets)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _resolve_project_root() -> Path:
    env_root = os.environ.get("NBA_AGENT_ROOT", "").strip()
    if env_root:
        return Path(env_root).resolve()
    package_parent = Path(__file__).resolve().parents[2]
    if (package_parent / "web").is_dir():
        return package_parent
    cwd = Path.cwd()
    if (cwd / "web").is_dir():
        return cwd
    return package_parent


PROJECT_ROOT = _resolve_project_root()


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Provider selection ($0 options)
    llm_provider: Literal["mock", "groq", "gemini", "ollama", "openai"] = Field(
        default="mock", alias="NBA_AGENT_LLM_PROVIDER"
    )
    stt_provider: Literal["mock", "groq", "faster_whisper"] = Field(
        default="mock", alias="NBA_AGENT_STT_PROVIDER"
    )
    tts_provider: Literal["mock", "edge", "gemini", "local"] = Field(
        default="edge", alias="NBA_AGENT_TTS_PROVIDER"
    )

    # Language and personalization
    language: Literal["es", "en"] = Field(default="es", alias="NBA_AGENT_LANGUAGE")
    favorite_teams: list[str] = Field(
        default_factory=lambda: ["BOS", "LAL", "DEN"],
        alias="NBA_AGENT_FAVORITE_TEAMS",
    )
    watchlist_players: list[str] = Field(
        default_factory=lambda: [
            "Luka Doncic",
            "Victor Wembanyama",
            "Nikola Jokic",
            "Jayson Tatum",
        ],
        alias="NBA_AGENT_WATCHLIST_PLAYERS",
    )
    briefing_tone: Literal["express", "radio", "analytic"] = Field(
        default="radio", alias="NBA_AGENT_BRIEFING_TONE"
    )

    # Free-tier / local credentials & endpoints
    groq_api_key: str = Field(default="", alias="GROQ_API_KEY")
    groq_model: str = Field(
        default="llama-3.3-70b-versatile", alias="NBA_AGENT_GROQ_MODEL"
    )
    groq_whisper_model: str = Field(
        default="whisper-large-v3-turbo", alias="NBA_AGENT_GROQ_WHISPER_MODEL"
    )

    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-2.5-flash", alias="NBA_AGENT_GEMINI_MODEL")

    ollama_base_url: str = Field(
        default="http://localhost:11434/v1", alias="NBA_AGENT_OLLAMA_BASE_URL"
    )
    ollama_model: str = Field(default="qwen3.5:4b", alias="NBA_AGENT_OLLAMA_MODEL")

    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    openai_base_url: str = Field(
        default="https://api.openai.com/v1", alias="NBA_AGENT_OPENAI_BASE_URL"
    )
    openai_model: str = Field(default="gpt-4o-mini", alias="NBA_AGENT_OPENAI_MODEL")

    # Voice settings (Multilingual Neural by default so NBA names sound crisp in Spanish!)
    tts_voice_es: str = Field(
        default="en-US-AndrewMultilingualNeural", alias="NBA_AGENT_TTS_VOICE_ES"
    )
    tts_voice_en: str = Field(
        default="en-US-AndrewMultilingualNeural", alias="NBA_AGENT_TTS_VOICE_EN"
    )
    gemini_tts_model: str = Field(
        default="gemini-2.5-flash-preview-tts", alias="NBA_AGENT_GEMINI_TTS_MODEL"
    )
    gemini_tts_voice: str = Field(
        default="Charon", alias="NBA_AGENT_GEMINI_TTS_VOICE"
    )
    max_tool_steps: int = Field(default=4, alias="NBA_AGENT_MAX_TOOL_STEPS")
    grounding_strict: bool = Field(default=True, alias="NBA_AGENT_GROUNDING_STRICT")
    skip_live_bootstrap: bool = Field(
        default=False, alias="NBA_AGENT_SKIP_LIVE_BOOTSTRAP"
    )

    # Storage paths (relative to project root unless absolute)
    db_path: Path = Field(
        default=PROJECT_ROOT / "data" / "nba_live.duckdb",
        alias="NBA_AGENT_DB_PATH",
    )
    corpus_path: Path = Field(
        default=PROJECT_ROOT / "data" / "nba_corpus.jsonl",
        alias="NBA_AGENT_CORPUS_PATH",
    )
    trace_path: Path = Field(
        default=PROJECT_ROOT / "data" / "traces.jsonl",
        alias="NBA_AGENT_TRACE_PATH",
    )
    briefing_cache_dir: Path = Field(
        default=PROJECT_ROOT / "data" / "briefings",
        alias="NBA_AGENT_BRIEFING_CACHE_DIR",
    )
    profile_path: Path = Field(
        default=PROJECT_ROOT / "data" / "user_profile.json",
        alias="NBA_AGENT_PROFILE_PATH",
    )

    @field_validator("favorite_teams", mode="before")
    @classmethod
    def _parse_favorite_teams(cls, value: object) -> list[str]:
        if isinstance(value, str):
            return [t.strip().upper() for t in value.split(",") if t.strip()]
        if isinstance(value, list):
            return [str(t).strip().upper() for t in value if str(t).strip()]
        return ["BOS", "LAL", "DEN"]

    @field_validator("watchlist_players", mode="before")
    @classmethod
    def _parse_watchlist_players(cls, value: object) -> list[str]:
        if isinstance(value, str):
            return [p.strip() for p in value.split(",") if p.strip()]
        if isinstance(value, list):
            return [str(p).strip() for p in value if str(p).strip()]
        return ["Luka Doncic", "Victor Wembanyama", "Nikola Jokic", "Jayson Tatum"]

    @field_validator(
        "db_path",
        "corpus_path",
        "trace_path",
        "briefing_cache_dir",
        "profile_path",
        mode="before",
    )
    @classmethod
    def _resolve_path(cls, value: object) -> Path:
        p = Path(str(value))
        return p if p.is_absolute() else (PROJECT_ROOT / p)

    @property
    def active_tts_voice(self) -> str:
        if self.tts_provider == "gemini":
            return self.gemini_tts_voice
        return self.tts_voice_es if self.language == "es" else self.tts_voice_en


def get_settings() -> Settings:
    """Return a fresh Settings instance."""
    return Settings()
