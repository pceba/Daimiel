"""Comprehensive FastAPI REST + WebSocket streaming tests for nba-voice-agent."""

from __future__ import annotations

import asyncio
import base64
import json
import mimetypes
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

import nba_voice_agent.server as server_module
from nba_voice_agent.config import PROJECT_ROOT, Settings
from nba_voice_agent.ingest.snapshot_builder import FLAGSHIP_DATE
from nba_voice_agent.server import create_app
from nba_voice_agent.warehouse import pad_recent_form


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    """Isolated $0 mock Settings pointing to temporary DuckDB, corpus, traces, and briefing cache."""
    return Settings(
        NBA_AGENT_LLM_PROVIDER="mock",
        NBA_AGENT_STT_PROVIDER="mock",
        NBA_AGENT_TTS_PROVIDER="mock",
        NBA_AGENT_LANGUAGE="es",
        NBA_AGENT_FAVORITE_TEAMS=["BOS", "LAL", "DEN"],
        NBA_AGENT_DB_PATH=tmp_path / "eval_snapshot.duckdb",
        NBA_AGENT_CORPUS_PATH=tmp_path / "eval_corpus.jsonl",
        NBA_AGENT_TRACE_PATH=tmp_path / "traces.jsonl",
        NBA_AGENT_BRIEFING_CACHE_DIR=tmp_path / "briefings",
        NBA_AGENT_PROFILE_PATH=tmp_path / "user_profile.json",
    )


@pytest.fixture()
def client(test_settings: Settings) -> TestClient:
    app = create_app(test_settings)
    with TestClient(app) as test_client:
        yield test_client


def _receive_until(
    ws: Any,
    stop_predicate: Any,
    max_messages: int = 80,
) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for _ in range(max_messages):
        msg = ws.receive_json()
        events.append(msg)
        if stop_predicate(msg):
            break
    return events


# ---------------------------------------------------------------------------
# REST Endpoint Tests
# ---------------------------------------------------------------------------


