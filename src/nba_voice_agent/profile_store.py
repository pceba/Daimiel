"""Thread-safe persistent JSON store for NBA Voice Agent user preferences."""

from __future__ import annotations

import os
import tempfile
import threading
from pathlib import Path
from typing import Any

from nba_voice_agent.config import Settings
from nba_voice_agent.schemas import UserProfile
from nba_voice_agent.warehouse import normalize_team_code


def _normalize_favorite_teams(teams: list[str]) -> list[str]:
    """Deduplicate and normalize team codes to uppercase while preserving order."""
    seen: set[str] = set()
    normalized: list[str] = []
    for raw in teams:
        cleaned = str(raw).strip()
        if not cleaned:
            continue
        code = (normalize_team_code(cleaned) or cleaned).upper()
        if code and code not in seen:
            seen.add(code)
            normalized.append(code)
    return normalized


def _normalize_watchlist_players(players: list[str]) -> list[str]:
    """Trim and case-insensitively deduplicate watchlist player names."""
    seen: set[str] = set()
    normalized: list[str] = []
    for raw in players:
        cleaned = " ".join(str(raw).split()).strip()
        if not cleaned:
            continue
        key = cleaned.lower()
        if key not in seen:
            seen.add(key)
            normalized.append(cleaned)
    return normalized


def _normalize_profile(profile: UserProfile) -> UserProfile:
    return UserProfile(
        favorite_teams=_normalize_favorite_teams(profile.favorite_teams),
        watchlist_players=_normalize_watchlist_players(profile.watchlist_players),
        briefing_tone=profile.briefing_tone,
        language=profile.language,
    )


class UserProfileStore:
    """Thread-safe atomic JSON store for persistent UserProfile settings."""

    def __init__(
        self,
        profile_path: Path | str,
        default_settings: Settings | None = None,
    ) -> None:
        self.profile_path = Path(profile_path)
        self._default_settings = default_settings
        self._lock = threading.RLock()

    def _build_default(self, default_settings: Settings | None = None) -> UserProfile:
        settings = default_settings or self._default_settings
        if settings is None:
            return _normalize_profile(UserProfile())
        return _normalize_profile(
            UserProfile(
                favorite_teams=list(settings.favorite_teams),
                watchlist_players=list(settings.watchlist_players),
                briefing_tone=settings.briefing_tone,
                language=settings.language,
            )
        )

    def load(self, default_settings: Settings | None = None) -> UserProfile:
        """Load persisted UserProfile from JSON, falling back to default_settings."""
        with self._lock:
            if self.profile_path.is_file():
                try:
                    raw = self.profile_path.read_text(encoding="utf-8")
                    loaded = UserProfile.model_validate_json(raw)
                    return _normalize_profile(loaded)
                except Exception:
                    pass
            return self._build_default(default_settings=default_settings)

    def save(self, profile: UserProfile) -> UserProfile:
        """Atomically persist a normalized UserProfile to disk."""
        normalized = _normalize_profile(profile)
        payload = normalized.model_dump_json(indent=2)
        with self._lock:
            self.profile_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path: Path | None = None
            try:
                with tempfile.NamedTemporaryFile(
                    mode="w",
                    encoding="utf-8",
                    dir=self.profile_path.parent,
                    prefix=f".{self.profile_path.name}.",
                    suffix=".tmp",
                    delete=False,
                ) as tmp_file:
                    tmp_path = Path(tmp_file.name)
                    tmp_file.write(payload)
                    tmp_file.flush()
                    os.fsync(tmp_file.fileno())
                os.replace(tmp_path, self.profile_path)
                tmp_path = None
            finally:
                if tmp_path is not None and tmp_path.exists():
                    try:
                        tmp_path.unlink()
                    except OSError:
                        pass
            return normalized

    def update(
        self,
        *,
        default_settings: Settings | None = None,
        **kwargs: Any,
    ) -> UserProfile:
        """Apply partial field updates to the persisted profile and save atomically."""
        with self._lock:
            current = self.load(default_settings=default_settings)
            merged = current.model_dump()
            valid_fields = set(UserProfile.model_fields.keys())
            for key, value in kwargs.items():
                if key in valid_fields and value is not None:
                    merged[key] = value
            updated = UserProfile.model_validate(merged)
            return self.save(updated)
