"""Streaming Conversational NBA Voice Agent with sentence-level TTS, grounding, and barge-in."""

from __future__ import annotations

import asyncio
import base64
import io
import re
import time
import uuid
import wave
from collections.abc import AsyncIterator
from typing import Any, Literal

from pydantic import BaseModel, Field

from nba_voice_agent.config import Settings
from nba_voice_agent.entities import NBAEntityResolver
from nba_voice_agent.providers.llm import LLMProvider, create_llm_provider
from nba_voice_agent.providers.stt import STTProvider, create_stt_provider
from nba_voice_agent.providers.tts import TTSProvider, create_tts_provider
from nba_voice_agent.retrieval import HybridRetriever
from nba_voice_agent.schemas import (
    GroundingCheckResult,
    LatencyBreakdown,
    ResolvedEntities,
    ToolCallRecord,
    TurnResponse,
    TurnTrace,
)
from nba_voice_agent.telemetry import TelemetryStore, compute_unit_economics
from nba_voice_agent.tools import NBAToolbox
from nba_voice_agent.verifier import sanitize_for_voice, split_into_sentences, verify_grounding
from nba_voice_agent.warehouse import NBAWarehouse

SYSTEM_PROMPT_ES = (
    "Eres un analista NBA en directo para radio matinal por voz. "
    "Responde en español hablado natural, conciso (máximo 85 palabras), sin markdown, "
    "sin listas ni tablas. Usa exclusivamente números y hechos verificados de las herramientas. "
    "Si una consulta trata sobre jugadores retirados, partidos futuros, pronósticos o temas "
    "fuera de la NBA, abstente honestamente sin inventar estadísticas."
)

SYSTEM_PROMPT_EN = (
    "You are a live NBA morning radio voice analyst. "
    "Respond in crisp, natural spoken English (at most 85 words), with zero markdown, "
    "bullets, or tables. Use strictly verified numbers and facts from tool outputs. "
    "If asked about retired players, future predictions, betting, or non-NBA topics, "
    "abstain honestly without fabricating statistics."
)

_ABSTENTION_MARKERS: tuple[str, ...] = (
    "no tengo datos",
    "no encontré datos",
    "no encontre datos",
    "solo cubro",
    "solo informo",
    "no puedo dar",
    "no puedo responder",
    "no puedo hacer pronósticos",
    "no puedo hacer pronosticos",
    "prefiero no inventar",
    "i do not have",
    "i don't have",
    "i did not find",
    "i didn't find",
    "i only cover",
    "i only report",
    "cannot predict",
    "cannot answer",
    "cannot give",
    "will not invent",
    "will not fabricate",
)

_SPANISH_QUERY_RE = re.compile(
    r"[áéíóúñ¿¡]|\b(?:qué|que|cómo|como|cuántos|cuantos|anoche|partido|partidos|"
    r"resumen|triples|rebotes|asistencias|puntos|clasificación|clasificacion|lesión|lesion|"
    r"último|ultimo|cuarto|quién|quien|compara|ganó|gano|perdió|perdio)\b",
    re.IGNORECASE,
)
_ENGLISH_QUERY_RE = re.compile(
    r"\b(?:what|how|who|why|last\s+night|game|games|points|rebounds|assists|"
    r"threes|standings|injury|injuries|compare|quarter|clutch|recap|score|won|lost)\b",
    re.IGNORECASE,
)


class SessionState(BaseModel):
    """Conversational memory and entity coreference state for a single voice session."""

    session_id: str
    messages: list[dict[str, str]] = Field(default_factory=list)
    last_teams: list[str] = Field(default_factory=list)
    last_players: list[str] = Field(default_factory=list)
    last_game_date: str | None = None
    active_turn_sentences: list[str] = Field(default_factory=list)


class StreamEvent(BaseModel):
    """Typed schema for streaming turn events emitted by NBAVoiceAgent.stream_turn."""

    type: Literal["tool_call", "sentence", "interrupted", "turn_complete"]
    record: ToolCallRecord | None = None
    index: int | None = None
    text: str | None = None
    audio_b64: str | None = None
    audio_mime: str | None = None
    ttfa_ms: float | None = None
    spoken_sentences_completed: int | None = None
    response: TurnResponse | None = None


def _estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, int(len(text.split()) * 1.35))


