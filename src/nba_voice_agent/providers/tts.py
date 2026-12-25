"""Streaming Text-to-Speech (TTS) providers ($0 Edge TTS, local hook, deterministic mock)."""

from __future__ import annotations

import asyncio
import io
import time
import wave
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Protocol, runtime_checkable

from pydantic import BaseModel

from nba_voice_agent.config import Settings
from nba_voice_agent.providers.vad import generate_pcm_tone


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
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm)
    return buf.getvalue()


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
    """$0 neural streaming TTS using Microsoft Edge TTS (`audio/mpeg`)."""

    name: str = "edge"

    def __init__(
        self,
        default_voice: str = "es-ES-AlvaroNeural",
        rate: str = "+0%",
        volume: str = "+0%",
    ) -> None:
        self.default_voice = default_voice
        self.rate = rate
        self.volume = volume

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
        t0 = time.perf_counter()
        communicate = edge_tts.Communicate(
            cleaned,
            voice=selected_voice,
            rate=self.rate,
            volume=self.volume,
        )

        is_first = True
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
                buf = io.BytesIO()
                with wave.open(buf, "wb") as wf:
                    wf.setnchannels(1)
                    wf.setsampwidth(2)
                    wf.setframerate(int(sample_rate))
                    wf.writeframes(pcm)
                return buf.getvalue()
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
        return EdgeTTSProvider(default_voice=settings.active_tts_voice)
    if provider == "local":
        return LocalTTSProvider(default_voice=settings.active_tts_voice)
    raise ValueError(f"Unsupported tts_provider: {provider!r}")
