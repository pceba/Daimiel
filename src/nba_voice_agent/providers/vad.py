"""Voice Activity Detection (VAD) and endpointing for 16kHz mono PCM16 audio."""

from __future__ import annotations

import array
import io
import math
import struct
import time
import wave
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class VADConfig(BaseModel):
    """Configuration for frame-level VAD and end-of-turn hangover endpointing."""

    sample_rate: int = Field(default=16000, ge=8000, le=48000)
    frame_ms: int = Field(default=20, ge=10, le=100)
    speech_threshold: float = Field(default=0.02, ge=0.0, le=1.0)
    min_speech_ms: float = Field(default=120.0, ge=0.0)
    silence_hangover_ms: float = Field(default=450.0, ge=20.0)
    silero_model_path: str | None = Field(default=None)
    silero_threshold: float = Field(default=0.5, ge=0.0, le=1.0)


class VADEvent(BaseModel):
    """Frame-level VAD decision and endpointing transition flags."""

    is_speech: bool
    speech_started: bool = False
    speech_ended: bool = False
    in_speech: bool = False
    energy: float = 0.0
    vad_ms: float = 0.0
    speech_duration_ms: float = 0.0
    silence_duration_ms: float = 0.0
    backend: str = "rms"


def generate_pcm_tone(
    duration_ms: int,
    amplitude: float = 0.25,
    *,
    freq_hz: float = 440.0,
    sample_rate: int = 16000,
) -> bytes:
    """Generate deterministic 16kHz mono PCM16 sine wave (or silence if amplitude=0).

    `amplitude` accepts either normalized float in [0.0, 1.0] or raw int16 peak > 1.0.
    """
    if duration_ms <= 0:
        return b""

    num_samples = int(sample_rate * (duration_ms / 1000.0))
    if amplitude <= 0.0:
        return b"\x00\x00" * num_samples

    if amplitude <= 1.0:
        peak = int(round(amplitude * 32767.0))
    else:
        peak = min(int(round(amplitude)), 32767)

    two_pi_f = 2.0 * math.pi * freq_hz / float(sample_rate)
    samples = array.array(
        "h",
        (
            max(-32768, min(32767, int(round(peak * math.sin(two_pi_f * i)))))
            for i in range(num_samples)
        ),
    )
    return samples.tobytes()


