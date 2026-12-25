"""Pre-baked Morning Briefing Generator with grounding verification and <10ms JSON/audio cache."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any, Literal

from nba_voice_agent.config import Settings
from nba_voice_agent.providers.llm import LLMProvider
from nba_voice_agent.providers.tts import TTSProvider, create_tts_provider
from nba_voice_agent.retrieval import HybridRetriever
from nba_voice_agent.schemas import MorningBriefing, StorylineItem, ToolCallRecord
from nba_voice_agent.tools import NBAToolbox
from nba_voice_agent.verifier import sanitize_for_voice, split_into_sentences, verify_grounding
from nba_voice_agent.warehouse import NBAWarehouse, normalize_team_code

_TOP_PERF_RE = re.compile(
    r"^(?P<name>.+?)\s*\((?P<pts>\d+)\s*PTS,\s*(?P<reb>\d+)\s*REB,\s*(?P<ast>\d+)\s*AST\)$"
)
_SCORE_LINE_RE = re.compile(
    r"^(?P<home>[A-Z]{2,3})\s+(?P<hscore>\d+)\s*-\s*(?P<away>[A-Z]{2,3})\s+(?P<ascore>\d+)"
)


def _format_storyline_score(item: StorylineItem, language: Literal["es", "en"]) -> str:
    """Convert 'BOS 124 - NYK 121 (OT)' into natural spoken score phrasing."""
    m = _SCORE_LINE_RE.match(item.score_line.strip())
    if not m:
        return item.score_line
    home, h_sc = m.group("home"), int(m.group("hscore"))
    away, a_sc = m.group("away"), int(m.group("ascore"))
    if h_sc >= a_sc:
        winner, loser, w_sc, l_sc = home, away, h_sc, a_sc
    else:
        winner, loser, w_sc, l_sc = away, home, a_sc, h_sc

    ot_note = ""
    if "OT" in item.tags or "2OT" in item.tags:
        ot_note = " en prórroga" if language == "es" else " in overtime"

    if language == "es":
        return f"{winner} venció a {loser} {w_sc} a {l_sc}{ot_note}"
    return f"{winner} beat {loser} {w_sc} to {l_sc}{ot_note}"


def _format_top_performer(top_perf: str, language: Literal["es", "en"]) -> str:
    """Format 'Player (38 PTS, 9 REB, 6 AST)' for spoken radio delivery."""
    m = _TOP_PERF_RE.match(top_perf.strip())
    if not m:
        return top_perf
    name = m.group("name").strip()
    pts = m.group("pts")
    reb = m.group("reb")
    ast = m.group("ast")
    if language == "es":
        return f"{name} con {pts} puntos, {reb} rebotes y {ast} asistencias"
    return f"{name} with {pts} points, {reb} rebounds, and {ast} assists"


def _first_clean_sentence(text: str, max_words: int = 24, language: Literal["es", "en"] = "es") -> str:
    """Extract the first crisp spoken sentence from a RAG snippet, bounded in word count."""
    cleaned = text.strip()
    if ";" in cleaned and "(" in cleaned:
        # Format structured ESPN injury lists cleanly for natural TTS speech
        items = [part.strip() for part in cleaned.split(";") if part.strip()][:2]
        spoken_items: list[str] = []
        for item in items:
            m = re.match(r"^(.+?)\s*\(([^)]+)\)\s*:\s*(.+)$", item)
            if m:
                player, status, reason = m.group(1).strip(), m.group(2).strip(), m.group(3).strip()
                if language == "es":
                    status_es = "es baja" if status.lower() == "out" else f"está {status.lower()}"
                    spoken_items.append(f"{player} {status_es} por {reason.lower()}")
                else:
                    spoken_items.append(f"{player} is {status.lower()} with {reason.lower()}")
            else:
                spoken_items.append(item)
        if spoken_items:
            joiner = " y " if language == "es" else " and "
            return joiner.join(spoken_items) + "."

    sents = split_into_sentences(cleaned)
    if not sents:
        return ""
    first = sents[0].strip()
    words = first.split()
    if len(words) <= max_words:
        return first
    trimmed = " ".join(words[:max_words]).rstrip(",;:")
    return trimmed if trimmed.endswith((".", "!", "?")) else f"{trimmed}."


class MorningBriefingService:
    """Generates, grounds, caches, and optionally voices the 60-second NBA Morning Briefing."""

    def __init__(
        self,
        settings: Settings,
        warehouse: NBAWarehouse,
        retriever: HybridRetriever,
        tts_provider: TTSProvider | None = None,
        llm_provider: LLMProvider | None = None,
    ) -> None:
        self.settings = settings
        self.warehouse = warehouse
        self.retriever = retriever
        self.tts_provider: TTSProvider = tts_provider or create_tts_provider(settings)
        self.llm_provider: LLMProvider | None = llm_provider
        self.toolbox = NBAToolbox(warehouse=warehouse, retriever=retriever)

    @staticmethod
    def _cache_key(
        game_date: str,
        language: Literal["es", "en"],
        favorite_teams: list[str],
        tts_provider: str = "edge",
        llm_provider: str = "mock",
    ) -> str:
        norm_favs = sorted({t.upper() for t in favorite_teams if t})
        fav_payload = ",".join(norm_favs) if norm_favs else "none"
        fav_hash = hashlib.sha256(fav_payload.encode("utf-8")).hexdigest()[:8]
        return f"{game_date}_{language}_{fav_hash}_{tts_provider}_{llm_provider}"

    def _build_script(
        self,
        storylines: list[StorylineItem],
        box_output: dict[str, Any],
        injury_hits: list[dict[str, Any]],
        language: Literal["es", "en"],
    ) -> str:
        """Compose a punchy ~75-110 word spoken morning broadcast strictly grounded in tool data."""
        if not storylines:
            if language == "es":
                return (
                    "Buenos días. No hay partidos finalizados disponibles en la jornada "
                    "seleccionada de la NBA para generar tu resumen matinal."
                )
            return (
                "Good morning. There are no completed NBA games available for the "
                "selected slate to build your morning briefing."
            )

        parts: list[str] = []

        # 1. Lead storyline (#1 ranked game + box score details)
        lead = storylines[0]
        game = box_output.get("game") if isinstance(box_output.get("game"), dict) else None
        if game:
            home = str(game.get("home_team_name") or game.get("home_team"))
            away = str(game.get("away_team_name") or game.get("away_team"))
            h_sc = int(game.get("home_score", 0))
            a_sc = int(game.get("away_score", 0))
            if h_sc >= a_sc:
                winner, loser, w_sc, l_sc = home, away, h_sc, a_sc
            else:
                winner, loser, w_sc, l_sc = away, home, a_sc, h_sc
            ot = int(game.get("overtime_periods", 0))
            ot_txt = (
                (" en prórroga" if language == "es" else " in overtime") if ot > 0 else ""
            )
            perf_txt = _format_top_performer(lead.top_performer, language)
            if language == "es":
                parts.append(
                    f"Buenos días, tu resumen NBA. "
                    f"En el partido destacado, {winner} venció a {loser} "
                    f"{w_sc} a {l_sc}{ot_txt}, con partidazo de {perf_txt}."
                )
            else:
                parts.append(
                    f"Good morning, your NBA briefing. "
                    f"In the top game, {winner} beat {loser} "
                    f"{w_sc} to {l_sc}{ot_txt}, highlighted by {perf_txt}."
                )
        else:
            lead_score = _format_storyline_score(lead, language)
            perf_txt = _format_top_performer(lead.top_performer, language)
            if language == "es":
                parts.append(
                    f"Buenos días, tu resumen NBA. "
                    f"Lo mejor de anoche: {lead_score}, liderados por {perf_txt}."
                )
            else:
                parts.append(
                    f"Good morning, your NBA briefing. "
                    f"Top game last night: {lead_score}, led by {perf_txt}."
                )

        # 2. Four Factors analytical hook on #1 game
        ff = (
            box_output.get("four_factors")
            if isinstance(box_output.get("four_factors"), dict)
            else None
        )
        if ff:
            t_code = ff.get("team", "")
            o_code = ff.get("opponent", "")
            t_efg = ff.get("team_efg_pct")
            o_efg = ff.get("opp_efg_pct")
            t_tov = ff.get("team_tov_pct")
            o_tov = ff.get("opp_tov_pct")
            if language == "es":
                parts.append(
                    f"En los cuatro factores, {t_code} firmó {t_efg:.1f}% de tiro efectivo "
                    f"ante el {o_efg:.1f}% de {o_code}, y {t_tov:.1f}% contra {o_tov:.1f}% en pérdidas."
                )
            else:
                parts.append(
                    f"In the Four Factors, {t_code} posted {t_efg:.1f}% effective field goal "
                    f"versus {o_efg:.1f}% for {o_code}, with {t_tov:.1f}% against {o_tov:.1f}% turnovers."
                )

        # 3. Secondary storylines (#2 and #3)
        if len(storylines) >= 2:
            s2 = storylines[1]
            s2_score = _format_storyline_score(s2, language)
            s2_perf = _format_top_performer(s2.top_performer, language)
            if language == "es":
                parts.append(f"Además, {s2_score} gracias a {s2_perf}.")
            else:
                parts.append(f"Elsewhere, {s2_score} behind {s2_perf}.")

        if len(storylines) >= 3:
            s3 = storylines[2]
            s3_score = _format_storyline_score(s3, language)
            if language == "es":
                parts.append(f"También, {s3_score}.")
            else:
                parts.append(f"Also, {s3_score}.")

        # 4. Top injury / news note from HybridRetriever
        if injury_hits:
            top_hit = injury_hits[0]
            snippet = str(top_hit.get("snippet") or "").strip()
            note = _first_clean_sentence(snippet, max_words=22, language=language)
            if note:
                if language == "es":
                    parts.append(f"Parte médico: {note}")
                else:
                    parts.append(f"Injury note: {note}")

        raw_script = " ".join(parts)
        return sanitize_for_voice(raw_script, language=language)

    async def _synthesize_and_save_audio(
        self,
        script: str,
        cache_key: str,
        language: Literal["es", "en"],
    ) -> str | None:
        voice = self.settings.tts_voice_es if language == "es" else self.settings.tts_voice_en
        audio_bytes, mime_type, _latency_ms = await self.tts_provider.synthesize_bytes(
            script, voice=voice
        )
        if not audio_bytes:
            return None
        ext = ".mp3" if "mpeg" in mime_type else ".wav"
        cache_dir = self.settings.briefing_cache_dir
        cache_dir.mkdir(parents=True, exist_ok=True)
        audio_path = cache_dir / f"{cache_key}{ext}"
        audio_path.write_bytes(audio_bytes)
        return str(audio_path)

    async def generate_briefing(
        self,
        game_date: str | None = None,
        *,
        language: Literal["es", "en"] = "es",
        favorite_teams: list[str] | None = None,
        with_audio: bool = False,
        force_refresh: bool = False,
    ) -> tuple[MorningBriefing, bool]:
        """Generate or load a cached morning briefing; returns (MorningBriefing, was_cached)."""
        target_date = game_date or self.warehouse.get_latest_game_date() or "latest"
        raw_favs = (
            favorite_teams if favorite_teams is not None else list(self.settings.favorite_teams)
        )
        favs = [
            code
            for t in raw_favs
            if (code := normalize_team_code(t)) is not None
        ]

        llm_tag = self.llm_provider.name if self.llm_provider is not None else "mock"
        cache_key = self._cache_key(
            target_date,
            language,
            favs,
            tts_provider=self.settings.tts_provider,
            llm_provider=llm_tag,
        )
        cache_dir = self.settings.briefing_cache_dir
        json_path = cache_dir / f"{cache_key}.json"

        # Fast-path cache load (<10ms)
        if not force_refresh and json_path.exists():
            try:
                cached = MorningBriefing.model_validate_json(
                    json_path.read_text(encoding="utf-8")
                )
                if not with_audio:
                    return cached, True
                if cached.audio_path and Path(cached.audio_path).is_file():
                    return cached, True
                # Metadata cached, synthesize missing audio file and update cache
                audio_path = await self._synthesize_and_save_audio(
                    cached.script, cache_key, language
                )
                updated = cached.model_copy(update={"audio_path": audio_path})
                json_path.write_text(updated.model_dump_json(indent=2), encoding="utf-8")
                return updated, False
            except Exception:
                # Corrupt cache file -> regenerate cleanly
                pass

        # Cache miss: run grounded tools
        tool_records: list[ToolCallRecord] = []

        storylines_rec = self.toolbox.execute(
            "rank_storylines",
            {
                "game_date": target_date if target_date != "latest" else None,
                "favorite_teams": favs,
                "top_k": 5,
            },
        )
        tool_records.append(storylines_rec)
        storylines = [
            StorylineItem.model_validate(item)
            for item in (storylines_rec.output.get("storylines") or [])
        ]

        box_output: dict[str, Any] = {}
        if storylines:
            box_rec = self.toolbox.execute(
                "get_game_box_score",
                {"game_id": storylines[0].game_id},
            )
            tool_records.append(box_rec)
            if box_rec.success:
                box_output = box_rec.output

        injury_query = f"injury status {' '.join(favs)}".strip()
        injury_rec = self.toolbox.execute(
            "search_nba_context",
            {
                "query": injury_query,
                "top_k": 2,
                "mode": "hybrid",
                "doc_type": "injury",
            },
        )
        if not injury_rec.output.get("hits"):
            injury_rec = self.toolbox.execute(
                "search_nba_context",
                {
                    "query": "injury report knee ankle out",
                    "top_k": 2,
                    "mode": "hybrid",
                    "doc_type": "injury",
                },
            )
        tool_records.append(injury_rec)
        injury_hits = list(injury_rec.output.get("hits") or [])

        script = self._build_script(
            storylines=storylines,
            box_output=box_output,
            injury_hits=injury_hits,
            language=language,
        )

        # When a live LLM (Gemini/Groq/OpenAI/Ollama) is connected, narrate naturally grounded in tool data
        if (
            self.llm_provider is not None
            and self.llm_provider.name != "mock"
            and storylines
        ):
            try:
                prompt_msg = (
                    "Haz un resumen matutino deportivo de 75 a 105 palabras, natural y ameno para voz, "
                    "cubriendo el partido más destacado, sus cuatro factores y 2 resultados clave de las herramientas. "
                    "No inventes ninguna cifra ni uses listas ni markdown."
                    if language == "es"
                    else "Deliver an engaging 75 to 105 word spoken NBA morning briefing covering the top game, "
                    "its Four Factors, and 2 other key results strictly from the tool outputs. No markdown or lists."
                )
                chunks: list[str] = []
                async for delta in self.llm_provider.stream_response(
                    [{"role": "user", "content": prompt_msg}],
                    tool_records,
                    language=language,
                ):
                    chunks.append(delta)
                llm_script = sanitize_for_voice("".join(chunks).strip(), language=language)
                if len(llm_script.split()) >= 20:
                    llm_grounding = verify_grounding(llm_script, tool_records, max_spoken_words=145)
                    if llm_grounding.passed or len(llm_grounding.unverified_numbers) <= 1:
                        script = llm_script
            except Exception:
                # Fall back cleanly to deterministic broadcaster script
                pass

        sentences = split_into_sentences(script)
        grounding = verify_grounding(script, tool_records, max_spoken_words=145)

        audio_path: str | None = None
        if with_audio:
            audio_path = await self._synthesize_and_save_audio(script, cache_key, language)

        briefing = MorningBriefing(
            briefing_date=target_date,
            language=language,
            favorite_teams=favs,
            storylines=storylines,
            script=script,
            sentences=sentences,
            audio_path=audio_path,
            grounding=grounding,
        )

        cache_dir.mkdir(parents=True, exist_ok=True)
        json_path.write_text(briefing.model_dump_json(indent=2), encoding="utf-8")
        return briefing, False
