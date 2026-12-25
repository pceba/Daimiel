"""Streaming Text-to-Speech (TTS) providers (Gemini TTS, $0 Edge Multilingual Neural, local hook, deterministic mock)."""

from __future__ import annotations

import asyncio
import base64
import io
import logging
import re
import time
import wave
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Protocol, runtime_checkable

import httpx
from pydantic import BaseModel

from nba_voice_agent.config import Settings
from nba_voice_agent.providers.vad import generate_pcm_tone

logger = logging.getLogger(__name__)

GEMINI_TTS_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
_TRANSIENT_HTTP_STATUSES = frozenset({429, 500, 502, 503, 504})

VOICE_CATALOG: list[dict[str, str]] = [
    {
        "provider": "gemini",
        "id": "Charon",
        "label": "Gemini · Charon (Locutor deportivo bilingüe)",
        "badge": "Gemini TTS",
    },
    {
        "provider": "gemini",
        "id": "Fenrir",
        "label": "Gemini · Fenrir (Voz grave enérgica)",
        "badge": "Gemini TTS",
    },
    {
        "provider": "gemini",
        "id": "Puck",
        "label": "Gemini · Puck (Dinámica y cercana)",
        "badge": "Gemini TTS",
    },
    {
        "provider": "gemini",
        "id": "Kore",
        "label": "Gemini · Kore (Femenina clara bilingüe)",
        "badge": "Gemini TTS",
    },
    {
        "provider": "gemini",
        "id": "Aoede",
        "label": "Gemini · Aoede (Femenina editorial)",
        "badge": "Gemini TTS",
    },
    {
        "provider": "edge",
        "id": "en-US-AndrewMultilingualNeural",
        "label": "Andrew Multilingual (Español + NBA nativo · $0)",
        "badge": "Gratis",
    },
    {
        "provider": "edge",
        "id": "en-US-BrianMultilingualNeural",
        "label": "Brian Multilingual (Locutor claro · $0)",
        "badge": "Gratis",
    },
    {
        "provider": "edge",
        "id": "en-US-AvaMultilingualNeural",
        "label": "Ava Multilingual (Femenina bilingüe · $0)",
        "badge": "Gratis",
    },
    {
        "provider": "edge",
        "id": "es-ES-AlvaroNeural",
        "label": "Álvaro España (Castellano clásico · $0)",
        "badge": "Gratis",
    },
    {
        "provider": "edge",
        "id": "es-ES-ElviraNeural",
        "label": "Elvira España (Castellano clásico · $0)",
        "badge": "Gratis",
    },
]

_NBA_TEAM_SPOKEN: dict[str, str] = {
    "BOS": "Boston",
    "NYK": "New York",
    "LAL": "Lakers",
    "LAC": "Clippers",
    "DEN": "Denver",
    "GSW": "Golden State",
    "OKC": "Oklahoma City",
    "SAS": "San Antonio",
    "DAL": "Dallas",
    "MIL": "Milwaukee",
    "PHI": "Philadelphia",
    "MIA": "Miami",
    "CLE": "Cleveland",
    "ORL": "Orlando",
    "PHX": "Phoenix",
    "MIN": "Minnesota",
    "IND": "Indiana",
    "HOU": "Houston",
    "MEM": "Memphis",
    "SAC": "Sacramento",
    "ATL": "Atlanta",
    "CHI": "Chicago",
    "BKN": "Brooklyn",
    "TOR": "Toronto",
    "DET": "Detroit",
    "CHA": "Charlotte",
    "WAS": "Washington",
    "NOP": "New Orleans",
    "POR": "Portland",
    "UTA": "Utah",
}

# Strictly uppercase standalone 3-letter NBA codes so Spanish lowercase words
# like "por", "mil", "den", "was", "min", "mia" are never altered.
_NBA_TEAM_CODE_RE = re.compile(
    r"\b(" + "|".join(_NBA_TEAM_SPOKEN.keys()) + r")\b"
)