def test_health_and_static_frontend(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["latest_date"] == FLAGSHIP_DATE
    assert data["providers"]["llm"] == "mock"
    assert data["providers"]["stt"] == "mock"
    assert data["providers"]["tts"] == "mock"
    assert "model" in data["providers"]
    assert data["favorite_teams"] == ["BOS", "LAL", "DEN"]
    assert data["language"] == "es"

    # Static frontend files served cleanly at /
    index_resp = client.get("/")
    assert index_resp.status_code == 200
    assert "NBA Morning Voice Agent" in index_resp.text

    css_resp = client.get("/styles.css")
    assert css_resp.status_code == 200

    js_resp = client.get("/app.js")
    assert js_resp.status_code == 200
    assert "/ws/voice/" in js_resp.text


def test_slate_and_provider_config_endpoints(client: TestClient) -> None:
    slate_resp = client.get("/api/slate")
    assert slate_resp.status_code == 200
    slate = slate_resp.json()
    assert slate["date"] == FLAGSHIP_DATE
    assert FLAGSHIP_DATE in slate["available_dates"]
    assert len(slate["games"]) >= 5
    assert slate["games"][0]["home_logo"].startswith("https://a.espncdn.com/")
    assert slate["games"][0]["away_logo"].startswith("https://a.espncdn.com/")
    assert len(slate["storylines"]) >= 5

    models_resp = client.post(
        "/api/config/models",
        json={"provider": "gemini"},
    )
    assert models_resp.status_code == 200
    mdata = models_resp.json()
    assert mdata["provider"] == "gemini"
    model_ids = [m["id"] for m in mdata["models"]]
    assert "gemini-3-flash-preview" in model_ids
    assert "gemini-2.5-pro" in model_ids

    prov_resp = client.post(
        "/api/config/provider",
        json={
            "llm_provider": "ollama",
            "model": "qwen3.5:4b",
            "tts_provider": "mock",
            "persist_env": False,
        },
    )
    assert prov_resp.status_code == 200
    pdata = prov_resp.json()
    assert pdata["status"] == "ok"
    assert pdata["providers"]["llm"] == "ollama"
    assert pdata["providers"]["model"] == "qwen3.5:4b"


def test_standings_leaders_voices_profile_and_chapters(client: TestClient) -> None:
    st_resp = client.get("/api/standings")
    assert st_resp.status_code == 200
    sdata = st_resp.json()
    assert len(sdata["east"]) >= 5
    assert len(sdata["west"]) >= 5
    assert sdata["east"][0]["logo"].startswith("https://a.espncdn.com/")
    assert sdata["east"][0]["playoff_zone"] in ("PLAYOFFS", "PLAY_IN", "LOTTERY")
    for conf_key in ("east", "west"):
        for team_row in sdata[conf_key]:
            form = team_row["recent_form"]
            assert isinstance(form, list)
            assert len(form) == 5
            assert all(item in ("W", "L") for item in form)

    ld_resp = client.get("/api/leaders?category=puntos&top_k=5")
    assert ld_resp.status_code == 200
    ldata = ld_resp.json()
    assert ldata["category"] == "points"
    assert len(ldata["leaders"]) == 5
    assert ldata["leaders"][0]["team_logo"].startswith("https://a.espncdn.com/")

    v_resp = client.get("/api/config/voices")
    assert v_resp.status_code == 200
    voices = v_resp.json()["voices"]
    assert any(v["provider"] == "gemini" and v["id"] == "Charon" for v in voices)
    assert any(v["provider"] == "edge" and "Multilingual" in v["id"] for v in voices)

    p_resp = client.post(
        "/api/profile",
        json={
            "favorite_teams": ["LAL", "BOS"],
            "watchlist_players": ["Luka Doncic", "Victor Wembanyama"],
            "briefing_tone": "analytic",
            "language": "es",
        },
    )
    assert p_resp.status_code == 200
    pdata = p_resp.json()
    assert pdata["favorite_teams"] == ["LAL", "BOS"]
    assert pdata["briefing_tone"] == "analytic"
    assert "Luka Doncic" in pdata["watchlist_players"]

    b_resp = client.get("/api/briefing?language=es&tone=analytic&with_audio=false")
    assert b_resp.status_code == 200
    chapters = b_resp.json()["briefing"]["chapters"]
    assert [c["chapter_id"] for c in chapters] == [
        "favorites",
        "top_game",
        "watchlist",
        "around_league",
    ]

    ch_resp = client.post(
        "/api/briefing/chapter",
        json={"chapter_id": "watchlist", "language": "es", "tone": "analytic", "with_audio": True},
    )
    assert ch_resp.status_code == 200
    ch_data = ch_resp.json()
    assert ch_data["chapter"]["chapter_id"] == "watchlist"
    assert ch_data["audio_b64"] is not None


def test_briefing_fresh_and_cached_hit(client: TestClient) -> None:
    # First request: cache miss (fresh) with audio synthesized
    r1 = client.get("/api/briefing?date=&language=&with_audio=true&refresh=false")
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["cached"] is False
    assert d1["load_ms"] >= 0.0
    assert d1["briefing"]["briefing_date"] == FLAGSHIP_DATE
    assert d1["briefing"]["language"] == "es"
    assert len(d1["briefing"]["storylines"]) >= 3
    assert len(d1["briefing"]["sentences"]) >= 1
    assert d1["briefing"]["grounding"]["passed"] is True
    assert d1["audio_b64"] is not None
    assert d1["audio_mime"] == "audio/wav"
    assert base64.b64decode(d1["audio_b64"]).startswith(b"RIFF")

    # Second identical request: fast cache hit
    r2 = client.get("/api/briefing?date=&language=es&with_audio=true&refresh=false")
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["cached"] is True
    assert d2["briefing"]["script"] == d1["briefing"]["script"]
    assert d2["audio_b64"] == d1["audio_b64"]

    # Forced refresh bypasses cache
    r3 = client.get("/api/briefing?language=en&with_audio=false&refresh=true")
    assert r3.status_code == 200
    d3 = r3.json()
    assert d3["cached"] is False
    assert d3["briefing"]["language"] == "en"
    assert d3["audio_b64"] is None
    assert d3["audio_mime"] is None


def test_chat_grounded_and_multi_turn_coreference(client: TestClient) -> None:
    # Turn 1: Grounded Jokic query
    r1 = client.post(
        "/api/chat",
        json={
            "message": "¿Cómo jugó Jokic anoche?",
            "session_id": "chat-multi",
            "language": "es",
            "with_audio": False,
        },
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["session_id"] == "chat-multi"
    assert "31" in d1["answer"]
    assert d1["abstained"] is False
    assert d1["trace"]["grounding"]["passed"] is True
    assert "Nikola Jokic" in d1["trace"]["resolved_entities"]["players"]
    assert len(d1["citations"]) >= 1

    # Turn 2: Pronoun coreference follow-up in the same session
    r2 = client.post(
        "/api/chat",
        json={
            "message": "¿Y cuántos triples anotó él en sus últimos 5 partidos?",
            "session_id": "chat-multi",
            "language": "es",
            "with_audio": False,
        },
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["session_id"] == "chat-multi"
    assert d2["trace"]["resolved_entities"]["used_coreference"] is True
    assert "Nikola Jokic" in d2["trace"]["resolved_entities"]["players"]
    assert d2["trace"]["grounding"]["passed"] is True


def test_voice_turn_multipart_upload(client: TestClient) -> None:
    mock_audio = b"MOCK_TEXT:\xc2\xbfC\xc3\xb3mo jug\xc3\xb3 Jayson Tatum anoche?"
    resp = client.post(
        "/api/voice/turn",
        files={"audio": ("query.wav", mock_audio, "audio/wav")},
        data={
            "session_id": "voice-http-1",
            "language": "es",
            "with_audio": "true",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["session_id"] == "voice-http-1"
    assert "Tatum" in data["answer"] or "38" in data["answer"]
    assert data["audio_b64"] is not None
    assert data["audio_mime"] == "audio/wav"
    assert base64.b64decode(data["audio_b64"]).startswith(b"RIFF")
    assert data["trace"]["grounding"]["passed"] is True


def test_traces_endpoint_after_turns(client: TestClient) -> None:
    client.post(
        "/api/chat",
        json={"message": "¿Qué pasó anoche en la NBA?", "session_id": "trace-s1"},
    )
    client.post(
        "/api/chat",
        json={"message": "¿Por qué no jugó Embiid?", "session_id": "trace-s1"},
    )

    resp = client.get("/api/traces?limit=25")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["traces"]) == 2
    assert data["summary"]["trace_count"] == 2.0
    assert "p50_ttfa_ms" in data["summary"]
    assert "p95_ttfa_ms" in data["summary"]
    assert data["summary"]["grounding_pass_rate"] == 1.0


def test_config_favorites_and_language_update(client: TestClient) -> None:
    resp = client.post(
        "/api/config/favorites",
        json={"favorite_teams": ["okc", "dal", "OKC", "  sas "], "language": "en"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["favorite_teams"] == ["OKC", "DAL", "SAS"]
    assert data["language"] == "en"

    # Confirm /health reflects updated configuration
    health = client.get("/health").json()
    assert health["favorite_teams"] == ["OKC", "DAL", "SAS"]
    assert health["language"] == "en"


def test_sync_snapshot_endpoint(client: TestClient) -> None:
    resp = client.post("/api/sync", json={"date": None, "source": "snapshot"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["latest_date"] == FLAGSHIP_DATE
    assert data["counts"]["flagship_games"] == 5

    # Warehouse & agent remain queryable after reload
    chat = client.post(
        "/api/chat",
        json={"message": "What happened last night?", "language": "en"},
    )
    assert chat.status_code == 200
    assert chat.json()["trace"]["grounding"]["passed"] is True


def test_sync_live_endpoint_and_recent_form_padding(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    def fake_sync_nba_data(
        *,
        db_path: Path,
        corpus_path: Path,
        dates: list[str] | None = None,
        **_kwargs: Any,
    ) -> dict[str, int]:
        captured["db_path"] = db_path
        captured["corpus_path"] = corpus_path
        captured["dates"] = dates
        return {"games": 3, "player_box_scores": 60}

    monkeypatch.setattr(server_module, "sync_nba_data", fake_sync_nba_data)

    resp = client.post("/api/sync/live")
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["status"] == "ok"
    assert len(payload["date"]) == 10
    assert captured["dates"] == [payload["date"]]
    assert payload["counts"] == {"games": 3, "player_box_scores": 60}

    # Verify pad_recent_form preserves actual games and respects streak / last_10
    assert pad_recent_form(["W", "L", "W", "W", "L"], streak="L1", last_10="6-4") == [
        "W",
        "L",
        "W",
        "W",
        "L",
    ]
    padded = pad_recent_form(["W"], streak="W3", last_10="7-3")
    assert len(padded) == 5
    assert padded[-3:] == ["W", "W", "W"]
    assert padded[-4] == "L"


def test_pwa_manifest_mime_and_assets(client: TestClient) -> None:
    guessed_mime, _ = mimetypes.guess_type("manifest.webmanifest")
    assert guessed_mime == "application/manifest+json"

    web_dir = PROJECT_ROOT / "web"
    if (web_dir / "manifest.webmanifest").is_file():
        m_resp = client.get("/manifest.webmanifest")
        assert m_resp.status_code == 200
        assert "application/manifest+json" in m_resp.headers.get("content-type", "")

    if (web_dir / "sw.js").is_file():
        sw_resp = client.get("/sw.js")
        assert sw_resp.status_code == 200


def test_evals_latest_missing_and_present(test_settings: Settings, tmp_path: Path) -> None:
    app = create_app(test_settings)
    eval_file = tmp_path / "eval_summary.json"
    app.state.eval_summary_path = eval_file

    with TestClient(app) as tc:
        # Missing artifact -> graceful unavailable payload
        r_missing = tc.get("/api/evals/latest")
        assert r_missing.status_code == 200
        assert r_missing.json() == {
            "available": False,
            "variants": [],
            "generated_at_utc": None,
        }

        # Present artifact -> returned cleanly with available=True
        sample_report = {
            "generated_at_utc": "2026-12-25T18:00:00Z",
            "variants": [
                {
                    "variant_name": "full_system",
                    "total_cases": 15,
                    "tool_selection_accuracy": 0.95,
                }
            ],
        }
        eval_file.write_text(json.dumps(sample_report), encoding="utf-8")

        r_present = tc.get("/api/evals/latest")
        assert r_present.status_code == 200
        payload = r_present.json()
        assert payload["available"] is True
        assert payload["generated_at_utc"] == "2026-12-25T18:00:00Z"
        assert len(payload["variants"]) == 1
        assert payload["variants"][0]["variant_name"] == "full_system"


# ---------------------------------------------------------------------------
# WebSocket Streaming Endpoint Tests (WS /ws/voice/{session_id})
# ---------------------------------------------------------------------------


def test_ws_text_turn_streaming_events(client: TestClient) -> None:
    with client.websocket_connect("/ws/voice/ws-text-1") as ws:
        ws.send_json(
            {
                "type": "text_turn",
                "text": "¿Cómo jugó Jokic anoche?",
                "language": "es",
                "with_audio": True,
            }
        )
        events = _receive_until(
            ws,
            lambda e: e.get("type") == "status"
            and e.get("stage") == "idle"
            and e.get("detail") == "turn_complete",
        )

    event_types = [e["type"] for e in events]
    assert "status" in event_types
    assert "tool_call" in event_types
    assert "sentence" in event_types
    assert "turn_complete" in event_types

    sentence_events = [e for e in events if e["type"] == "sentence"]
    assert len(sentence_events) >= 1
    assert sentence_events[0]["index"] == 0
    assert sentence_events[0]["audio_b64"] is not None
    assert sentence_events[0]["audio_mime"] == "audio/wav"
    assert sentence_events[0]["ttfa_ms"] is not None

    complete_event = next(e for e in events if e["type"] == "turn_complete")
    resp = complete_event["response"]
    assert resp["session_id"] == "ws-text-1"
    assert "31" in resp["answer"]
    assert resp["trace"]["grounding"]["passed"] is True


def test_ws_audio_turn_transcript_and_turn_complete(client: TestClient) -> None:
    raw_audio = b"MOCK_TEXT:\xc2\xbfQu\xc3\xa9 pas\xc3\xb3 anoche en la NBA?"
    audio_b64 = base64.b64encode(raw_audio).decode("ascii")

    with client.websocket_connect("/ws/voice/ws-audio-1") as ws:
        ws.send_json(
            {
                "type": "audio_turn",
                "audio_b64": audio_b64,
                "mime_type": "audio/webm",
                "language": "es",
                "with_audio": True,
            }
        )
        events = _receive_until(
            ws,
            lambda e: e.get("type") == "status"
            and e.get("stage") == "idle"
            and e.get("detail") == "turn_complete",
        )

    transcript_evt = next((e for e in events if e["type"] == "transcript"), None)
    assert transcript_evt is not None
    assert "NBA" in transcript_evt["text"]
    assert isinstance(transcript_evt["stt_ms"], (int, float))
    assert len(transcript_evt["roster_prompt_used"]) > 0

    complete_evt = next((e for e in events if e["type"] == "turn_complete"), None)
    assert complete_evt is not None
    assert complete_evt["response"]["trace"]["grounding"]["passed"] is True


def test_ws_barge_in_cancels_inflight_and_truncates_memory(test_settings: Settings) -> None:
    app = create_app(test_settings)
    agent = app.state.agent

    # Wrap agent.stream_turn with a controlled multi-sentence async stream so barge_in
    # genuinely interrupts an in-flight streaming task via cancel_event!
    release_second_sentence = asyncio.Event()
    cancel_observed = asyncio.Event()

    async def slow_stream_turn(
        user_text: str,
        *,
        session_id: str = "default",
        language: str | None = None,
        with_audio: bool = False,
        stt_ms: float = 0.0,
        vad_ms: float = 0.0,
        cancel_event: asyncio.Event | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        session = agent.get_session(session_id)
        session.messages.append({"role": "user", "content": user_text})
        s1 = "Boston Celtics venció a los Knicks 124 a 121 en prórroga."
        s2 = "Jayson Tatum anotó 38 puntos con 9 rebotes."
        s3 = "Derrick White selló el partido en los minutos finales."
        session.active_turn_sentences = [s1, s2, s3]
        session.messages.append({"role": "assistant", "content": f"{s1} {s2} {s3}"})

        yield {
            "type": "sentence",
            "index": 0,
            "text": s1,
            "audio_b64": None,
            "audio_mime": None,
            "ttfa_ms": 12.5,
        }

        # Wait until either barge_in sets cancel_event or timeout
        try:
            await asyncio.wait_for(release_second_sentence.wait(), timeout=5.0)
        except asyncio.CancelledError:
            if cancel_event is not None and cancel_event.is_set():
                cancel_observed.set()
            raise

        if cancel_event is not None and cancel_event.is_set():
            cancel_observed.set()
            yield {"type": "interrupted", "spoken_sentences_completed": 1}
            return

        yield {
            "type": "sentence",
            "index": 1,
            "text": s2,
            "audio_b64": None,
            "audio_mime": None,
            "ttfa_ms": None,
        }

    agent.stream_turn = slow_stream_turn  # type: ignore[method-assign]

    with TestClient(app) as tc, tc.websocket_connect("/ws/voice/ws-barge-1") as ws:
        ws.send_json(
            {
                "type": "text_turn",
                "text": "Cuéntame todo sobre Boston Celtics vs Knicks",
                "language": "es",
                "with_audio": False,
            }
        )

        # Wait until the first sentence arrives while sentence 2 is still in-flight
        first_events = _receive_until(ws, lambda e: e.get("type") == "sentence")
        assert any(e["type"] == "sentence" and e["index"] == 0 for e in first_events)

        # Trigger real barge-in mid-flight!
        ws.send_json({"type": "barge_in", "spoken_sentences_completed": 1})

        barge_events = _receive_until(
            ws,
            lambda e: e.get("type") == "status" and e.get("stage") == "idle",
        )

    assert cancel_observed.is_set()
    interrupted_evt = next((e for e in barge_events if e["type"] == "interrupted"), None)
    assert interrupted_evt is not None
    assert interrupted_evt["kept_sentences"] == 1
    assert "Boston Celtics" in interrupted_evt["truncated_text"]
    assert "[interrupted]" in interrupted_evt["truncated_text"]
    assert "Derrick White" not in interrupted_evt["truncated_text"]

    # Verify session memory itself was truncated
    session = agent.get_session("ws-barge-1")
    last_assistant = [m for m in session.messages if m["role"] == "assistant"][-1]
    assert last_assistant["content"] == interrupted_evt["truncated_text"]


def test_ws_briefing_streaming(client: TestClient) -> None:
    with client.websocket_connect("/ws/voice/ws-briefing-1") as ws:
        ws.send_json(
            {
                "type": "briefing",
                "language": "es",
                "with_audio": True,
            }
        )
        events = _receive_until(
            ws,
            lambda e: e.get("type") == "status"
            and e.get("stage") == "idle"
            and e.get("detail") == "briefing_complete",
        )

    sentence_events = [e for e in events if e["type"] == "sentence"]
    assert len(sentence_events) >= 2
    assert [e["index"] for e in sentence_events] == list(range(len(sentence_events)))
    assert sentence_events[0]["audio_b64"] is not None
    assert sentence_events[0]["audio_mime"] == "audio/wav"
    assert sentence_events[0]["ttfa_ms"] is not None

    last_evt = events[-1]
    assert last_evt == {
        "type": "status",
        "stage": "idle",
        "detail": "briefing_complete",
    }