def _merge_audio_buffers(buffers: list[bytes], mime_type: str | None) -> bytes:
    """Merge sentence audio buffers cleanly (proper RIFF/WAVE PCM merge for WAV, concat for MP3)."""
    valid = [b for b in buffers if b]
    if not valid:
        return b""
    if len(valid) == 1:
        return valid[0]

    if mime_type == "audio/wav":
        frames: list[bytes] = []
        params: tuple[int, int, int] | None = None
        for buf in valid:
            try:
                with wave.open(io.BytesIO(buf), "rb") as wf:
                    cur_params = (wf.getnchannels(), wf.getsampwidth(), wf.getframerate())
                    if params is None:
                        params = cur_params
                    if cur_params == params:
                        frames.append(wf.readframes(wf.getnframes()))
            except wave.Error:
                continue
        if params and frames:
            out = io.BytesIO()
            with wave.open(out, "wb") as out_wf:
                out_wf.setnchannels(params[0])
                out_wf.setsampwidth(params[1])
                out_wf.setframerate(params[2])
                out_wf.writeframes(b"".join(frames))
            return out.getvalue()

    return b"".join(valid)


def _extract_citations(tool_records: list[ToolCallRecord]) -> list[str]:
    citations: list[str] = []
    seen: set[str] = set()

    def _add(cite: str) -> None:
        if cite and cite not in seen:
            seen.add(cite)
            citations.append(cite)

    for rec in tool_records:
        if not rec.success:
            continue
        out = rec.output
        if rec.tool_name in ("get_game_box_score", "get_clutch_play_by_play"):
            game = out.get("game")
            if isinstance(game, dict) and game.get("game_id"):
                _add(f"duckdb:game:{game['game_id']}")
        elif rec.tool_name == "get_player_recent_form":
            if out.get("found") and out.get("player_name"):
                _add(f"duckdb:player:{out['player_name']}")
        elif rec.tool_name == "compare_players":
            if out.get("found"):
                for side in ("player_a", "player_b"):
                    p = out.get(side)
                    if isinstance(p, dict) and p.get("player_name"):
                        _add(f"duckdb:player:{p['player_name']}")
        elif rec.tool_name == "get_team_analytics":
            if out.get("found") and out.get("team"):
                _add(f"duckdb:team:{out['team']}")
        elif rec.tool_name in ("get_nightly_slate", "rank_storylines"):
            if rec.row_count > 0:
                date_label = out.get("game_date") or "latest"
                _add(f"duckdb:slate:{date_label}")
        elif rec.tool_name == "get_standings":
            if rec.row_count > 0:
                _add(f"duckdb:standings:{out.get('conference', 'All')}")
        elif rec.tool_name == "search_nba_context":
            for hit in out.get("hits") or []:
                if isinstance(hit, dict) and hit.get("doc_id"):
                    _add(f"rag:{hit['doc_id']}")

    return citations


def _detect_abstention(
    answer: str, tool_records: list[ToolCallRecord], direct_text: str | None
) -> bool:
    low = answer.lower()
    if any(marker in low for marker in _ABSTENTION_MARKERS):
        return True
    if direct_text is not None and not tool_records:
        # Non-tool direct reply is an abstention unless it's a hallucinated numeric estimate
        if not re.search(r"\d+", answer):
            return True
    if tool_records and all((not r.success or r.row_count == 0) for r in tool_records):
        return True
    return False


