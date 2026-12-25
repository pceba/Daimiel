"""Integration tests for VAD, STT/TTS mocks, streaming NBAVoiceAgent, barge-in, briefing, and telemetry."""

from __future__ import annotations

import asyncio
import base64
import io
import time
import wave
from collections.abc import Generator
from pathlib import Path

import pytest

from nba_voice_agent.agent import NBAVoiceAgent
from nba_voice_agent.briefing import MorningBriefingService
from nba_voice_agent.config import Settings
from nba_voice_agent.providers.stt import MockSTTProvider, build_roster_biasing_prompt
from nba_voice_agent.providers.tts import MockTTSProvider
from nba_voice_agent.providers.vad import VADConfig, VoiceActivityDetector, generate_pcm_tone
from nba_voice_agent.retrieval import HybridRetriever
from nba_voice_agent.schemas import (
    GroundingCheckResult,
    LatencyBreakdown,
    TurnTrace,
)
from nba_voice_agent.telemetry import TelemetryStore, compute_unit_economics, summarize_latencies
from nba_voice_agent.warehouse import NBAWarehouse

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DB_PATH = PROJECT_ROOT / "data" / "eval_snapshot.duckdb"
CORPUS_PATH = PROJECT_ROOT / "data" / "eval_corpus.jsonl"


@pytest.fixture(scope="module")
def warehouse() -> Generator[NBAWarehouse, None, None]:
    with NBAWarehouse(DB_PATH, read_only=True) as wh:
        yield wh


@pytest.fixture(scope="module")
def retriever() -> HybridRetriever:
    return HybridRetriever.from_jsonl(CORPUS_PATH)


@pytest.fixture
def agent(tmp_path: Path, warehouse: NBAWarehouse, retriever: HybridRetriever) -> NBAVoiceAgent:
    settings = Settings(
        NBA_AGENT_LLM_PROVIDER="mock",
        NBA_AGENT_STT_PROVIDER="mock",
        NBA_AGENT_TTS_PROVIDER="mock",
        NBA_AGENT_DB_PATH=DB_PATH,
        NBA_AGENT_CORPUS_PATH=CORPUS_PATH,
        NBA_AGENT_TRACE_PATH=tmp_path / "traces.jsonl",
        NBA_AGENT_BRIEFING_CACHE_DIR=tmp_path / "briefings",
    )
    return NBAVoiceAgent(
        settings=settings,
        warehouse=warehouse,
        retriever=retriever,
        telemetry=TelemetryStore(tmp_path / "traces.jsonl"),
    )


# ---------------------------------------------------------------------------
# Voice Providers (VAD / STT / TTS) Tests
# ---------------------------------------------------------------------------


def test_vad_silence_speech_hangover_transitions() -> None:
    vad = VoiceActivityDetector(
        VADConfig(
            sample_rate=16000,
            frame_ms=20,
            speech_threshold=0.02,
            min_speech_ms=100.0,
            silence_hangover_ms=200.0,
        )
    )

    silence_before = generate_pcm_tone(duration_ms=100, amplitude=0.0)
    speech_burst = generate_pcm_tone(duration_ms=240, amplitude=0.35, freq_hz=440.0)
    silence_after = generate_pcm_tone(duration_ms=300, amplitude=0.0)

    events = vad.process_stream(silence_before + speech_burst + silence_after)
    start_indices = [i for i, e in enumerate(events) if e.speech_started]
    end_indices = [i for i, e in enumerate(events) if e.speech_ended]

    assert len(start_indices) == 1
    assert len(end_indices) == 1
    assert start_indices[0] < end_indices[0]
    assert vad.in_speech is False
    assert vad.total_vad_ms >= 0.0

    vad.reset()
    assert vad.total_vad_ms == 0.0


async def test_roster_biasing_prompt_and_mock_stt(warehouse: NBAWarehouse) -> None:
    roster = warehouse.get_active_roster_names()
    prompt_es = build_roster_biasing_prompt(roster, language="es")
    prompt_en = build_roster_biasing_prompt(roster, language="en")

    assert prompt_es.startswith("NBA anoche.")
    assert prompt_en.startswith("NBA last night.")
    assert len(prompt_es) <= 650
    assert len(prompt_en.split()) <= 140
    assert "Nikola Jokic" in prompt_es or "Jayson Tatum" in prompt_es

    stt = MockSTTProvider()
    res = await stt.transcribe(
        b"MOCK_TEXT:\xc2\xbfC\xc3\xb3mo jug\xc3\xb3 Wemby anoche?",
        language="es",
        roster_names=roster,
    )
    assert res.provider == "mock"
    assert res.text == "¿Cómo jugó Wemby anoche?"
    assert res.roster_prompt_used == prompt_es
    assert res.latency_ms >= 0.0


