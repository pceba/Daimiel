"""Speech-to-Text (STT) providers with Whisper Dynamic Roster Biasing."""

from __future__ import annotations

import asyncio
import mimetypes
import tempfile
import time
from pathlib import Path
from typing import Protocol, runtime_checkable

import httpx
from pydantic import BaseModel

from nba_voice_agent.config import Settings

DEFAULT_ROSTER_NAMES: tuple[str, ...] = (
    "Victor Wembanyama",
    "Giannis Antetokounmpo",
    "Luka Doncic",
    "Shai Gilgeous-Alexander",
    "Nikola Jokic",
    "Jayson Tatum",
    "Jaylen Brown",
    "Alperen Sengun",
    "Tyrese Haliburton",
    "Anthony Edwards",
    "Stephen Curry",
    "LeBron James",
    "Celtics",
    "Lakers",
    "Nuggets",
    "Thunder",
    "Spurs",
    "Mavericks",
    "Bucks",
    "Knicks",
)


class STTResult(BaseModel):
    """Result returned by an STT provider."""

    text: str
    latency_ms: float
    provider: str
    roster_prompt_used: str = ""


def build_roster_biasing_prompt(
    roster_names: list[str] | None, language: str = "es"
) -> str:
    """Build a concise Whisper biasing prompt (<200 tokens) seeded with NBA roster names."""
    prefix = (
        "NBA anoche. Jugadores y equipos: "
        if language == "es"
        else "NBA last night. Players and teams: "
    )

    seen: set[str] = set()
    ordered: list[str] = []
    source_names = roster_names if roster_names else list(DEFAULT_ROSTER_NAMES)
    for raw in source_names:
        cleaned = " ".join(str(raw).split()).strip(" ,.;:")
        if not cleaned:
            continue
        key = cleaned.lower()
        if key not in seen:
            seen.add(key)
            ordered.append(cleaned)

    # Keep prompt strictly under Whisper's 224-token limit (~140 words / 650 chars budget)
    max_chars = 640
    max_words = 135
    selected: list[str] = []
    cur_chars = len(prefix) + 1
    cur_words = len(prefix.split())

    for name in ordered:
        added_chars = len(name) + (2 if selected else 0)
        added_words = len(name.split())
        if cur_chars + added_chars > max_chars or cur_words + added_words > max_words:
            break
        selected.append(name)
        cur_chars += added_chars
        cur_words += added_words

    if not selected:
        return prefix.rstrip(": ") + "."
    return f"{prefix}{', '.join(selected)}."


@runtime_checkable
class STTProvider(Protocol):
    """Protocol for asynchronous speech-to-text providers."""

    name: str

    async def transcribe(
        self,
        audio_bytes: bytes,
        *,
        language: str = "es",
        roster_names: list[str] | None = None,
        filename: str = "audio.wav",
    ) -> STTResult: ...