class NBAVoiceAgent:
    """Real-time streaming conversational NBA voice agent with full latency & grounding telemetry."""

    def __init__(
        self,
        settings: Settings,
        warehouse: NBAWarehouse,
        retriever: HybridRetriever,
        llm_provider: LLMProvider | None = None,
        stt_provider: STTProvider | None = None,
        tts_provider: TTSProvider | None = None,
        telemetry: TelemetryStore | None = None,
        *,
        enable_entity_resolver: bool = True,
        enable_rag: bool = True,
        enable_verifier: bool = True,
        rag_mode: Literal["hybrid", "bm25", "dense"] = "hybrid",
    ) -> None:
        self.settings = settings
        self.warehouse = warehouse
        self.retriever = retriever
        self.llm_provider: LLMProvider = llm_provider or create_llm_provider(settings)
        self.stt_provider: STTProvider = stt_provider or create_stt_provider(settings)
        self.tts_provider: TTSProvider = tts_provider or create_tts_provider(settings)
        self.telemetry: TelemetryStore | None = (
            telemetry if telemetry is not None else TelemetryStore(settings.trace_path)
        )

        # Ablation switches
        self.enable_entity_resolver = enable_entity_resolver
        self.enable_rag = enable_rag
        self.enable_verifier = enable_verifier
        self.rag_mode: Literal["hybrid", "bm25", "dense"] = rag_mode

        self.toolbox = NBAToolbox(
            warehouse=warehouse,
            retriever=retriever,
            default_rag_mode=rag_mode,
        )
        known_players = warehouse.get_active_roster_names()
        self.entity_resolver = NBAEntityResolver(known_players=known_players)
        self.sessions: dict[str, SessionState] = {}

    def get_session(self, session_id: str = "default") -> SessionState:
        """Retrieve or create a SessionState for the given session_id."""
        if session_id not in self.sessions:
            self.sessions[session_id] = SessionState(session_id=session_id)
        return self.sessions[session_id]

    def reset_session(self, session_id: str = "default") -> None:
        """Clear conversational memory and entity history for a session."""
        self.sessions.pop(session_id, None)

    def handle_barge_in(self, session_id: str, spoken_sentences_completed: int) -> str:
        """Truncate the last assistant message to only what the user actually heard."""
        session = self.get_session(session_id)
        completed = max(0, int(spoken_sentences_completed))

        sentences = list(session.active_turn_sentences)
        if not sentences:
            for msg in reversed(session.messages):
                if msg.get("role") == "assistant":
                    sentences = split_into_sentences(msg.get("content", ""))
                    break

        kept = sentences[:completed]
        truncated = f"{' '.join(kept)} [interrupted]".strip() if kept else "[interrupted]"

        updated = False
        for idx in range(len(session.messages) - 1, -1, -1):
            if session.messages[idx].get("role") == "assistant":
                session.messages[idx]["content"] = truncated
                updated = True
                break
        if not updated:
            session.messages.append({"role": "assistant", "content": truncated})

        session.active_turn_sentences = kept
        return truncated

    def _resolve_language(
        self, user_text: str, explicit_language: Literal["es", "en"] | None
    ) -> Literal["es", "en"]:
        if explicit_language in ("es", "en"):
            return explicit_language
        es_hits = len(_SPANISH_QUERY_RE.findall(user_text))
        en_hits = len(_ENGLISH_QUERY_RE.findall(user_text))
        if es_hits > en_hits:
            return "es"
        if en_hits > es_hits:
            return "en"
        return self.settings.language

    def _build_messages(
        self, session: SessionState, user_text: str, language: Literal["es", "en"]
    ) -> list[dict[str, str]]:
        sys_prompt = SYSTEM_PROMPT_ES if language == "es" else SYSTEM_PROMPT_EN
        messages: list[dict[str, str]] = [{"role": "system", "content": sys_prompt}]
        messages.extend(session.messages[-10:])
        messages.append({"role": "user", "content": user_text})
        return messages

    def _update_session_entities(
        self,
        session: SessionState,
        resolved: ResolvedEntities,
        tool_records: list[ToolCallRecord],
    ) -> None:
        new_teams: list[str] = list(resolved.teams)
        new_players: list[str] = list(resolved.players)
        new_date: str | None = (
            resolved.date_ref
            if resolved.date_ref and re.match(r"^\d{4}-\d{2}-\d{2}$", resolved.date_ref)
            else None
        )

        for rec in tool_records:
            if not rec.success or rec.row_count == 0:
                continue
            out = rec.output
            if rec.tool_name == "get_player_recent_form" and out.get("found"):
                p_name = out.get("player_name")
                if p_name and p_name not in new_players:
                    new_players.append(str(p_name))
                p_team = out.get("team")
                if p_team and not new_teams:
                    new_teams.append(str(p_team))
                latest = out.get("latest_game")
                if isinstance(latest, dict) and latest.get("game_date") and not new_date:
                    new_date = str(latest["game_date"])
            elif rec.tool_name == "compare_players" and out.get("found"):
                for side in ("player_a", "player_b"):
                    p = out.get(side)
                    if isinstance(p, dict) and p.get("player_name"):
                        if str(p["player_name"]) not in new_players:
                            new_players.append(str(p["player_name"]))
            elif rec.tool_name == "get_team_analytics" and out.get("found"):
                t_code = out.get("team")
                if t_code and t_code not in new_teams:
                    new_teams.append(str(t_code))
            elif rec.tool_name in ("get_game_box_score", "get_clutch_play_by_play") and out.get("found"):
                game = out.get("game")
                if isinstance(game, dict):
                    if game.get("game_date") and not new_date:
                        new_date = str(game["game_date"])
                    if not new_teams:
                        for key in ("home_team", "away_team"):
                            if game.get(key):
                                new_teams.append(str(game[key]))
                if rec.tool_name == "get_game_box_score" and not new_players:
                    players = out.get("players") or []
                    if isinstance(players, list) and players and isinstance(players[0], dict):
                        leader = players[0].get("player_name")
                        if leader:
                            new_players.append(str(leader))
            elif rec.tool_name in ("get_nightly_slate", "rank_storylines"):
                if out.get("game_date") and not new_date:
                    new_date = str(out["game_date"])

        if new_teams:
            session.last_teams = new_teams[:3]
        if new_players:
            session.last_players = new_players[:3]
        if new_date:
            session.last_game_date = new_date

    async def stream_turn(
        self,
        user_text: str,
        *,
        session_id: str = "default",
        language: Literal["es", "en"] | None = None,
        with_audio: bool = False,
        stt_ms: float = 0.0,
        vad_ms: float = 0.0,
        cancel_event: asyncio.Event | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        """Execute a full streaming voice turn with sentence-level TTS and latency telemetry."""
        t_turn_start = time.perf_counter()
        turn_id = uuid.uuid4().hex[:12]
        lang = self._resolve_language(user_text, language)
        session = self.get_session(session_id)
        session.active_turn_sentences = []

        # 1. Deterministic NBA Entity Resolution (with optional ablation switch)
        t_er0 = time.perf_counter()
        resolved = self.entity_resolver.resolve(
            user_text,
            last_teams=session.last_teams,
            last_players=session.last_players,
            enabled=self.enable_entity_resolver,
        )
        entity_resolve_ms = (time.perf_counter() - t_er0) * 1000.0

        messages = self._build_messages(session, user_text, lang)
        tools_schema = self.toolbox.get_openai_tool_schemas(include_rag=self.enable_rag)

        # 2. Plan & execute NBA analytics / RAG tools
        plan = await self.llm_provider.plan_tools(
            messages,
            tools_schema,
            resolved_entities=resolved,
        )
        prompt_tokens = plan.prompt_tokens
        completion_tokens = plan.completion_tokens

        tool_records: list[ToolCallRecord] = []
        tools_ms = 0.0
        for planned_call in plan.tool_calls[: self.settings.max_tool_steps]:
            if not self.enable_rag and planned_call.name == "search_nba_context":
                continue

            call_args = dict(planned_call.arguments)
            if planned_call.name == "search_nba_context":
                call_args["mode"] = self.rag_mode
            elif planned_call.name == "rank_storylines" and "favorite_teams" not in call_args:
                call_args["favorite_teams"] = list(self.settings.favorite_teams)

            rec = self.toolbox.execute(planned_call.name, call_args)
            tools_ms += rec.duration_ms
            tool_records.append(rec)
            yield {"type": "tool_call", "record": rec}

        # 3 & 4. Stream LLM tokens -> sentence buffer -> voice sanitize -> immediate TTS
        tts_voice = self.settings.tts_voice_es if lang == "es" else self.settings.tts_voice_en
        spoken_sentences: list[str] = []
        audio_buffers: list[bytes] = []
        audio_mime: str | None = None
        interrupted_at: int | None = None

        llm_ttft_ms = plan.ttft_ms
        llm_total_ms = plan.total_ms
        tts_first_chunk_ms = 0.0
        ttfa_ms = 0.0

        async def _emit_sentence(raw_sentence: str) -> dict[str, Any] | None:
            nonlocal tts_first_chunk_ms, ttfa_ms, audio_mime
            cleaned = sanitize_for_voice(raw_sentence, language=lang)
            if not cleaned:
                return None

            idx = len(spoken_sentences)
            sent_audio_parts: list[bytes] = []
            sent_mime: str | None = None

            if with_audio:
                first_for_turn = idx == 0
                async for chunk in self.tts_provider.synthesize_stream(
                    cleaned,
                    voice=tts_voice,
                    sentence_index=idx,
                ):
                    sent_audio_parts.append(chunk.audio_bytes)
                    sent_mime = chunk.mime_type
                    audio_mime = chunk.mime_type
                    if first_for_turn and (chunk.is_first_chunk or tts_first_chunk_ms == 0.0):
                        tts_first_chunk_ms = chunk.latency_ms
                        ttfa_ms = (
                            vad_ms
                            + stt_ms
                            + entity_resolve_ms
                            + tools_ms
                            + llm_ttft_ms
                            + tts_first_chunk_ms
                        )
                        first_for_turn = False
            elif idx == 0:
                ttfa_ms = vad_ms + stt_ms + entity_resolve_ms + tools_ms + llm_ttft_ms

            sent_audio = b"".join(sent_audio_parts)
            if sent_audio:
                audio_buffers.append(sent_audio)

            spoken_sentences.append(cleaned)
            session.active_turn_sentences.append(cleaned)

            return {
                "type": "sentence",
                "index": idx,
                "text": cleaned,
                "audio_b64": (
                    base64.b64encode(sent_audio).decode("ascii") if sent_audio else None
                ),
                "audio_mime": sent_mime,
                "ttfa_ms": round(ttfa_ms, 2) if idx == 0 else None,
            }

        if plan.direct_text is not None and not tool_records:
            for raw_sent in split_into_sentences(plan.direct_text):
                if cancel_event is not None and cancel_event.is_set():
                    interrupted_at = len(spoken_sentences)
                    yield {
                        "type": "interrupted",
                        "spoken_sentences_completed": interrupted_at,
                    }
                    break
                event = await _emit_sentence(raw_sent)
                if event is not None:
                    yield event
        else:
            t_stream0 = time.perf_counter()
            got_first_delta = False
            buffer = ""
            raw_stream_text_parts: list[str] = []

            async for delta in self.llm_provider.stream_response(
                messages,
                tool_records,
                language=lang,
                resolved_entities=resolved,
            ):
                if not delta:
                    continue
                if not got_first_delta:
                    first_delta_ms = (time.perf_counter() - t_stream0) * 1000.0
                    llm_ttft_ms = plan.total_ms + first_delta_ms
                    got_first_delta = True

                raw_stream_text_parts.append(delta)
                buffer += delta

                parts = split_into_sentences(buffer)
                if len(parts) >= 2:
                    trailing_ws = " " if buffer[-1].isspace() else ""
                    for completed_sent in parts[:-1]:
                        if cancel_event is not None and cancel_event.is_set():
                            interrupted_at = len(spoken_sentences)
                            break
                        event = await _emit_sentence(completed_sent)
                        if event is not None:
                            yield event
                    buffer = parts[-1] + trailing_ws
                    if interrupted_at is not None:
                        yield {
                            "type": "interrupted",
                            "spoken_sentences_completed": interrupted_at,
                        }
                        break

            stream_elapsed_ms = (time.perf_counter() - t_stream0) * 1000.0
            llm_total_ms = plan.total_ms + stream_elapsed_ms
            if not got_first_delta:
                llm_ttft_ms = llm_total_ms

            completion_tokens += _estimate_tokens("".join(raw_stream_text_parts))

            if interrupted_at is None and buffer.strip():
                for tail_sent in split_into_sentences(buffer):
                    if cancel_event is not None and cancel_event.is_set():
                        interrupted_at = len(spoken_sentences)
                        yield {
                            "type": "interrupted",
                            "spoken_sentences_completed": interrupted_at,
                        }
                        break
                    event = await _emit_sentence(tail_sent)
                    if event is not None:
                        yield event

        answer = " ".join(spoken_sentences).strip()
        if ttfa_ms == 0.0:
            ttfa_ms = vad_ms + stt_ms + entity_resolve_ms + tools_ms + llm_ttft_ms

        # 5. Numeric Grounding Verification & Voice Style Audit
        if self.enable_verifier:
            t_ver0 = time.perf_counter()
            grounding = verify_grounding(answer, tool_records)
            verifier_ms = (time.perf_counter() - t_ver0) * 1000.0
        else:
            grounding = GroundingCheckResult(
                passed=True,
                summary="Grounding verifier disabled (ablation mode).",
            )
            verifier_ms = 0.0

        abstained = _detect_abstention(answer, tool_records, plan.direct_text)
        citations = _extract_citations(tool_records)

        # Unit economics ($0 actual vs projected enterprise stack per 1k turns)
        economics = compute_unit_economics(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            tts_characters=len(answer),
            llm_provider=self.llm_provider.name,
            tts_provider=self.tts_provider.name,
        )

        # Update session conversational memory & coreference entities
        session.messages.append({"role": "user", "content": user_text})
        stored_assistant = (
            f"{answer} [interrupted]".strip() if interrupted_at is not None else answer
        )
        session.messages.append({"role": "assistant", "content": stored_assistant})
        self._update_session_entities(session, resolved, tool_records)

        total_ms = (time.perf_counter() - t_turn_start) * 1000.0 + vad_ms + stt_ms
        latency = LatencyBreakdown(
            vad_ms=round(vad_ms, 2),
            stt_ms=round(stt_ms, 2),
            entity_resolve_ms=round(entity_resolve_ms, 2),
            tools_ms=round(tools_ms, 2),
            llm_ttft_ms=round(llm_ttft_ms, 2),
            llm_total_ms=round(llm_total_ms, 2),
            verifier_ms=round(verifier_ms, 2),
            tts_first_chunk_ms=round(tts_first_chunk_ms, 2),
            ttfa_ms=round(ttfa_ms, 2),
            total_ms=round(total_ms, 2),
        )

        trace = TurnTrace(
            turn_id=turn_id,
            session_id=session_id,
            user_text=user_text,
            assistant_text=answer,
            spoken_sentences=spoken_sentences,
            interrupted_at_sentence=interrupted_at,
            provider_llm=self.llm_provider.name,
            provider_stt=self.stt_provider.name,
            provider_tts=self.tts_provider.name,
            resolved_entities=resolved,
            tool_calls=tool_records,
            grounding=grounding,
            latency=latency,
            economics=economics,
            abstained=abstained,
        )

        if self.telemetry is not None:
            self.telemetry.append(trace)

        merged_audio = _merge_audio_buffers(audio_buffers, audio_mime) if with_audio else b""
        response = TurnResponse(
            turn_id=turn_id,
            session_id=session_id,
            answer=answer,
            spoken_sentences=spoken_sentences,
            citations=citations,
            abstained=abstained,
            audio_b64=base64.b64encode(merged_audio).decode("ascii") if merged_audio else None,
            audio_mime=audio_mime if merged_audio else None,
            trace=trace,
        )

        yield {"type": "turn_complete", "response": response}

    async def run_turn(
        self,
        user_text: str,
        *,
        session_id: str = "default",
        language: Literal["es", "en"] | None = None,
        with_audio: bool = False,
        stt_ms: float = 0.0,
        vad_ms: float = 0.0,
    ) -> TurnResponse:
        """Consume stream_turn and return the final TurnResponse."""
        final_response: TurnResponse | None = None
        async for event in self.stream_turn(
            user_text,
            session_id=session_id,
            language=language,
            with_audio=with_audio,
            stt_ms=stt_ms,
            vad_ms=vad_ms,
        ):
            if event.get("type") == "turn_complete":
                final_response = event["response"]

        if final_response is None:
            raise RuntimeError("stream_turn completed without emitting a turn_complete event.")
        return final_response

    async def run_voice_turn(
        self,
        audio_bytes: bytes,
        *,
        session_id: str = "default",
        language: Literal["es", "en"] | None = None,
        with_audio: bool = True,
        filename: str = "audio.wav",
    ) -> TurnResponse:
        """Transcribe voice input with Whisper Dynamic Roster Biasing, then execute run_turn."""
        roster_names = self.warehouse.get_active_roster_names()
        stt_lang = language or self.settings.language
        stt_result = await self.stt_provider.transcribe(
            audio_bytes,
            language=stt_lang,
            roster_names=roster_names,
            filename=filename,
        )
        return await self.run_turn(
            stt_result.text,
            session_id=session_id,
            language=language,
            with_audio=with_audio,
            stt_ms=stt_result.latency_ms,
        )
