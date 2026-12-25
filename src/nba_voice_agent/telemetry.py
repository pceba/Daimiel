"""Thread-safe JSONL trace store, latency aggregation, and FDE unit economics."""

from __future__ import annotations

import json
import threading
from pathlib import Path

import numpy as np

from nba_voice_agent.schemas import TurnTrace, UnitEconomics

# Providers that run at $0 variable API cost in this stack
FREE_LLM_PROVIDERS: frozenset[str] = frozenset({"mock", "groq", "gemini", "ollama"})
FREE_TTS_PROVIDERS: frozenset[str] = frozenset({"mock", "edge", "local"})

# Transparent reference rates for projected enterprise unit economics
OPENAI_GPT4O_INPUT_PER_1M_USD: float = 2.50
OPENAI_GPT4O_OUTPUT_PER_1M_USD: float = 10.00
OPENAI_GPT4O_MINI_INPUT_PER_1M_USD: float = 0.15
OPENAI_GPT4O_MINI_OUTPUT_PER_1M_USD: float = 0.60
OPENAI_WHISPER_PER_TURN_USD: float = 0.0006  # ~6s query at $0.006/min
ELEVENLABS_PER_1K_CHARS_USD: float = 0.30


def compute_unit_economics(
    prompt_tokens: int,
    completion_tokens: int,
    tts_characters: int,
    llm_provider: str,
    tts_provider: str,
) -> UnitEconomics:
    """Compute actual $0-stack spend vs projected enterprise cost per 1,000 voice turns."""
    p_tok = max(0, int(prompt_tokens))
    c_tok = max(0, int(completion_tokens))
    tts_chars = max(0, int(tts_characters))

    llm_norm = llm_provider.strip().lower()
    tts_norm = tts_provider.strip().lower()

    actual_llm_usd = 0.0
    if llm_norm not in FREE_LLM_PROVIDERS:
        actual_llm_usd = (
            p_tok * OPENAI_GPT4O_MINI_INPUT_PER_1M_USD / 1_000_000.0
            + c_tok * OPENAI_GPT4O_MINI_OUTPUT_PER_1M_USD / 1_000_000.0
        )

    actual_tts_usd = 0.0
    if tts_norm not in FREE_TTS_PROVIDERS:
        actual_tts_usd = tts_chars * ELEVENLABS_PER_1K_CHARS_USD / 1_000.0

    actual_cost_usd = actual_llm_usd + actual_tts_usd

    # Projected enterprise stack per 1,000 turns (GPT-4o + Whisper + ElevenLabs)
    per_turn_openai_usd = (
        p_tok * OPENAI_GPT4O_INPUT_PER_1M_USD / 1_000_000.0
        + c_tok * OPENAI_GPT4O_OUTPUT_PER_1M_USD / 1_000_000.0
        + OPENAI_WHISPER_PER_TURN_USD
    )
    projected_openai_1k = per_turn_openai_usd * 1_000.0
    projected_elevenlabs_1k = (tts_chars * ELEVENLABS_PER_1K_CHARS_USD / 1_000.0) * 1_000.0

    return UnitEconomics(
        actual_cost_usd=round(actual_cost_usd, 6),
        projected_openai_1k_turns_usd=round(projected_openai_1k, 4),
        projected_elevenlabs_1k_turns_usd=round(projected_elevenlabs_1k, 4),
        prompt_tokens=p_tok,
        completion_tokens=c_tok,
        tts_characters=tts_chars,
    )


def summarize_latencies(traces: list[TurnTrace]) -> dict[str, float]:
    """Compute P50/P95 latency metrics and grounding pass rate across TurnTrace records."""
    metrics = (
        "ttfa_ms",
        "total_ms",
        "stt_ms",
        "tools_ms",
        "llm_ttft_ms",
        "tts_first_chunk_ms",
    )
    if not traces:
        summary = {f"{pct}_{m}": 0.0 for m in metrics for pct in ("p50", "p95")}
        summary["grounding_pass_rate"] = 0.0
        summary["trace_count"] = 0.0
        summary["total_actual_cost_usd"] = 0.0
        summary["avg_projected_1k_turns_usd"] = 0.0
        return summary

    summary: dict[str, float] = {}
    for field in metrics:
        values = np.asarray(
            [float(getattr(t.latency, field, 0.0)) for t in traces], dtype=np.float64
        )
        summary[f"p50_{field}"] = round(float(np.percentile(values, 50)), 2)
        summary[f"p95_{field}"] = round(float(np.percentile(values, 95)), 2)

    passed_count = sum(1 for t in traces if t.grounding.passed)
    summary["grounding_pass_rate"] = round(passed_count / len(traces), 4)
    summary["trace_count"] = float(len(traces))
    summary["total_actual_cost_usd"] = round(
        sum(float(t.economics.actual_cost_usd) for t in traces), 6
    )
    projected_totals = [
        float(t.economics.projected_openai_1k_turns_usd)
        + float(t.economics.projected_elevenlabs_1k_turns_usd)
        for t in traces
    ]
    summary["avg_projected_1k_turns_usd"] = round(float(np.mean(projected_totals)), 4)
    return summary


class TelemetryStore:
    """Thread-safe JSONL store for TurnTrace observability records."""

    def __init__(self, trace_path: Path | str) -> None:
        self.trace_path = Path(trace_path)
        self._lock = threading.Lock()

    def append(self, trace: TurnTrace) -> None:
        """Append a single TurnTrace as a JSON line."""
        line = trace.model_dump_json() + "\n"
        with self._lock:
            self.trace_path.parent.mkdir(parents=True, exist_ok=True)
            with self.trace_path.open("a", encoding="utf-8") as fh:
                fh.write(line)

    # Alias for convenience
    record = append

    def get_recent_traces(self, limit: int = 50, newest_first: bool = False) -> list[TurnTrace]:
        """Read up to the most recent `limit` traces from the JSONL log."""
        if limit <= 0:
            return []
        with self._lock:
            if not self.trace_path.exists():
                return []
            with self.trace_path.open("r", encoding="utf-8") as fh:
                raw_lines = [ln.strip() for ln in fh if ln.strip()]

        selected = raw_lines[-limit:]
        traces: list[TurnTrace] = []
        for raw in selected:
            try:
                traces.append(TurnTrace.model_validate(json.loads(raw)))
            except Exception:
                continue
        if newest_first:
            traces.reverse()
        return traces

    def summarize(self, limit: int = 200) -> dict[str, float]:
        """Compute latency percentiles and grounding pass rate over recent traces."""
        return summarize_latencies(self.get_recent_traces(limit=limit))