class GroqWhisperSTTProvider:
    """Groq Free-Tier Whisper STT provider via OpenAI-compatible audio endpoint."""

    name: str = "groq"

    def __init__(
        self,
        api_key: str,
        model: str = "whisper-large-v3-turbo",
        base_url: str = "https://api.groq.com/openai/v1",
        timeout_s: float = 30.0,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout_s = timeout_s

    async def transcribe(
        self,
        audio_bytes: bytes,
        *,
        language: str = "es",
        roster_names: list[str] | None = None,
        filename: str = "audio.wav",
    ) -> STTResult:
        if not self.api_key:
            raise ValueError(
                "GROQ_API_KEY is required when NBA_AGENT_STT_PROVIDER=groq."
            )

        roster_prompt = build_roster_biasing_prompt(roster_names, language=language)
        mime_type, _ = mimetypes.guess_type(filename)
        if not mime_type:
            mime_type = "audio/wav"

        t0 = time.perf_counter()
        async with httpx.AsyncClient(timeout=self.timeout_s) as client:
            response = await client.post(
                f"{self.base_url}/audio/transcriptions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                files={"file": (filename, audio_bytes, mime_type)},
                data={
                    "model": self.model,
                    "language": language,
                    "prompt": roster_prompt,
                    "response_format": "json",
                },
            )
            response.raise_for_status()
            payload = response.json()

        latency_ms = (time.perf_counter() - t0) * 1000.0
        text = str(payload.get("text", "")).strip()
        return STTResult(
            text=text,
            latency_ms=round(latency_ms, 2),
            provider=self.name,
            roster_prompt_used=roster_prompt,
        )


class FasterWhisperSTTProvider:
    """Optional local CPU Whisper backend using faster-whisper (lazy import)."""

    name: str = "faster_whisper"

    def __init__(
        self,
        model_size: str = "base",
        device: str = "cpu",
        compute_type: str = "int8",
    ) -> None:
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self._model: object | None = None

    def _load_model(self) -> object:
        if self._model is not None:
            return self._model
        try:
            from faster_whisper import WhisperModel  # noqa: PLC0415
        except ImportError as exc:
            raise ImportError(
                "faster-whisper is not installed. Install optional local voice "
                "dependencies with: pip install -e '.[local-voice]'"
            ) from exc

        self._model = WhisperModel(
            self.model_size,
            device=self.device,
            compute_type=self.compute_type,
        )
        return self._model

    def _transcribe_sync(
        self,
        audio_bytes: bytes,
        language: str,
        roster_prompt: str,
        filename: str,
    ) -> str:
        model = self._load_model()
        suffix = Path(filename).suffix or ".wav"
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=True) as tmp:
            tmp.write(audio_bytes)
            tmp.flush()
            segments, _info = model.transcribe(  # type: ignore[attr-defined]
                tmp.name,
                language=language,
                initial_prompt=roster_prompt,
            )
            return " ".join(seg.text.strip() for seg in segments if seg.text).strip()

    async def transcribe(
        self,
        audio_bytes: bytes,
        *,
        language: str = "es",
        roster_names: list[str] | None = None,
        filename: str = "audio.wav",
    ) -> STTResult:
        roster_prompt = build_roster_biasing_prompt(roster_names, language=language)
        t0 = time.perf_counter()
        text = await asyncio.to_thread(
            self._transcribe_sync, audio_bytes, language, roster_prompt, filename
        )
        latency_ms = (time.perf_counter() - t0) * 1000.0
        return STTResult(
            text=text,
            latency_ms=round(latency_ms, 2),
            provider=self.name,
            roster_prompt_used=roster_prompt,
        )


class MockSTTProvider:
    """Deterministic $0 STT mock for tests, CI, and offline evaluation."""

    name: str = "mock"
    PREFIX: bytes = b"MOCK_TEXT:"

    async def transcribe(
        self,
        audio_bytes: bytes,
        *,
        language: str = "es",
        roster_names: list[str] | None = None,
        filename: str = "audio.wav",
    ) -> STTResult:
        t0 = time.perf_counter()
        roster_prompt = build_roster_biasing_prompt(roster_names, language=language)

        if audio_bytes.startswith(self.PREFIX):
            text = (
                audio_bytes[len(self.PREFIX) :]
                .decode("utf-8", errors="replace")
                .strip()
            )
        elif language == "en":
            text = "What happened last night in the NBA?"
        else:
            text = "¿Qué pasó anoche en la NBA?"

        latency_ms = (time.perf_counter() - t0) * 1000.0
        return STTResult(
            text=text,
            latency_ms=round(latency_ms, 3),
            provider=self.name,
            roster_prompt_used=roster_prompt,
        )


def create_stt_provider(settings: Settings) -> STTProvider:
    """Instantiate the configured STT provider."""
    provider = settings.stt_provider
    if provider == "mock":
        return MockSTTProvider()
    if provider == "groq":
        return GroqWhisperSTTProvider(
            api_key=settings.groq_api_key,
            model=settings.groq_whisper_model,
        )
    if provider == "faster_whisper":
        return FasterWhisperSTTProvider()
    raise ValueError(f"Unsupported stt_provider: {provider!r}")