_ES_STAT_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bTS%(?!\w)", re.IGNORECASE), "porcentaje de tiro real"),
    (re.compile(r"\beFG%(?!\w)", re.IGNORECASE), "porcentaje de tiro efectivo"),
    (re.compile(r"\bNetRtg\b", re.IGNORECASE), "net rating"),
    (re.compile(r"\bORtg\b", re.IGNORECASE), "rating ofensivo"),
    (re.compile(r"\bDRtg\b", re.IGNORECASE), "rating defensivo"),
    (re.compile(r"\b3PM\b", re.IGNORECASE), "triples anotados"),
    (re.compile(r"\b3PT\b", re.IGNORECASE), "triples"),
    (re.compile(r"\bPPG\b", re.IGNORECASE), "puntos por partido"),
    (re.compile(r"\bRPG\b", re.IGNORECASE), "rebotes por partido"),
    (re.compile(r"\bAPG\b", re.IGNORECASE), "asistencias por partido"),
    (re.compile(r"\bPTS\b", re.IGNORECASE), "puntos"),
    (re.compile(r"\bREB\b", re.IGNORECASE), "rebotes"),
    (re.compile(r"\bAST\b", re.IGNORECASE), "asistencias"),
    (re.compile(r"\bBLK\b", re.IGNORECASE), "tapones"),
    (re.compile(r"\bSTL\b", re.IGNORECASE), "robos"),
    (re.compile(r"\b2OT\b"), "doble prórroga"),
    (re.compile(r"\bOT\b"), "prórroga"),
    (re.compile(r"\bvs\.?(?!\w)", re.IGNORECASE), "contra"),
)

_EN_STAT_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bTS%(?!\w)", re.IGNORECASE), "true shooting"),
    (re.compile(r"\beFG%(?!\w)", re.IGNORECASE), "effective field goal"),
    (re.compile(r"\bNetRtg\b", re.IGNORECASE), "net rating"),
    (re.compile(r"\bORtg\b", re.IGNORECASE), "offensive rating"),
    (re.compile(r"\bDRtg\b", re.IGNORECASE), "defensive rating"),
    (re.compile(r"\b3PM\b", re.IGNORECASE), "three-pointers made"),
    (re.compile(r"\b3PT\b", re.IGNORECASE), "three-point"),
    (re.compile(r"\bPPG\b", re.IGNORECASE), "points per game"),
    (re.compile(r"\bRPG\b", re.IGNORECASE), "rebounds per game"),
    (re.compile(r"\bAPG\b", re.IGNORECASE), "assists per game"),
    (re.compile(r"\bPTS\b", re.IGNORECASE), "points"),
    (re.compile(r"\bREB\b", re.IGNORECASE), "rebounds"),
    (re.compile(r"\bAST\b", re.IGNORECASE), "assists"),
    (re.compile(r"\bBLK\b", re.IGNORECASE), "blocks"),
    (re.compile(r"\bSTL\b", re.IGNORECASE), "steals"),
    (re.compile(r"\b2OT\b"), "double overtime"),
    (re.compile(r"\bOT\b"), "overtime"),
    (re.compile(r"\bvs\.?(?!\w)", re.IGNORECASE), "versus"),
)

_SPANISH_CHARS_RE = re.compile(r"[áéíóúüñ¡¿]", re.IGNORECASE)
_SPANISH_WORDS_RE = re.compile(
    r"\b(el|la|los|las|de|del|en|con|por|para|que|una|uno|ante|sobre|"
    r"ganó|perdió|partido|puntos|rebotes|asistencias|triples|prórroga|"
    r"contra|noche|hoy|ayer|equipo|temporada|buenos|días)\b",
    re.IGNORECASE,
)
_ENGLISH_WORDS_RE = re.compile(
    r"\b(the|with|and|from|against|for|that|this|points|rebounds|assists|"
    r"overtime|game|night|today|yesterday|scored|beat|won|lost|team|season|"
    r"good|morning)\b",
    re.IGNORECASE,
)
_RATE_PARAM_RE = re.compile(r"rate=(\d+)", re.IGNORECASE)


def _detect_speech_language(
    text: str,
    *,
    default_language: str = "es",
    voice: str | None = None,
) -> str:
    """Detect whether text should be normalized in Spanish ('es') or English ('en')."""
    if voice:
        v_lower = voice.lower()
        if v_lower.startswith("es-"):
            return "es"
        if v_lower.startswith("en-") and "multilingual" not in v_lower:
            return "en"

    es_score = len(_SPANISH_WORDS_RE.findall(text)) + (
        2 if _SPANISH_CHARS_RE.search(text) else 0
    )
    en_score = len(_ENGLISH_WORDS_RE.findall(text))
    if es_score > en_score:
        return "es"
    if en_score > es_score:
        return "en"
    return "en" if default_language.lower().startswith("en") else "es"