def pcm16_to_wav(
    pcm_bytes: bytes, *, sample_rate: int = 16000, channels: int = 1
) -> bytes:
    """Wrap raw PCM16 little-endian bytes into a standard RIFF/WAVE container."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


class VoiceActivityDetector:
    """Streaming VAD with RMS energy + hangover endpointing and optional Silero ONNX."""

    def __init__(self, config: VADConfig | None = None) -> None:
        self.config = config or VADConfig()
        self._in_speech: bool = False
        self._speech_ms: float = 0.0
        self._silence_ms: float = 0.0
        self._total_vad_ms: float = 0.0
        self._backend: str = "rms"
        self._silero_session: Any | None = None
        self._silero_state: Any | None = None
        self._init_optional_silero()

    def _init_optional_silero(self) -> None:
        """Load optional Silero VAD ONNX session if onnxruntime and model file exist."""
        model_path = self.config.silero_model_path
        if not model_path or not Path(model_path).is_file():
            return
        try:
            import numpy as np  # noqa: PLC0415
            import onnxruntime as ort  # noqa: PLC0415

            self._silero_session = ort.InferenceSession(
                str(model_path), providers=["CPUExecutionProvider"]
            )
            self._silero_state = np.zeros((2, 1, 128), dtype=np.float32)
            self._backend = "silero_onnx"
        except Exception:
            self._silero_session = None
            self._silero_state = None
            self._backend = "rms"

    @property
    def backend(self) -> str:
        return self._backend

    @property
    def in_speech(self) -> bool:
        return self._in_speech

    @property
    def total_vad_ms(self) -> float:
        return self._total_vad_ms

    @property
    def frame_bytes(self) -> int:
        """Expected byte length of a single configured PCM16 mono frame."""
        return int(self.config.sample_rate * (self.config.frame_ms / 1000.0)) * 2

    def reset(self) -> None:
        """Reset endpointing state between utterances."""
        self._in_speech = False
        self._speech_ms = 0.0
        self._silence_ms = 0.0
        self._total_vad_ms = 0.0
        if self._silero_session is not None:
            try:
                import numpy as np  # noqa: PLC0415

                self._silero_state = np.zeros((2, 1, 128), dtype=np.float32)
            except Exception:
                self._silero_state = None

    @staticmethod
    def compute_rms(pcm_bytes: bytes) -> float:
        """Compute normalized RMS energy in [0.0, 1.0] from PCM16 little-endian bytes."""
        n_bytes = len(pcm_bytes) - (len(pcm_bytes) % 2)
        if n_bytes <= 0:
            return 0.0
        n_samples = n_bytes // 2
        samples = struct.unpack(f"<{n_samples}h", pcm_bytes[:n_bytes])
        mean_sq = sum(s * s for s in samples) / float(n_samples)
        return min(1.0, math.sqrt(mean_sq) / 32768.0)

    def _score_frame(self, pcm_bytes: bytes) -> tuple[bool, float]:
        """Return (is_speech, score) using Silero ONNX if loaded, else RMS energy."""
        if self._silero_session is not None and self._silero_state is not None:
            try:
                import numpy as np  # noqa: PLC0415

                n_bytes = len(pcm_bytes) - (len(pcm_bytes) % 2)
                if n_bytes > 0:
                    audio = (
                        np.frombuffer(pcm_bytes[:n_bytes], dtype=np.int16).astype(
                            np.float32
                        )
                        / 32768.0
                    )[None, :]
                    sr = np.array([self.config.sample_rate], dtype=np.int64)
                    out, new_state = self._silero_session.run(
                        None,
                        {"input": audio, "state": self._silero_state, "sr": sr},
                    )
                    self._silero_state = new_state
                    prob = float(out[0][0])
                    return (prob >= self.config.silero_threshold, prob)
            except Exception:
                # Fall back deterministically to RMS if Silero input shape mismatches
                pass

        rms = self.compute_rms(pcm_bytes)
        return (rms >= self.config.speech_threshold, rms)

    def process_frame(self, pcm_bytes: bytes) -> VADEvent:
        """Process one PCM16 frame (e.g., 20ms or 30ms) and update endpointing state."""
        t0 = time.perf_counter()

        n_samples = len(pcm_bytes) // 2
        if n_samples > 0:
            frame_duration_ms = (n_samples / float(self.config.sample_rate)) * 1000.0
        else:
            frame_duration_ms = float(self.config.frame_ms)

        is_speech, energy = self._score_frame(pcm_bytes)
        speech_started = False
        speech_ended = False

        if not self._in_speech:
            if is_speech:
                self._speech_ms += frame_duration_ms
                self._silence_ms = 0.0
                if self._speech_ms >= self.config.min_speech_ms:
                    self._in_speech = True
                    speech_started = True
            else:
                self._speech_ms = 0.0
                self._silence_ms += frame_duration_ms
        else:
            if is_speech:
                self._speech_ms += frame_duration_ms
                self._silence_ms = 0.0
            else:
                self._silence_ms += frame_duration_ms
                if self._silence_ms >= self.config.silence_hangover_ms:
                    self._in_speech = False
                    speech_ended = True

        vad_ms = (time.perf_counter() - t0) * 1000.0
        self._total_vad_ms += vad_ms

        event = VADEvent(
            is_speech=is_speech,
            speech_started=speech_started,
            speech_ended=speech_ended,
            in_speech=self._in_speech,
            energy=round(energy, 6),
            vad_ms=round(vad_ms, 4),
            speech_duration_ms=round(self._speech_ms, 2),
            silence_duration_ms=round(self._silence_ms, 2),
            backend=self._backend,
        )

        if speech_ended:
            self._speech_ms = 0.0
            self._silence_ms = 0.0

        return event

    def process_stream(self, pcm_bytes: bytes) -> list[VADEvent]:
        """Slice a contiguous PCM16 buffer into `frame_ms` frames and run VAD."""
        step = self.frame_bytes
        if step <= 0 or not pcm_bytes:
            return []
        events: list[VADEvent] = []
        for offset in range(0, len(pcm_bytes), step):
            chunk = pcm_bytes[offset : offset + step]
            if len(chunk) < 2:
                continue
            events.append(self.process_frame(chunk))
        return events