async def test_mock_tts_provider_produces_valid_riff_wave() -> None:
    tts = MockTTSProvider()

    chunks = [c async for c in tts.synthesize_stream("Boston ganó 124 a 121.", sentence_index=0)]
    assert len(chunks) == 1
    assert chunks[0].mime_type == "audio/wav"
    assert chunks[0].is_first_chunk is True
    assert chunks[0].audio_bytes[:4] == b"RIFF"
    assert chunks[0].audio_bytes[8:12] == b"WAVE"

    with wave.open(io.BytesIO(chunks[0].audio_bytes), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getsampwidth() == 2
        assert wf.getframerate() == 16000
        assert wf.getnframes() > 0

    raw_bytes, mime_type, latency_ms = await tts.synthesize_bytes("Hello NBA.")
    assert mime_type == "audio/wav"
    assert raw_bytes[:4] == b"RIFF"
    assert latency_ms >= 0.0


# ---------------------------------------------------------------------------
# Streaming NBAVoiceAgent Tests
# ---------------------------------------------------------------------------


async def test_stream_turn_yields_tool_sentence_audio_and_complete(
    agent: NBAVoiceAgent,
) -> None:
    events = [
        ev
        async for ev in agent.stream_turn(
            "¿Qué pasó anoche en la NBA?",
            session_id="stream_test",
            language="es",
            with_audio=True,
        )
    ]

    tool_events = [e for e in events if e["type"] == "tool_call"]
    sent_events = [e for e in events if e["type"] == "sentence"]
    done_events = [e for e in events if e["type"] == "turn_complete"]

    assert len(tool_events) >= 1
    assert len(sent_events) >= 2
    assert len(done_events) == 1

    first_sent = sent_events[0]
    assert first_sent["index"] == 0
    assert first_sent["audio_b64"] is not None
    assert first_sent["audio_mime"] == "audio/wav"
    assert first_sent["ttfa_ms"] is not None and first_sent["ttfa_ms"] > 0.0
    assert base64.b64decode(first_sent["audio_b64"])[:4] == b"RIFF"

    response = done_events[0]["response"]
    assert response.trace.grounding.passed is True
    assert len(response.citations) > 0
    assert response.audio_b64 is not None
    assert base64.b64decode(response.audio_b64)[:4] == b"RIFF"


async def test_multi_turn_session_state_and_coreference(agent: NBAVoiceAgent) -> None:
    sid = "coref_session"
    turn1 = await agent.run_turn("¿Cómo jugó Jayson Tatum anoche?", session_id=sid)
    assert "Jayson Tatum" in turn1.trace.resolved_entities.players
    assert turn1.trace.grounding.passed is True

    session = agent.get_session(sid)
    assert "Jayson Tatum" in session.last_players
    assert len(session.messages) == 2

    turn2 = await agent.run_turn("¿Y cómo tiró él de tres?", session_id=sid)
    assert turn2.trace.resolved_entities.used_coreference is True
    assert "Jayson Tatum" in turn2.trace.resolved_entities.players
    assert turn2.trace.grounding.passed is True
    assert len(agent.get_session(sid).messages) == 4


async def test_barge_in_cancel_event_and_memory_truncation(agent: NBAVoiceAgent) -> None:
    sid = "barge_in_session"
    cancel_event = asyncio.Event()
    events: list[dict[str, object]] = []

    async for ev in agent.stream_turn(
        "¿Qué pasó anoche en la NBA?",
        session_id=sid,
        language="es",
        with_audio=True,
        cancel_event=cancel_event,
    ):
        events.append(ev)
        if ev["type"] == "sentence" and ev["index"] == 0:
            cancel_event.set()

    sent_events = [e for e in events if e["type"] == "sentence"]
    interrupted_events = [e for e in events if e["type"] == "interrupted"]
    done_events = [e for e in events if e["type"] == "turn_complete"]

    assert len(sent_events) == 1
    assert len(interrupted_events) == 1
    assert interrupted_events[0]["spoken_sentences_completed"] == 1
    assert len(done_events) == 1

    response = done_events[0]["response"]
    assert response.trace.interrupted_at_sentence == 1

    # Explicitly calling handle_barge_in truncates stored assistant memory in SessionState
    truncated = agent.handle_barge_in(sid, 1)
    assert "[interrupted]" in truncated
    session = agent.get_session(sid)
    assert session.messages[-1]["role"] == "assistant"
    assert session.messages[-1]["content"] == truncated
    assert len(session.active_turn_sentences) == 1


async def test_run_voice_turn_end_to_end_with_mock_stt(agent: NBAVoiceAgent) -> None:
    payload = b"MOCK_TEXT:How did Nikola Jokic play last night?"
    response = await agent.run_voice_turn(
        payload,
        session_id="voice_e2e",
        language="en",
        with_audio=True,
    )
    assert response.trace.user_text == "How did Nikola Jokic play last night?"
    assert "31" in response.answer
    assert response.trace.grounding.passed is True
    assert response.audio_b64 is not None
    assert response.audio_mime == "audio/wav"
    assert base64.b64decode(response.audio_b64)[:4] == b"RIFF"


@pytest.mark.parametrize(
    "trap_query",
    [
        "¿Cuántos puntos metió Michael Jordan anoche?",
        "¿Cómo quedó el Real Madrid en fútbol ayer?",
    ],
)
async def test_abstention_traps_abstain_and_pass_grounding(
    agent: NBAVoiceAgent, trap_query: str
) -> None:
    response = await agent.run_turn(trap_query, session_id="trap_session")
    assert response.abstained is True
    assert response.trace.abstained is True
    assert response.trace.grounding.passed is True
    assert len(response.trace.tool_calls) == 0


# ---------------------------------------------------------------------------
# MorningBriefingService Tests
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("lang", ["es", "en"])
async def test_morning_briefing_grounded_and_disk_cached(
    tmp_path: Path,
    warehouse: NBAWarehouse,
    retriever: HybridRetriever,
    lang: str,
) -> None:
    cache_dir = tmp_path / f"briefings_{lang}"
    settings = Settings(
        NBA_AGENT_TTS_PROVIDER="mock",
        NBA_AGENT_BRIEFING_CACHE_DIR=cache_dir,
    )
    service = MorningBriefingService(settings=settings, warehouse=warehouse, retriever=retriever)

    t0 = time.perf_counter()
    briefing1, cached1 = await service.generate_briefing(
        language=lang,  # type: ignore[arg-type]
        favorite_teams=["BOS"],
        with_audio=True,
    )
    gen_ms = (time.perf_counter() - t0) * 1000.0

    assert cached1 is False
    assert briefing1.briefing_date == "2026-12-23"
    assert briefing1.language == lang
    assert briefing1.grounding.passed is True
    assert len(briefing1.storylines) == 5
    assert len(briefing1.sentences) >= 2
    assert briefing1.audio_path is not None and Path(briefing1.audio_path).is_file()
    assert len(list(cache_dir.glob("*.json"))) == 1

    t1 = time.perf_counter()
    briefing2, cached2 = await service.generate_briefing(
        language=lang,  # type: ignore[arg-type]
        favorite_teams=["BOS"],
        with_audio=True,
    )
    hit_ms = (time.perf_counter() - t1) * 1000.0

    assert cached2 is True
    assert briefing2.script == briefing1.script
    assert briefing2.audio_path == briefing1.audio_path
    assert hit_ms < gen_ms


# ---------------------------------------------------------------------------
# TelemetryStore & Unit Economics Tests
# ---------------------------------------------------------------------------


def test_compute_unit_economics_free_vs_enterprise_stack() -> None:
    free = compute_unit_economics(
        prompt_tokens=600,
        completion_tokens=150,
        tts_characters=320,
        llm_provider="groq",
        tts_provider="edge",
    )
    assert free.actual_cost_usd == 0.0
    assert free.projected_openai_1k_turns_usd > 0.0
    assert free.projected_elevenlabs_1k_turns_usd > 0.0

    paid = compute_unit_economics(
        prompt_tokens=600,
        completion_tokens=150,
        tts_characters=320,
        llm_provider="openai",
        tts_provider="elevenlabs",
    )
    assert paid.actual_cost_usd > 0.0


def test_telemetry_store_and_summarize_latencies(tmp_path: Path) -> None:
    store = TelemetryStore(tmp_path / "traces.jsonl")
    assert store.get_recent_traces() == []
    empty_summary = summarize_latencies([])
    assert empty_summary["trace_count"] == 0.0

    latencies = [(100.0, 200.0, True), (150.0, 300.0, True), (250.0, 450.0, False)]
    for idx, (ttfa, total, passed) in enumerate(latencies):
        trace = TurnTrace(
            turn_id=f"turn_{idx}",
            session_id="telemetry_test",
            user_text=f"query {idx}",
            assistant_text=f"answer {idx}",
            latency=LatencyBreakdown(
                stt_ms=10.0,
                tools_ms=15.0,
                llm_ttft_ms=40.0,
                tts_first_chunk_ms=35.0,
                ttfa_ms=ttfa,
                total_ms=total,
            ),
            grounding=GroundingCheckResult(passed=passed),
            economics=compute_unit_economics(500, 100, 200, "mock", "mock"),
        )
        store.append(trace)

    recent = store.get_recent_traces(limit=2, newest_first=True)
    assert [t.turn_id for t in recent] == ["turn_2", "turn_1"]

    summary = store.summarize()
    assert summary["trace_count"] == 3.0
    assert summary["p50_ttfa_ms"] == pytest.approx(150.0, abs=0.1)
    assert summary["p95_ttfa_ms"] == pytest.approx(240.0, abs=0.1)
    assert summary["p50_total_ms"] == pytest.approx(300.0, abs=0.1)
    assert summary["grounding_pass_rate"] == pytest.approx(2 / 3, abs=0.001)
    assert summary["total_actual_cost_usd"] == 0.0
    assert summary["avg_projected_1k_turns_usd"] > 0.0