def normalize_for_nba_speech(text: str, language: str = "es") -> str:
    """Normalize NBA team codes and stat abbreviations into natural spoken form."""
    if not text:
        return ""

    normalized = _NBA_TEAM_CODE_RE.sub(
        lambda m: _NBA_TEAM_SPOKEN[m.group(1)],
        text,
    )
    rules = _EN_STAT_RULES if language.lower().startswith("en") else _ES_STAT_RULES
    for pattern, replacement in rules:
        normalized = pattern.sub(replacement, normalized)

    normalized = re.sub(r"[ \t]{2,}", " ", normalized)
    return normalized.strip()


def pcm_to_wav(
    pcm_bytes: bytes,
    sample_rate: int = 24000,
    channels: int = 1,
    sample_width: int = 2,
) -> bytes:
    """Wrap raw L16 PCM audio bytes in a valid RIFF/WAVE container."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sample_width)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


class TTSChunk(BaseModel):
    """Single streamed audio chunk emitted by a TTS provider."""

    audio_bytes: bytes
    mime_type: str
    sentence_index: int = 0
    is_first_chunk: bool = False
    latency_ms: float = 0.0


def build_minimal_wav(text: str = "", *, sample_rate: int = 16000) -> bytes:
    """Create a minimal valid RIFF/WAVE PCM16 buffer for mock/fallback synthesis."""
    duration_ms = max(40, min(180, 40 + len(text.strip()) * 2))
    pcm = generate_pcm_tone(
        duration_ms=duration_ms,
        amplitude=0.05,
        freq_hz=330.0,
        sample_rate=sample_rate,
    )
    return pcm_to_wav(pcm, sample_rate=sample_rate, channels=1, sample_width=2)


@runtime_checkable
class TTSProvider(Protocol):
    """Protocol for sentence-level streaming TTS providers."""

    name: str

    def synthesize_stream(
        self,
        text: str,
        *,
        voice: str | None = None,
        sentence_index: int = 0,
    ) -> AsyncIterator[TTSChunk]: ...

    async def synthesize_bytes(
        self,
        text: str,
        *,
        voice: str | None = None,
    ) -> tuple[bytes, str, float]: ...


class EdgeTTSProvider:
    """$0 neural streaming TTS using Microsoft Edge Multilingual Neural (`audio/mpeg`)."""

    name: str = "edge"

    def __init__(
        self,
        default_voice: str = "en-US-AndrewMultilingualNeural",
        rate: str = "+0%",
        volume: str = "+0%",
        language: str = "es",
    ) -> None:
        self.default_voice = default_voice
        self.rate = rate
        self.volume = volume
        self.language = language

    async def synthesize_stream(
        self,
        text: str,
        *,
        voice: str | None = None,
        sentence_index: int = 0,
    ) -> AsyncIterator[TTSChunk]:
        cleaned = text.strip()
        if not cleaned:
            return

        try:
            import edge_tts  # noqa: PLC0415
        except ImportError as exc:
            raise ImportError(
                "edge-tts is not installed. Install with: pip install edge-tts"
            ) from exc

        selected_voice = voice or self.default_voice
        lang = _detect_speech_language(
            cleaned,
            default_language=self.language,
            voice=selected_voice,
        )
        spoken = normalize_for_nba_speech(cleaned, language=lang)
        if not spoken:
            return

        t0 = time.perf_counter()
        is_first = True
        for attempt in range(2):
            communicate = edge_tts.Communicate(
                spoken,
                voice=selected_voice,
                rate=self.rate,
                volume=self.volume,
            )
            try:
                async for event in communicate.stream():
                    if event.get("type") == "audio":
                        data = event.get("data")
                        if not data:
                            continue
                        elapsed_ms = (time.perf_counter() - t0) * 1000.0
                        yield TTSChunk(
                            audio_bytes=bytes(data),
                            mime_type="audio/mpeg",
                            sentence_index=sentence_index,
                            is_first_chunk=is_first,
                            latency_ms=round(elapsed_ms, 2),
                        )
                        is_first = False
                return
            except Exception:
                if not is_first or attempt == 1:
                    raise
                await asyncio.sleep(0.4)

    async def synthesize_bytes(
        self,
        text: str,
        *,
        voice: str | None = None,
    ) -> tuple[bytes, str, float]:
        cleaned = text.strip()
        if not cleaned:
            return (b"", "audio/mpeg", 0.0)

        t0 = time.perf_counter()
        parts: list[bytes] = []
        async for chunk in self.synthesize_stream(cleaned, voice=voice):
            parts.append(chunk.audio_bytes)
        total_ms = (time.perf_counter() - t0) * 1000.0
        return (b"".join(parts), "audio/mpeg", round(total_ms, 2))


class GeminiTTSProvider:
    """Gemini TTS provider with natural NBA broadcaster pronunciation and Edge fallback."""

    name: str = "gemini"

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-2.5-flash-preview-tts",
        default_voice: str = "Charon",
        language: str = "es",
        fallback_edge_voice: str = "en-US-AndrewMultilingualNeural",
        timeout_s: float = 30.0,
    ) -> None:
        self.api_key = api_key.strip()
        self.model = model
        self.default_voice = default_voice
        self.language = language
        self.fallback_edge_voice = fallback_edge_voice
        self.timeout_s = timeout_s
        self._fallback_edge = EdgeTTSProvider(
            default_voice=fallback_edge_voice,
            language=language,
        )

    def _build_prompt(self, spoken_text: str, language: str) -> str:
        if language == "en":
            return (
                "Read the following NBA sports update aloud in crisp, natural English "
                "with sports-broadcaster clarity and accurate pronunciation of all NBA "
                "player and team names. Read ONLY the exact text below without adding "
                "any commentary, intro, or extra words:\n\n"
                f"{spoken_text}"
            )
        return (
            "Lee en voz alta la siguiente actualización de la NBA en español natural "
            "con ritmo y claridad de locutor deportivo, pronunciando con precisión los "
            "nombres en inglés e internacionales de jugadores y equipos de la NBA. Lee "
            "SOLO el texto exacto a continuación sin añadir comentarios, introducciones "
            "ni palabras extra:\n\n"
            f"{spoken_text}"
        )

    def _extract_audio_from_response(self, data: dict[str, object]) -> tuple[bytes, str]:
        candidates = data.get("candidates")
        if not isinstance(candidates, list):
            raise ValueError("Gemini TTS response contained no candidates")

        for candidate in candidates:
            if not isinstance(candidate, dict):
                continue
            content = candidate.get("content")
            if not isinstance(content, dict):
                continue
            parts = content.get("parts")
            if not isinstance(parts, list):
                continue
            for part in parts:
                if not isinstance(part, dict):
                    continue
                inline = part.get("inlineData") or part.get("inline_data")
                if not isinstance(inline, dict):
                    continue
                b64_data = inline.get("data")
                if not isinstance(b64_data, str) or not b64_data:
                    continue
                mime_raw = str(
                    inline.get("mimeType")
                    or inline.get("mime_type")
                    or "audio/L16;codec=pcm;rate=24000"
                )
                raw_bytes = base64.b64decode(b64_data)
                if not raw_bytes:
                    continue
                mime_lower = mime_raw.lower()
                if "l16" in mime_lower or "pcm" in mime_lower:
                    rate_match = _RATE_PARAM_RE.search(mime_raw)
                    sample_rate = int(rate_match.group(1)) if rate_match else 24000
                    return (
                        pcm_to_wav(raw_bytes, sample_rate=sample_rate, channels=1, sample_width=2),
                        "audio/wav",
                    )
                if raw_bytes[:4] == b"RIFF":
                    return (raw_bytes, "audio/wav")
                clean_mime = mime_raw.split(";")[0].strip() or "audio/wav"
                return (raw_bytes, clean_mime)

        raise ValueError("Gemini TTS response did not include inline audio data")

    async def _request_gemini_audio(
        self,
        spoken_text: str,
        *,
        chosen_voice: str,
        language: str,
    ) -> tuple[bytes, str]:
        url = f"{GEMINI_TTS_BASE_URL}/{self.model}:generateContent"
        payload = {
            "contents": [
                {
                    "parts": [{"text": self._build_prompt(spoken_text, language)}],
                }
            ],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {
                    "voiceConfig": {
                        "prebuiltVoiceConfig": {
                            "voiceName": chosen_voice,
                        }
                    }
                },
            },
        }

        last_exc: Exception | None = None
        async with httpx.AsyncClient(timeout=self.timeout_s) as client:
            for attempt in range(2):
                try:
                    resp = await client.post(
                        url,
                        params={"key": self.api_key},
                        json=payload,
                    )
                    if resp.status_code in _TRANSIENT_HTTP_STATUSES and attempt == 0:
                        await asyncio.sleep(0.6)
                        continue
                    resp.raise_for_status()
                    return self._extract_audio_from_response(resp.json())
                except httpx.HTTPStatusError as exc:
                    last_exc = exc
                    if (
                        exc.response.status_code in _TRANSIENT_HTTP_STATUSES
                        and attempt == 0
                    ):
                        await asyncio.sleep(0.6)
                        continue
                    raise
                except httpx.RequestError as exc:
                    last_exc = exc
                    if attempt == 0:
                        await asyncio.sleep(0.6)
                        continue
                    raise

        if last_exc is not None:
            raise last_exc
        raise RuntimeError("Gemini TTS synthesis failed after retry")

    def _resolve_fallback_voice(self, voice: str | None) -> str:
        if voice and "neural" in voice.lower():
            return voice
        return self.fallback_edge_voice

    async def synthesize_stream(
        self,
        text: str,
        *,
        voice: str | None = None,
        sentence_index: int = 0,
    ) -> AsyncIterator[TTSChunk]:
        cleaned = text.strip()
        if not cleaned:
            return

        if not self.api_key:
            logger.warning(
                "GeminiTTSProvider has empty API key; falling back to EdgeTTSProvider (%s)",
                self.fallback_edge_voice,
            )
            async for chunk in self._fallback_edge.synthesize_stream(
                cleaned,
                voice=self._resolve_fallback_voice(voice),
                sentence_index=sentence_index,
            ):
                yield chunk
            return

        chosen_voice = voice or self.default_voice
        lang = _detect_speech_language(cleaned, default_language=self.language)
        spoken = normalize_for_nba_speech(cleaned, language=lang)
        if not spoken:
            return

        t0 = time.perf_counter()
        try:
            audio_bytes, mime_type = await self._request_gemini_audio(
                spoken,
                chosen_voice=chosen_voice,
                language=lang,
            )
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            yield TTSChunk(
                audio_bytes=audio_bytes,
                mime_type=mime_type,
                sentence_index=sentence_index,
                is_first_chunk=True,
                latency_ms=round(elapsed_ms, 2),
            )
            return
        except Exception as exc:
            logger.warning(
                "GeminiTTSProvider failed (%s); falling back to EdgeTTSProvider (%s)",
                exc,
                self.fallback_edge_voice,
            )

        async for chunk in self._fallback_edge.synthesize_stream(
            cleaned,
            voice=self._resolve_fallback_voice(voice),
            sentence_index=sentence_index,
        ):
            yield chunk

    async def synthesize_bytes(
        self,
        text: str,
        *,
        voice: str | None = None,
    ) -> tuple[bytes, str, float]:
        cleaned = text.strip()
        if not cleaned:
            return (b"", "audio/wav", 0.0)

        t0 = time.perf_counter()
        parts: list[bytes] = []
        mime_type = "audio/wav"
        async for chunk in self.synthesize_stream(cleaned, voice=voice):
            parts.append(chunk.audio_bytes)
            mime_type = chunk.mime_type
        total_ms = (time.perf_counter() - t0) * 1000.0
        return (b"".join(parts), mime_type, round(total_ms, 2))


class LocalTTSProvider:
    """Optional local TTS hook (kokoro_onnx / piper) with minimal WAV fallback."""

    name: str = "local"

    def __init__(
        self,
        default_voice: str = "af_bella",
        model_path: str | None = None,
        voices_path: str | None = None,
    ) -> None:
        self.default_voice = default_voice
        self.model_path = model_path
        self.voices_path = voices_path
        self._kokoro: object | None = None
        self._piper: object | None = None

    def _synthesize_local_sync(self, text: str, voice: str) -> bytes:
        # 1. Try kokoro_onnx if installed and model files exist
        if (
            self.model_path
            and self.voices_path
            and Path(self.model_path).is_file()
            and Path(self.voices_path).is_file()
        ):
            try:
                import numpy as np  # noqa: PLC0415
                from kokoro_onnx import Kokoro  # noqa: PLC0415

                if self._kokoro is None:
                    self._kokoro = Kokoro(self.model_path, self.voices_path)
                samples, sample_rate = self._kokoro.create(  # type: ignore[attr-defined]
                    text, voice=voice, speed=1.0
                )
                pcm = (np.clip(samples, -1.0, 1.0) * 32767.0).astype(np.int16).tobytes()
                return pcm_to_wav(pcm, sample_rate=int(sample_rate), channels=1, sample_width=2)
            except Exception:
                pass

        # 2. Try piper-tts if installed and model file exists
        if self.model_path and Path(self.model_path).is_file():
            try:
                from piper.voice import PiperVoice  # noqa: PLC0415

                if self._piper is None:
                    self._piper = PiperVoice.load(self.model_path)
                buf = io.BytesIO()
                with wave.open(buf, "wb") as wf:
                    self._piper.synthesize(text, wf)  # type: ignore[attr-defined]
                return buf.getvalue()
            except Exception:
                pass

        # 3. Deterministic fallback to valid minimal PCM WAV
        return build_minimal_wav(text)

    async def synthesize_stream(
        self,
        text: str,
        *,
        voice: str | None = None,
        sentence_index: int = 0,
    ) -> AsyncIterator[TTSChunk]:
        cleaned = text.strip()
        if not cleaned:
            return

        selected_voice = voice or self.default_voice
        t0 = time.perf_counter()
        wav_bytes = await asyncio.to_thread(
            self._synthesize_local_sync, cleaned, selected_voice
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        yield TTSChunk(
            audio_bytes=wav_bytes,
            mime_type="audio/wav",
            sentence_index=sentence_index,
            is_first_chunk=True,
            latency_ms=round(elapsed_ms, 2),
        )

    async def synthesize_bytes(
        self,
        text: str,
        *,
        voice: str | None = None,
    ) -> tuple[bytes, str, float]:
        cleaned = text.strip()
        if not cleaned:
            return (b"", "audio/wav", 0.0)

        t0 = time.perf_counter()
        parts: list[bytes] = []
        async for chunk in self.synthesize_stream(cleaned, voice=voice):
            parts.append(chunk.audio_bytes)
        total_ms = (time.perf_counter() - t0) * 1000.0
        return (b"".join(parts), "audio/wav", round(total_ms, 2))


class MockTTSProvider:
    """Deterministic $0 TTS mock returning valid minimal RIFF/WAVE audio immediately."""

    name: str = "mock"

    def __init__(self, default_voice: str = "mock-voice") -> None:
        self.default_voice = default_voice

    async def synthesize_stream(
        self,
        text: str,
        *,
        voice: str | None = None,
        sentence_index: int = 0,
    ) -> AsyncIterator[TTSChunk]:
        cleaned = text.strip()
        if not cleaned:
            return

        t0 = time.perf_counter()
        wav_bytes = build_minimal_wav(cleaned)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        yield TTSChunk(
            audio_bytes=wav_bytes,
            mime_type="audio/wav",
            sentence_index=sentence_index,
            is_first_chunk=True,
            latency_ms=round(elapsed_ms, 3),
        )

    async def synthesize_bytes(
        self,
        text: str,
        *,
        voice: str | None = None,
    ) -> tuple[bytes, str, float]:
        cleaned = text.strip()
        if not cleaned:
            return (b"", "audio/wav", 0.0)

        t0 = time.perf_counter()
        wav_bytes = build_minimal_wav(cleaned)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return (wav_bytes, "audio/wav", round(elapsed_ms, 3))


def create_tts_provider(settings: Settings) -> TTSProvider:
    """Instantiate the configured TTS provider."""
    provider = settings.tts_provider
    if provider == "mock":
        return MockTTSProvider(default_voice=settings.active_tts_voice)
    if provider == "edge":
        return EdgeTTSProvider(
            default_voice=settings.active_tts_voice,
            language=settings.language,
        )
    if provider == "gemini":
        fallback_edge_voice = (
            settings.tts_voice_es if settings.language == "es" else settings.tts_voice_en
        )
        return GeminiTTSProvider(
            api_key=settings.gemini_api_key,
            model=settings.gemini_tts_model,
            default_voice=settings.gemini_tts_voice,
            language=settings.language,
            fallback_edge_voice=fallback_edge_voice,
        )
    if provider == "local":
        return LocalTTSProvider(default_voice=settings.active_tts_voice)
    raise ValueError(f"Unsupported tts_provider: {provider!r}")
