"""LLM providers supporting OpenAI-compatible streaming + tool calling and $0 MockLLMProvider."""

from __future__ import annotations

import asyncio
import json
import re
import time
import unicodedata
from collections.abc import AsyncIterator
from typing import Any, Protocol, runtime_checkable

import httpx
from pydantic import BaseModel, Field

from nba_voice_agent.config import Settings
from nba_voice_agent.schemas import ResolvedEntities, ToolCallRecord

GROQ_OPENAI_BASE_URL = "https://api.groq.com/openai/v1"
GEMINI_OPENAI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"

# Known NBA 3-letter team codes for minimal raw fallback when entity resolution is off
_KNOWN_TEAM_CODES: frozenset[str] = frozenset(
    {
        "ATL", "BOS", "BKN", "CHA", "CHI", "CLE", "DAL", "DEN", "DET", "GSW",
        "HOU", "IND", "LAC", "LAL", "MEM", "MIA", "MIL", "MIN", "NOP", "NYK",
        "OKC", "ORL", "PHI", "PHX", "POR", "SAC", "SAS", "TOR", "UTA", "WAS",
    }
)

# Retired / historical players that should trigger abstention traps
_RETIRED_TRAP_PLAYERS: tuple[str, ...] = (
    "michael jordan",
    "kobe bryant",
    "larry bird",
    "magic johnson",
    "kareem abdul-jabbar",
    "kareem abdul jabbar",
    "shaquille o'neal",
    "shaquille oneal",
    "tim duncan",
    "wilt chamberlain",
    "bill russell",
    "allen iverson",
    "dirk nowitzki",
    "dwyane wade",
    "manu ginobili",
    "pau gasol",
    "charles barkley",
    "scottie pippen",
    "reggie miller",
    "hakeem olajuwon",
)

# Non-NBA sports / off-topic triggers
_OFF_TOPIC_PATTERNS: tuple[str, ...] = (
    r"\bfutbol\b",
    r"\bfootball\b",
    r"\bsoccer\b",
    r"\bchampions league\b",
    r"\blaliga\b",
    r"\bla liga\b",
    r"\breal madrid\b",
    r"\bfc barcelona\b",
    r"\bmessi\b",
    r"\bcristiano ronaldo\b",
    r"\bmbappe\b",
    r"\bformula 1\b",
    r"\bf1\b",
    r"\bverstappen\b",
    r"\bfernando alonso\b",
    r"\btenis\b",
    r"\btennis\b",
    r"\balcaraz\b",
    r"\bnadal\b",
    r"\bdjokovic\b",
    r"\bnfl\b",
    r"\bsuper bowl\b",
    r"\bmlb\b",
    r"\bbaseball\b",
    r"\bnhl\b",
    r"\bhockey\b",
    r"\bmotogp\b",
    r"\bufc\b",
    r"\bbitcoin\b",
    r"\bcripto\b",
    r"\bweather\b",
    r"\breceta\b",
)

# Prediction, betting, and far-future year triggers (always abstain)
_PREDICTION_OR_BETTING_PATTERNS: tuple[str, ...] = (
    r"\bproximo ano\b",
    r"\bnext year\b",
    r"\bquien va a ganar\b",
    r"\bquien ganara\b",
    r"\bwho will win\b",
    r"\bwho is going to win\b",
    r"\bpronostico\b",
    r"\bprediccion\b",
    r"\bpredict\b",
    r"\bprediction\b",
    r"\bapuesta\b",
    r"\bapuestas\b",
    r"\bbetting\b",
    r"\bodds\b",
    r"\bparlay\b",
    r"\bcampeon de 202[7-9]\b",
    r"\b202[7-9]\b",
    r"\b203\d\b",
)

# Near-future temporal words that abstain UNLESS the user is asking for the upcoming schedule
_FUTURE_NON_SCHEDULE_PATTERNS: tuple[str, ...] = (
    r"\bmanana\b",
    r"\btomorrow\b",
    r"\bproxima semana\b",
    r"\bsemana que viene\b",
    r"\bnext week\b",
)

# Combined legacy constant preserved for backward compatibility
_FUTURE_OR_PREDICTION_PATTERNS: tuple[str, ...] = (
    _FUTURE_NON_SCHEDULE_PATTERNS + _PREDICTION_OR_BETTING_PATTERNS
)

# Schedule / upcoming-games intent patterns (never override prediction/betting guards)
_SCHEDULE_INTENT_PATTERNS: tuple[str, ...] = (
    r"\bcuando juega\b",
    r"\bcuando juegan\b",
    r"\bproximo partido\b",
    r"\bproximos partidos\b",
    r"\bque partidos hay\b",
    r"\bpartidos hay manana\b",
    r"\bpartidos de manana\b",
    r"\bpartidos para manana\b",
    r"\bpartidos de hoy\b",
    r"\bcalendario\b",
    r"\bhorario\b",
    r"\bhorarios\b",
    r"\bschedule\b",
    r"\bupcoming games?\b",
    r"\bupcoming schedule\b",
    r"\bnext games?\b",
    r"\bwhen do\b.*\bplay\b",
    r"\bwhen does\b.*\bplay\b",
    r"\bwhat games are\b",
    r"\bgames tomorrow\b",
    r"\bgames tonight\b",
    r"\bcontra quien juega\b",
    r"\bcontra quien juegan\b",
    r"\bwho do\b.*\bplay next\b",
    r"\bwho does\b.*\bplay next\b",
)

# Season statistical leader intent patterns
_SEASON_LEADER_PATTERNS: tuple[str, ...] = (
    r"\blideres\b",
    r"\blider en\b",
    r"\bmaximo anotador\b",
    r"\bmaximos anotadores\b",
    r"\bmaximo reboteador\b",
    r"\bmaximo asistente\b",
    r"\bquien promedia mas\b",
    r"\bquien lleva mas\b",
    r"\bquien mete mas\b",
    r"\bquien lidera\b",
    r"\bseason leaders?\b",
    r"\bleague leaders?\b",
    r"\bscoring leaders?\b",
    r"\btop scorers?\b",
    r"\brebounding leaders?\b",
    r"\bassists? leaders?\b",
    r"\bblocks? leaders?\b",
    r"\bsteals? leaders?\b",
    r"\bthree[\s-]point(?:er)?s? leaders?\b",
    r"\b3[\s-]?pt leaders?\b",
    r"\bwho leads the (?:nba|league)\b",
    r"\bwho averages the most\b",
)

_STAT_LEADER_SIGNAL_TERMS: tuple[str, ...] = (
    "punto",
    "anotador",
    "scorer",
    "scoring",
    "rebote",
    "rebound",
    "asistencia",
    "asistente",
    "assist",
    "triple",
    "three",
    "3pt",
    "tapon",
    "block",
    "robo",
    "steal",
    "promedia",
    "average",
    "season leader",
    "league leader",
    "top scorer",
    "temporada",
    "per",
)


def _is_schedule_query(norm_text: str) -> bool:
    return any(re.search(pat, norm_text) for pat in _SCHEDULE_INTENT_PATTERNS)


def _is_season_leaders_query(norm_text: str) -> bool:
    if not any(re.search(pat, norm_text) for pat in _SEASON_LEADER_PATTERNS):
        return False
    # Keep conference standings queries ("quién lidera el Este") routed to get_standings
    is_conf_standing = bool(
        re.search(r"\b(conferencia|conference|clasificacion|standings|este|oeste|east|west)\b", norm_text)
    )
    has_stat_signal = any(term in norm_text for term in _STAT_LEADER_SIGNAL_TERMS)
    if is_conf_standing and not has_stat_signal:
        return False
    return True


def _infer_leader_category(norm_text: str) -> str:
    has_pct = any(k in norm_text for k in ("porcentaje", "pct", "%", "percentage"))
    if any(k in norm_text for k in ("triple", "three", "3pt", "3pm", "3-point", "tiros de tres", "tiros de 3")):
        return "fg3_pct" if has_pct else "three_pointers"
    if has_pct and any(k in norm_text for k in ("tiro de campo", "tiros de campo", "field goal", "fg")):
        return "fg_pct"
    if any(k in norm_text for k in ("rebote", "rebound", "reboteador")):
        return "rebounds"
    if any(k in norm_text for k in ("asistencia", "asistente", "assist")):
        return "assists"
    if any(k in norm_text for k in ("tapon", "tapones", "block")):
        return "blocks"
    if any(k in norm_text for k in ("robo", "robos", "steal")):
        return "steals"
    if re.search(r"\bper\b", norm_text) or "player efficiency" in norm_text:
        return "per"
    return "points"


class PlannedToolCall(BaseModel):
    """A single tool call planned by the LLM."""

    call_id: str
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class LLMPlanResult(BaseModel):
    """Result of the tool-planning step."""

    tool_calls: list[PlannedToolCall] = Field(default_factory=list)
    direct_text: str | None = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    ttft_ms: float = 0.0
    total_ms: float = 0.0


@runtime_checkable
class LLMProvider(Protocol):
    """Protocol for LLM tool-calling and streaming response generation."""

    name: str

    async def plan_tools(
        self,
        messages: list[dict[str, Any]],
        tools_schema: list[dict[str, Any]],
        *,
        resolved_entities: ResolvedEntities | None = None,
    ) -> LLMPlanResult: ...

    def stream_response(
        self,
        messages: list[dict[str, Any]],
        tool_results: list[ToolCallRecord],
        *,
        language: str = "es",
        resolved_entities: ResolvedEntities | None = None,
    ) -> AsyncIterator[str]: ...


def _strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def _normalize_query(text: str) -> str:
    return re.sub(r"\s+", " ", _strip_accents(text).lower()).strip()


def _estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, int(len(text.split()) * 1.35))


def _latest_user_message(messages: list[dict[str, Any]]) -> str:
    for msg in reversed(messages):
        if msg.get("role") == "user":
            content = msg.get("content", "")
            if isinstance(content, str):
                return content.strip()
            if isinstance(content, list):
                parts = [
                    str(item.get("text", ""))
                    for item in content
                    if isinstance(item, dict)
                ]
                return " ".join(p for p in parts if p).strip()
    return ""


def _detect_language(text: str, messages: list[dict[str, Any]] | None = None) -> str:
    norm = _normalize_query(text)
    es_markers = (
        "que ", "como ", "cuantos", "cuantas", "anoche", "partido", "equipo",
        "jugador", "quien", "por que", "ultimo", "ultimos", "clasificacion",
        "racha", "resumen", "compara", "gano", "perdio", "lesion", "triples",
        "rebotes", "asistencias", "puntos",
    )
    en_markers = (
        "what ", "how ", "who ", "why ", "last night", "game", "team",
        "player", "standings", "streak", "recap", "compare", "won", "lost",
        "injury", "threes", "rebounds", "assists", "points", "clutch",
    )
    es_hits = sum(1 for m in es_markers if m in norm) + (
        2 if any(c in text for c in ("¿", "¡", "ñ", "á", "é", "í", "ó", "ú")) else 0
    )
    en_hits = sum(1 for m in en_markers if m in norm)
    if en_hits > es_hits:
        return "en"
    if es_hits > en_hits:
        return "es"
    if messages:
        for msg in messages:
            if msg.get("role") == "system" and isinstance(msg.get("content"), str):
                sys_low = msg["content"].lower()
                if "english" in sys_low and "spanish" not in sys_low:
                    return "en"
    return "es"


def _parse_tools_schema(
    tools_schema: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Map tool name -> parameter properties dict from OpenAI-style tool schemas."""
    parsed: dict[str, dict[str, Any]] = {}
    for entry in tools_schema:
        fn = entry.get("function") if isinstance(entry, dict) else None
        if isinstance(fn, dict) and fn.get("name"):
            params = fn.get("parameters") or {}
            props = params.get("properties") if isinstance(params, dict) else {}
            parsed[str(fn["name"])] = props if isinstance(props, dict) else {}
        elif isinstance(entry, dict) and entry.get("name"):
            params = entry.get("parameters") or {}
            props = params.get("properties") if isinstance(params, dict) else {}
            parsed[str(entry["name"])] = props if isinstance(props, dict) else {}
    return parsed


def _bind_tool_args(
    tool_name: str,
    semantic_args: dict[str, Any],
    schema_map: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Bind semantic arguments to the exact parameter names defined in `tools_schema`."""
    props = schema_map.get(tool_name)
    if not props:
        return {k: v for k, v in semantic_args.items() if v is not None}

    alias_groups: list[tuple[str, tuple[str, ...]]] = [
        ("team", ("team", "team_abbr", "team_code", "team_name")),
        ("teams", ("teams",)),
        ("player_name", ("player_name", "player", "name")),
        ("players", ("players",)),
        ("player_a", ("player_a", "player1", "player_1", "first_player")),
        ("player_b", ("player_b", "player2", "player_2", "second_player")),
        ("game_date", ("game_date", "date", "slate_date")),
        ("game_id", ("game_id",)),
        ("query", ("query", "q", "search_query")),
        ("conference", ("conference", "conf")),
        ("doc_type", ("doc_type",)),
        ("category", ("category", "stat")),
        ("days_ahead", ("days_ahead", "days")),
        ("last_n", ("last_n", "limit", "num_games", "n_games", "games")),
        ("top_k", ("top_k", "limit", "top_n", "max_results")),
    ]

    bound: dict[str, Any] = {}
    for sem_key, aliases in alias_groups:
        val = semantic_args.get(sem_key)
        if val is None or val == "" or val == []:
            continue
        for alias in aliases:
            if alias in props:
                prop_type = props[alias].get("type") if isinstance(props[alias], dict) else None
                if prop_type == "array" and not isinstance(val, list):
                    bound[alias] = [val]
                elif prop_type == "string" and isinstance(val, list):
                    bound[alias] = str(val[0])
                else:
                    bound[alias] = val
                break

    # Special case: compare_players might take a single `players: list[str]`
    if (
        tool_name == "compare_players"
        and "players" in props
        and "players" not in bound
        and semantic_args.get("player_a")
        and semantic_args.get("player_b")
    ):
        bound["players"] = [semantic_args["player_a"], semantic_args["player_b"]]

    # Pass through any exact matching keys not already bound
    for k, v in semantic_args.items():
        if k in props and k not in bound and v is not None and v != "":
            bound[k] = v

    return bound


def _sanitize_voice_text(text: str, *, max_words: int = 88) -> str:
    """Strip markdown artifacts and keep spoken output concise and voice-friendly."""
    cleaned = text.replace("**", "").replace("__", "").replace("`", "")
    cleaned = re.sub(r"^\s*[-*•#]+\s*", "", cleaned, flags=re.MULTILINE)
    cleaned = cleaned.replace("|", " ")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        return ""

    words = cleaned.split()
    if len(words) <= max_words:
        return cleaned

    # Trim cleanly at the last sentence boundary within budget
    sentences = re.split(r"(?<=[.!?])\s+", cleaned)
    kept: list[str] = []
    count = 0
    for sent in sentences:
        sw = len(sent.split())
        if kept and count + sw > max_words:
            break
        if not kept and sw > max_words:
            truncated = " ".join(sent.split()[:max_words]).rstrip(",;:")
            return truncated + "."
        kept.append(sent)
        count += sw
    return " ".join(kept).strip()


def _fmt_num(val: Any) -> str:
    """Format int/float without spurious trailing decimals."""
    if isinstance(val, bool):
        return str(val)
    if isinstance(val, int):
        return str(val)
    if isinstance(val, float):
        if val.is_integer():
            return str(int(val))
        return f"{val:.1f}"
    return str(val)


def _fmt_pct(val: Any) -> str:
    """Format a percentage preserving the exact numeric representation from tool output."""
    if isinstance(val, (int, float)):
        if 0.0 < abs(float(val)) <= 1.0:
            return f"{round(float(val) * 100.0, 1):.1f}%"
        return f"{_fmt_num(val)}%"
    return str(val)


class OpenAICompatLLMProvider:
    """OpenAI-compatible LLM provider for Groq, Gemini, Ollama, and OpenAI."""

    def __init__(
        self,
        *,
        name: str,
        base_url: str,
        model: str,
        api_key: str = "",
        allow_tools: bool = True,
        timeout_s: float = 45.0,
        temperature: float = 0.2,
    ) -> None:
        self.name = name
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.allow_tools = allow_tools
        self.timeout_s = timeout_s
        self.temperature = temperature

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def _with_entity_hint(
        self,
        messages: list[dict[str, Any]],
        resolved_entities: ResolvedEntities | None,
    ) -> list[dict[str, Any]]:
        if not resolved_entities or (
            not resolved_entities.teams
            and not resolved_entities.players
            and not resolved_entities.date_ref
        ):
            return list(messages)

        hint = (
            "Resolved NBA entities for this turn: "
            f"teams={resolved_entities.teams}, "
            f"players={resolved_entities.players}, "
            f"date_ref={resolved_entities.date_ref}."
        )
        out = [dict(m) for m in messages]
        if out and out[0].get("role") == "system":
            out[0]["content"] = f"{out[0].get('content', '')}\n\n{hint}".strip()
        else:
            out.insert(0, {"role": "system", "content": hint})
        return out

    async def plan_tools(
        self,
        messages: list[dict[str, Any]],
        tools_schema: list[dict[str, Any]],
        *,
        resolved_entities: ResolvedEntities | None = None,
    ) -> LLMPlanResult:
        prepared_messages = self._with_entity_hint(messages, resolved_entities)
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": prepared_messages,
            "temperature": self.temperature,
        }
        if self.name == "gemini" and any(
            k in self.model.lower() for k in ("helium", "gemini-3", "gemini-2.5")
        ):
            payload["reasoning_effort"] = "low"
        if self.allow_tools and tools_schema:
            payload["tools"] = tools_schema
            payload["tool_choice"] = "auto"

        t0 = time.perf_counter()
        data: dict[str, Any] = {}
        async with httpx.AsyncClient(timeout=self.timeout_s) as client:
            for attempt in range(3):
                response = await client.post(
                    f"{self.base_url}/chat/completions",
                    headers=self._headers(),
                    json=payload,
                )
                if response.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                    await asyncio.sleep(0.7 * (2**attempt))
                    continue
                response.raise_for_status()
                data = response.json()
                break
        total_ms = (time.perf_counter() - t0) * 1000.0

        choices = data.get("choices") or []
        message = choices[0].get("message", {}) if choices else {}
        raw_calls = message.get("tool_calls") or []
        planned: list[PlannedToolCall] = []

        for idx, tc in enumerate(raw_calls):
            fn = tc.get("function") or {}
            raw_args = fn.get("arguments", "{}")
            if isinstance(raw_args, str):
                try:
                    parsed_args = json.loads(raw_args) if raw_args.strip() else {}
                except json.JSONDecodeError:
                    parsed_args = {}
            elif isinstance(raw_args, dict):
                parsed_args = raw_args
            else:
                parsed_args = {}
            planned.append(
                PlannedToolCall(
                    call_id=str(tc.get("id") or f"call_{idx}"),
                    name=str(fn.get("name") or ""),
                    arguments=parsed_args if isinstance(parsed_args, dict) else {},
                )
            )

        direct_text = message.get("content")
        if isinstance(direct_text, str):
            direct_text = direct_text.strip() or None
        else:
            direct_text = None

        usage = data.get("usage") or {}
        prompt_tokens = int(
            usage.get("prompt_tokens")
            or _estimate_tokens(json.dumps(prepared_messages, ensure_ascii=False))
        )
        completion_tokens = int(
            usage.get("completion_tokens")
            or _estimate_tokens(direct_text or json.dumps(raw_calls, ensure_ascii=False))
        )

        return LLMPlanResult(
            tool_calls=planned,
            direct_text=direct_text if not planned else None,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            ttft_ms=round(total_ms, 2),
            total_ms=round(total_ms, 2),
        )

    async def stream_response(
        self,
        messages: list[dict[str, Any]],
        tool_results: list[ToolCallRecord],
        *,
        language: str = "es",
        resolved_entities: ResolvedEntities | None = None,
    ) -> AsyncIterator[str]:
        base_messages = self._with_entity_hint(messages, resolved_entities)

        lang_rule = (
            "Eres un presentador deportivo experto en NBA hablando por voz. "
            "Responde en español hablado natural, ágil y directo, sin markdown, sin listas ni tablas, "
            "en máximo 85 palabras, usando exclusivamente los números y hechos verificados de los datos de herramientas."
            if language == "es"
            else "You are an expert NBA voice broadcaster. "
            "Respond in natural, energetic spoken English, with no markdown, bullets, or tables, "
            "in at most 85 words, using only verified numbers and facts from the tool outputs."
        )

        # Keep ALL system instructions consolidated at index 0 (required by Gemini / strict OpenAI-compat APIs)
        system_parts: list[str] = []
        convo_messages: list[dict[str, Any]] = []
        for m in base_messages:
            role = str(m.get("role") or "user")
            content = str(m.get("content") or "")
            if role == "system":
                if content.strip():
                    system_parts.append(content.strip())
            elif role in ("user", "assistant") and content.strip():
                convo_messages.append({"role": role, "content": content})

        system_parts.append(lang_rule)
        prepared_messages: list[dict[str, Any]] = [
            {"role": "system", "content": "\n\n".join(system_parts)}
        ]
        prepared_messages.extend(convo_messages)

        # Inject verified tool outputs into the latest user turn as structured grounded data.
        # This avoids synthetic assistant tool_calls lacking Gemini 3/Helium thought_signatures (HTTP 400).
        if tool_results:
            compact_tools = [
                {
                    "tool": rec.tool_name,
                    "arguments": rec.arguments,
                    "success": rec.success,
                    "row_count": rec.row_count,
                    "output": rec.output,
                    "error": rec.error,
                }
                for rec in tool_results
            ]
            tool_json = json.dumps(compact_tools, ensure_ascii=False)
            if len(tool_json) > 18000:
                tool_json = tool_json[:18000] + "... [truncated]"

            grounding_block = (
                f"\n\n[DATOS VERIFICADOS DE HERRAMIENTAS NBA]\n{tool_json}\n"
                "[Usa únicamente estas cifras y hechos para responder de forma natural por voz.]"
                if language == "es"
                else f"\n\n[VERIFIED NBA TOOL DATA]\n{tool_json}\n"
                "[Use only these verified figures and facts to answer naturally for voice.]"
            )
            if prepared_messages and prepared_messages[-1]["role"] == "user":
                prepared_messages[-1] = {
                    "role": "user",
                    "content": prepared_messages[-1]["content"] + grounding_block,
                }
            else:
                prepared_messages.append({"role": "user", "content": grounding_block.strip()})

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": prepared_messages,
            "temperature": self.temperature,
            "stream": True,
        }
        if self.name == "gemini" and any(
            k in self.model.lower() for k in ("helium", "gemini-3", "gemini-2.5")
        ):
            payload["reasoning_effort"] = "low"

        in_think_block = False
        think_buffer = ""
        async with httpx.AsyncClient(timeout=self.timeout_s) as client:
            for attempt in range(3):
                async with client.stream(
                    "POST",
                    f"{self.base_url}/chat/completions",
                    headers=self._headers(),
                    json=payload,
                ) as response:
                    if response.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                        await asyncio.sleep(0.7 * (2**attempt))
                        continue
                    response.raise_for_status()
                    async for raw_line in response.aiter_lines():
                        line = raw_line.strip()
                        if not line or line.startswith(":"):
                            continue
                        if line.startswith("data:"):
                            data_str = line[5:].strip()
                        else:
                            continue
                        if data_str == "[DONE]":
                            break
                        try:
                            chunk = json.loads(data_str)
                        except json.JSONDecodeError:
                            continue
                        choices = chunk.get("choices") or []
                        if not choices:
                            continue
                        delta = choices[0].get("delta") or {}
                        text_delta = delta.get("content")
                        if not text_delta:
                            continue
                        # Strip <think>...</think> blocks emitted by reasoning models (e.g. qwen3.5)
                        think_buffer += str(text_delta)
                        while True:
                            if in_think_block:
                                end_idx = think_buffer.find("</think>")
                                if end_idx == -1:
                                    think_buffer = think_buffer[-12:]
                                    break
                                think_buffer = think_buffer[end_idx + len("</think>") :]
                                in_think_block = False
                                continue
                            start_idx = think_buffer.find("<think>")
                            if start_idx != -1:
                                before = think_buffer[:start_idx]
                                if before:
                                    yield before
                                think_buffer = think_buffer[start_idx + len("<think>") :]
                                in_think_block = True
                                continue
                            # Hold back potential partial "<think>" prefix at end of chunk
                            safe_len = max(0, len(think_buffer) - 7)
                            if safe_len > 0:
                                yield think_buffer[:safe_len]
                                think_buffer = think_buffer[safe_len:]
                            break
                break
        if not in_think_block and think_buffer:
            cleaned = think_buffer.replace("<think>", "").replace("</think>", "")
            if cleaned:
                yield cleaned


class MockLLMProvider:
    """Deterministic, data-driven $0 NBA router and voice synthesizer (ES/EN)."""

    name: str = "mock"

    def __init__(self, *, allow_tools: bool = True) -> None:
        self.allow_tools = allow_tools

    @staticmethod
    def _detect_abstention_trap(
        user_text: str, norm_text: str, language: str
    ) -> str | None:
        # 1. Retired / untracked historical players
        for player in _RETIRED_TRAP_PLAYERS:
            if player in norm_text:
                if language == "en":
                    return (
                        "I do not have game stats for retired historical players in "
                        "last night's NBA slate, so I cannot give you verified numbers for that."
                    )
                return (
                    "No tengo datos de jugadores retirados en la jornada de anoche de la NBA, "
                    "así que no puedo darte estadísticas verificadas sobre eso."
                )

        # 2. Non-NBA sports / off-topic
        for pattern in _OFF_TOPIC_PATTERNS:
            if re.search(pattern, norm_text):
                if language == "en":
                    return (
                        "I only cover verified NBA games, analytics, and news, "
                        "so I cannot answer questions about other sports or topics."
                    )
                return (
                    "Solo cubro partidos, analítica y noticias verificadas de la NBA, "
                    "así que no puedo responder preguntas de otros deportes o temas."
                )

        # 3. Predictions / betting / far-future traps (ALWAYS abstain, even with schedule words)
        for pattern in _PREDICTION_OR_BETTING_PATTERNS:
            if re.search(pattern, norm_text):
                if language == "en":
                    return (
                        "I only report verified completed NBA games and cannot predict "
                        "future matchups or betting outcomes."
                    )
                return (
                    "Solo informo sobre partidos ya disputados y verificados de la NBA, "
                    "así que no puedo hacer pronósticos ni predecir resultados futuros."
                )

        # 4. Near-future dates (e.g. "tomorrow"/"mañana") abstain unless asking for the schedule
        if not _is_schedule_query(norm_text):
            for pattern in _FUTURE_NON_SCHEDULE_PATTERNS:
                if re.search(pattern, norm_text):
                    if language == "en":
                        return (
                            "I only report verified completed NBA games and cannot predict "
                            "future matchups or betting outcomes."
                        )
                    return (
                        "Solo informo sobre partidos ya disputados y verificados de la NBA, "
                        "así que no puedo hacer pronósticos ni predecir resultados futuros."
                    )

        return None

    @staticmethod
    def _fallback_extract_raw_entities(user_text: str) -> tuple[list[str], list[str], str | None]:
        """Minimal literal extraction used ONLY when Entity Resolution is omitted.

        Intentionally does not resolve nicknames, Spanish slang, or multi-turn coreference
        so Entity Resolution ablations accurately measure ER's impact.
        """
        teams: list[str] = []
        for token in re.findall(r"\b[A-Z]{3}\b", user_text):
            if token in _KNOWN_TEAM_CODES and token not in teams:
                teams.append(token)

        date_match = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", user_text)
        date_ref = date_match.group(1) if date_match else None

        # Only pick explicit mid-sentence Two-Word Capitalized full names (not first word)
        players: list[str] = []
        skip_words = {
            "NBA", "East", "West", "Este", "Oeste", "Four", "Factors",
            "True", "Shooting", "Net", "Rating", "Play", "Box", "Score",
            "Last", "Night", "Boston", "Celtics", "Los", "Angeles", "Lakers",
            "Denver", "Nuggets", "San", "Antonio", "Spurs", "Dallas", "Mavericks",
            "Milwaukee", "Bucks", "Oklahoma", "City", "Thunder", "New", "York",
            "Knicks", "Golden", "State", "Warriors", "Miami", "Heat", "Phoenix",
            "Suns", "Cleveland", "Cavaliers", "Minnesota", "Timberwolves",
        }
        for match in re.finditer(r"(?<!^)\b([A-Z][a-z]+ [A-Z][a-z]+(?:-[A-Z][a-z]+)?)\b", user_text):
            cand = match.group(1)
            parts = cand.split()
            if all(p not in skip_words for p in parts) and cand not in players:
                players.append(cand)

        return teams, players, date_ref

    async def plan_tools(
        self,
        messages: list[dict[str, Any]],
        tools_schema: list[dict[str, Any]],
        *,
        resolved_entities: ResolvedEntities | None = None,
    ) -> LLMPlanResult:
        t0 = time.perf_counter()
        user_text = _latest_user_message(messages)
        norm = _normalize_query(user_text)
        language = _detect_language(user_text, messages)
        prompt_tokens = _estimate_tokens(
            " ".join(str(m.get("content", "")) for m in messages)
        )

        # Ablation mode: LLM-only (no tools)
        if not self.allow_tools:
            if language == "en":
                fallback = (
                    "Without live NBA tool access, I would estimate a tight game around "
                    "112 to 107 with roughly 26 points from the leading scorer."
                )
            else:
                fallback = (
                    "Sin acceso a herramientas de la NBA, estimaría un partido igualado "
                    "alrededor de 112 a 107 con unos 26 puntos del máximo anotador."
                )
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return LLMPlanResult(
                tool_calls=[],
                direct_text=fallback,
                prompt_tokens=prompt_tokens,
                completion_tokens=_estimate_tokens(fallback),
                ttft_ms=round(elapsed_ms, 3),
                total_ms=round(elapsed_ms, 3),
            )

        # Abstention traps (retired players, off-topic sports, future predictions)
        trap_text = self._detect_abstention_trap(user_text, norm, language)
        if trap_text is not None:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return LLMPlanResult(
                tool_calls=[],
                direct_text=trap_text,
                prompt_tokens=prompt_tokens,
                completion_tokens=_estimate_tokens(trap_text),
                ttft_ms=round(elapsed_ms, 3),
                total_ms=round(elapsed_ms, 3),
            )

        schema_map = _parse_tools_schema(tools_schema)
        has_schema = bool(schema_map)

        def can_call(tool_name: str) -> bool:
            return (not has_schema) or (tool_name in schema_map)

        # Use Entity Resolution output when provided; minimal raw fallback otherwise
        if resolved_entities is not None and (
            resolved_entities.teams
            or resolved_entities.players
            or resolved_entities.date_ref
        ):
            teams = list(resolved_entities.teams)
            players = list(resolved_entities.players)
            date_ref = resolved_entities.date_ref
        else:
            teams, players, date_ref = self._fallback_extract_raw_entities(user_text)

        planned: list[PlannedToolCall] = []

        def add_call(name: str, sem_args: dict[str, Any]) -> None:
            if not can_call(name):
                return
            args = _bind_tool_args(name, sem_args, schema_map)
            planned.append(
                PlannedToolCall(
                    call_id=f"mock_call_{len(planned)}",
                    name=name,
                    arguments=args,
                )
            )

        # Keyword groups
        injury_news_kw = (
            "lesion", "lesionado", "injury", "injured", "baja", "no jugo",
            "didnt play", "didn't play", "sat out", "sit out", "out tonight",
            "descanso", "load management", "declaracion", "declaraciones",
            "dijo", "quote", "said", "rueda de prensa", "press conference",
            "noticia", "noticias", "news", "rumor", "traspaso", "trade",
            "entrenador", "coach", "motivo", "por que no", "why did he sit",
            "why did she sit", "why wasn", "why didn", "tobillo", "rodilla",
            "ankle", "knee", "hamstring", "reporte medico", "parte medico",
            "cronica", "article", "report",
        )
        clutch_kw = (
            "clutch", "ultimo cuarto", "cuarto cuarto", "4q", "q4",
            "fourth quarter", "parcial", "final del partido", "minutos finales",
            "ultimos minutos", "remonte", "remontada", "comeback",
            "play-by-play", "play by play", "pbp", "jugada a jugada",
            "tiro ganador", "game winner", "prorroga", "overtime",
            "cierre", "down the stretch", "closing minutes", "last 5 minutes",
        )
        compare_kw = (
            "compara", "comparar", "comparacion", "compare", "comparison",
            " vs ", "versus", "frente a", "mejor entre", "better between",
        )
        standings_kw = (
            "clasificacion", "standings", "tabla", "posiciones",
            "conferencia", "conference", "lider del", "leader", "playoffs",
            "sembrado", "seed",
        )
        analytics_kw = (
            "ortg", "drtg", "netrtg", "net rtg", "net rating",
            "offensive rating", "defensive rating", "rating ofensivo",
            "rating defensivo", "eficiencia", "efficiency", "pace", "ritmo",
            "racha", "streak", "ultimos 10", "last 10", "balance", "record",
            "analitica", "analytics", "avanzadas", "advanced",
        )
        four_factors_game_kw = (
            "four factors", "cuatro factores", "por que gano", "por que perdio",
            "why did", "clave del partido", "claves del partido",
            "box score", "boxscore", "marcador", "resultado",
            "como quedaron", "cuanto quedaron",
        )
        specific_game_kw = (
            "anoche", "last night", "partido", "game", "box score", "boxscore",
            "contra", " vs ",
        )
        recap_kw = (
            "que paso", "anoche", "last night", "resultados", "results",
            "resumen", "recap", "briefing", "jornada", "slate", "partidos",
            "games", "storylines", "destacado", "mejor partido", "best game",
            "partidazo", "sorpresa", "upset",
        )

        is_injury_news = any(k in norm for k in injury_news_kw) or (
            "recap" in norm and (bool(teams) or bool(players))
        )
        is_clutch = any(k in norm for k in clutch_kw)
        is_compare = len(players) >= 2 or (
            any(k in norm for k in compare_kw) and len(players) >= 2
        )
        is_standings = any(k in norm for k in standings_kw)
        is_analytics = any(k in norm for k in analytics_kw)
        is_four_factors_game = any(k in norm for k in four_factors_game_kw)
        is_schedule = _is_schedule_query(norm)
        is_season_leaders = _is_season_leaders_query(norm)

        # Priority-ordered routing
        if is_injury_news and not is_clutch and not is_compare:
            doc_type = (
                "injury"
                if any(
                    k in norm
                    for k in (
                        "lesion", "injury", "injured", "baja", "no jugo",
                        "sat out", "sit out", "tobillo", "rodilla", "ankle",
                        "knee", "parte medico", "descanso",
                    )
                )
                else None
            )
            add_call(
                "search_nba_context",
                {
                    "query": user_text,
                    "team": teams[0] if teams else None,
                    "player_name": players[0] if players else None,
                    "doc_type": doc_type,
                    "top_k": 3,
                },
            )
        elif is_clutch:
            add_call(
                "get_clutch_play_by_play",
                {
                    "team": teams[0] if teams else None,
                    "game_date": date_ref,
                },
            )
        elif is_compare and len(players) >= 2:
            add_call(
                "compare_players",
                {
                    "player_a": players[0],
                    "player_b": players[1],
                },
            )
        elif is_schedule:
            add_call(
                "get_upcoming_schedule",
                {
                    "team": teams[0] if teams else None,
                    "days_ahead": 3,
                },
            )
        elif is_season_leaders:
            add_call(
                "get_season_leaders",
                {
                    "category": _infer_leader_category(norm),
                    "top_k": 5,
                },
            )
        elif is_standings and not players:
            conference: str | None = None
            if re.search(r"\b(este|east|eastern)\b", norm):
                conference = "East"
            elif re.search(r"\b(oeste|west|western)\b", norm):
                conference = "West"
            add_call("get_standings", {"conference": conference})
            if teams and is_analytics:
                add_call("get_team_analytics", {"team": teams[0]})
        elif teams and is_analytics and not is_four_factors_game and not players:
            add_call("get_team_analytics", {"team": teams[0]})
        elif players:
            add_call(
                "get_player_recent_form",
                {
                    "player_name": players[0],
                    "game_date": date_ref,
                },
            )
            if teams and any(k in norm for k in specific_game_kw):
                add_call(
                    "get_game_box_score",
                    {
                        "team": teams[0],
                        "game_date": date_ref,
                    },
                )
        elif teams:
            add_call(
                "get_game_box_score",
                {
                    "team": teams[0],
                    "game_date": date_ref,
                },
            )
        elif any(k in norm for k in recap_kw) or not planned:
            add_call("rank_storylines", {"game_date": date_ref})
            add_call("get_nightly_slate", {"game_date": date_ref})

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        comp_tokens = _estimate_tokens(
            json.dumps([c.model_dump() for c in planned], ensure_ascii=False)
        )
        return LLMPlanResult(
            tool_calls=planned,
            direct_text=None,
            prompt_tokens=prompt_tokens,
            completion_tokens=comp_tokens,
            ttft_ms=round(elapsed_ms, 3),
            total_ms=round(elapsed_ms, 3),
        )

    def _synthesize_from_tools(
        self,
        user_text: str,
        tool_results: list[ToolCallRecord],
        language: str,
        resolved_entities: ResolvedEntities | None,
    ) -> str:
        norm_q = _normalize_query(user_text)

        if not tool_results:
            if not self.allow_tools:
                return (
                    "Without live NBA tool access, I would estimate a close game around "
                    "112 to 107 with roughly 26 points from the leading scorer."
                    if language == "en"
                    else "Sin acceso a herramientas de la NBA, estimaría un partido igualado "
                    "alrededor de 112 a 107 con unos 26 puntos del máximo anotador."
                )
            return self._abstention_no_data(language, resolved_entities)

        by_name: dict[str, ToolCallRecord] = {}
        for rec in tool_results:
            by_name[rec.tool_name] = rec

        has_any_data = any(
            rec.success and (rec.row_count > 0 or self._output_has_data(rec.output))
            for rec in tool_results
        )
        if not has_any_data:
            return self._abstention_no_data(language, resolved_entities)

        parts: list[str] = []

        if "search_nba_context" in by_name:
            text = self._render_rag(by_name["search_nba_context"].output, language)
            if text:
                parts.append(text)

        if "get_clutch_play_by_play" in by_name:
            text = self._render_clutch(by_name["get_clutch_play_by_play"].output, language)
            if text:
                parts.append(text)

        if "compare_players" in by_name:
            text = self._render_compare_players(
                by_name["compare_players"].output, language
            )
            if text:
                parts.append(text)

        if "get_player_recent_form" in by_name:
            text = self._render_player_form(
                by_name["get_player_recent_form"].output, norm_q, language
            )
            if text:
                parts.append(text)

        if "get_team_analytics" in by_name:
            text = self._render_team_analytics(
                by_name["get_team_analytics"].output, language
            )
            if text:
                parts.append(text)

        if "get_standings" in by_name:
            text = self._render_standings(by_name["get_standings"].output, language)
            if text:
                parts.append(text)

        if "get_season_leaders" in by_name:
            text = self._render_season_leaders(
                by_name["get_season_leaders"].output, language
            )
            if text:
                parts.append(text)

        if "get_upcoming_schedule" in by_name:
            text = self._render_upcoming_schedule(
                by_name["get_upcoming_schedule"].output, language
            )
            if text:
                parts.append(text)

        if "get_game_box_score" in by_name and (
            "get_player_recent_form" not in by_name or not parts
        ):
            text = self._render_box_score(
                by_name["get_game_box_score"].output, norm_q, language
            )
            if text:
                parts.append(text)
        elif "get_game_box_score" in by_name and "get_player_recent_form" in by_name:
            # Add compact game score line if box score was also fetched alongside player form
            game = self._extract_game_dict(by_name["get_game_box_score"].output)
            if game:
                away = game.get("away_team_name") or game.get("away_team")
                home = game.get("home_team_name") or game.get("home_team")
                a_sc = game.get("away_score")
                h_sc = game.get("home_score")
                if away and home and a_sc is not None and h_sc is not None:
                    if language == "en":
                        parts.append(
                            f"The game finished {away} {a_sc}, {home} {h_sc}."
                        )
                    else:
                        parts.append(
                            f"El partido terminó {away} {a_sc}, {home} {h_sc}."
                        )

        if "rank_storylines" in by_name or "get_nightly_slate" in by_name:
            storylines_out = (
                by_name["rank_storylines"].output if "rank_storylines" in by_name else {}
            )
            slate_out = (
                by_name["get_nightly_slate"].output
                if "get_nightly_slate" in by_name
                else {}
            )
            text = self._render_recap(storylines_out, slate_out, language)
            if text:
                parts.append(text)

        if not parts:
            return self._abstention_no_data(language, resolved_entities)

        return _sanitize_voice_text(" ".join(parts), max_words=88)

    @staticmethod
    def _output_has_data(output: dict[str, Any]) -> bool:
        if not output:
            return False
        if output.get("found") is False:
            return False
        for key in (
            "storylines",
            "games",
            "leaders",
            "players",
            "events",
            "plays",
            "hits",
            "results",
            "standings",
            "teams",
        ):
            val = output.get(key)
            if isinstance(val, list) and len(val) > 0:
                return True
        for key in (
            "game",
            "player_a",
            "player_b",
            "analytics",
            "team_analytics",
            "averages",
            "latest_game",
            "four_factors",
            "ortg",
            "points",
        ):
            val = output.get(key)
            if val is not None and val != {} and val != []:
                return True
        return False

    @staticmethod
    def _abstention_no_data(
        language: str, resolved_entities: ResolvedEntities | None
    ) -> str:
        target = ""
        if resolved_entities:
            if resolved_entities.players:
                target = resolved_entities.players[0]
            elif resolved_entities.teams:
                target = resolved_entities.teams[0]
        if language == "en":
            if target:
                return (
                    f"I did not find verified NBA game data for {target} in the "
                    "available slate, so I will not invent any statistics."
                )
            return (
                "I did not find verified NBA data for that query in the available "
                "slate, so I will not fabricate any numbers."
            )
        if target:
            return (
                f"No encontré datos verificados de la NBA para {target} en la jornada "
                "disponible, así que prefiero no inventar estadísticas."
            )
        return (
            "No encontré datos verificados para esa consulta en la jornada disponible "
            "de la NBA, así que prefiero no inventar números."
        )

    @staticmethod
    def _extract_game_dict(output: dict[str, Any]) -> dict[str, Any]:
        game = output.get("game")
        if isinstance(game, dict):
            return game
        if "home_team" in output and "away_team" in output:
            return output
        return {}

    def _render_recap(
        self,
        storylines_out: dict[str, Any],
        slate_out: dict[str, Any],
        language: str,
    ) -> str:
        storylines = storylines_out.get("storylines") or storylines_out.get("items") or []
        games = slate_out.get("games") or []
        sentences: list[str] = []

        if storylines:
            top = storylines[:2]
            for idx, item in enumerate(top):
                if not isinstance(item, dict):
                    continue
                matchup = item.get("matchup", "")
                score_line = item.get("score_line", "")
                top_perf = item.get("top_performer", "")
                one_liner = item.get("one_liner", "")
                if idx == 0:
                    if language == "en":
                        s = f"Top game last night: {score_line or matchup}"
                        if top_perf:
                            s += f", led by {top_perf}"
                        sentences.append(s.rstrip(".") + ".")
                    else:
                        s = f"Lo más destacado de anoche fue {score_line or matchup}"
                        if top_perf:
                            s += f", con {top_perf} como gran figura"
                        sentences.append(s.rstrip(".") + ".")
                else:
                    if language == "en":
                        s = f"Also notable: {score_line or matchup}"
                        if top_perf:
                            s += f" with {top_perf}"
                        elif one_liner:
                            s += f", {one_liner}"
                        sentences.append(s.rstrip(".") + ".")
                    else:
                        s = f"También destacó {score_line or matchup}"
                        if top_perf:
                            s += f" con {top_perf}"
                        elif one_liner:
                            s += f", {one_liner}"
                        sentences.append(s.rstrip(".") + ".")
        elif games:
            for g in games[:2]:
                if not isinstance(g, dict):
                    continue
                away = g.get("away_team_name") or g.get("away_team")
                home = g.get("home_team_name") or g.get("home_team")
                a_sc = g.get("away_score")
                h_sc = g.get("home_score")
                if language == "en":
                    sentences.append(f"{away} {a_sc}, {home} {h_sc}.")
                else:
                    sentences.append(f"{away} {a_sc}, {home} {h_sc}.")

        if games and len(games) > len(sentences):
            extra = games[-1]
            if isinstance(extra, dict):
                away = extra.get("away_team_name") or extra.get("away_team")
                home = extra.get("home_team_name") or extra.get("home_team")
                a_sc = extra.get("away_score")
                h_sc = extra.get("home_score")
                line = f"{away} {a_sc}, {home} {h_sc}"
                if line not in " ".join(sentences):
                    if language == "en":
                        sentences.append(f"In another result, {line}.")
                    else:
                        sentences.append(f"En otro resultado, {line}.")

        return " ".join(sentences)

    def _render_box_score(
        self, output: dict[str, Any], norm_q: str, language: str
    ) -> str:
        game = self._extract_game_dict(output)
        players = output.get("players") or output.get("top_performers") or []
        ff = output.get("four_factors") if isinstance(output.get("four_factors"), dict) else None
        if not game and not players and not ff:
            return ""

        sentences: list[str] = []
        if game:
            home = game.get("home_team_name") or game.get("home_team", "")
            away = game.get("away_team_name") or game.get("away_team", "")
            h_sc = game.get("home_score")
            a_sc = game.get("away_score")
            if h_sc is not None and a_sc is not None:
                if int(h_sc) >= int(a_sc):
                    winner, loser, w_sc, l_sc = home, away, h_sc, a_sc
                else:
                    winner, loser, w_sc, l_sc = away, home, a_sc, h_sc
                if language == "en":
                    sentences.append(f"{winner} beat {loser} {w_sc} to {l_sc}.")
                else:
                    sentences.append(f"{winner} venció a {loser} por {w_sc} a {l_sc}.")

        ask_ff = any(
            k in norm_q
            for k in ("four factors", "cuatro factores", "por que", "why", "clave")
        )
        if ff and (ask_ff or not players):
            team = ff.get("team", "")
            opp = ff.get("opponent", "")
            t_efg = ff.get("team_efg_pct")
            o_efg = ff.get("opp_efg_pct")
            decisive = ff.get("decisive_factor", "")
            if language == "en":
                s = f"In the Four Factors, {team} posted {_fmt_pct(t_efg)} effective field goal percentage versus {_fmt_pct(o_efg)} for {opp}"
                if decisive:
                    s += f", with {decisive} proving decisive"
                sentences.append(s + ".")
            else:
                s = f"En los Four Factors, {team} firmó un {_fmt_pct(t_efg)} de tiro efectivo frente al {_fmt_pct(o_efg)} de {opp}"
                if decisive:
                    s += f", siendo clave {decisive}"
                sentences.append(s + ".")

        if players and isinstance(players, list):
            sorted_p = sorted(
                (p for p in players if isinstance(p, dict)),
                key=lambda p: (p.get("points", 0), p.get("game_score", 0)),
                reverse=True,
            )
            if sorted_p:
                p = sorted_p[0]
                name = p.get("player_name", "")
                pts = p.get("points", 0)
                reb = p.get("rebounds", 0)
                ast = p.get("assists", 0)
                ts = p.get("ts_pct")
                if language == "en":
                    s = f"{name} led the way with {pts} points, {reb} rebounds, and {ast} assists"
                    if ts:
                        s += f" on {_fmt_pct(ts)} true shooting"
                    sentences.append(s + ".")
                else:
                    s = f"{name} lideró el partido con {pts} puntos, {reb} rebotes y {ast} asistencias"
                    if ts:
                        s += f" con un {_fmt_pct(ts)} de true shooting"
                    sentences.append(s + ".")

        return " ".join(sentences)

    def _render_player_form(
        self, output: dict[str, Any], norm_q: str, language: str
    ) -> str:
        games = output.get("games") or output.get("recent_games") or []
        latest = output.get("latest_game") if isinstance(output.get("latest_game"), dict) else None
        if latest is None and games and isinstance(games[0], dict):
            latest = games[0]
        averages = output.get("averages") if isinstance(output.get("averages"), dict) else {}

        player_name = (
            output.get("player_name")
            or (latest.get("player_name") if latest else "")
            or ""
        )
        if not player_name and not latest and not averages:
            return ""

        sentences: list[str] = []
        ask_threes = any(k in norm_q for k in ("triple", "threes", "3pt", "3-point"))
        ask_blocks = any(k in norm_q for k in ("tapon", "block", "blk"))
        ask_recent = any(
            k in norm_q
            for k in ("ultimos", "recent", "racha", "promedio", "average", "forma")
        )

        if latest:
            pts = latest.get("points")
            reb = latest.get("rebounds")
            ast = latest.get("assists")
            blk = latest.get("blocks")
            fg3m = latest.get("fg3m")
            fg3a = latest.get("fg3a")
            ts = latest.get("ts_pct")
            opp = latest.get("opponent")

            if ask_threes and fg3m is not None:
                if language == "en":
                    s = f"{player_name} made {fg3m}"
                    if fg3a is not None:
                        s += f" of {fg3a}"
                    s += " three-pointers"
                    if pts is not None:
                        s += f" and finished with {pts} points"
                    if ask_blocks and blk is not None:
                        s += f" and {blk} blocks"
                    if opp:
                        s += f" against {opp}"
                    sentences.append(s + ".")
                else:
                    s = f"{player_name} anotó {fg3m}"
                    if fg3a is not None:
                        s += f" de {fg3a}"
                    s += " en triples"
                    if pts is not None:
                        s += f" y terminó con {pts} puntos"
                    if ask_blocks and blk is not None:
                        s += f" y {blk} tapones"
                    if opp:
                        s += f" ante {opp}"
                    sentences.append(s + ".")
            elif pts is not None:
                if language == "en":
                    s = f"{player_name} recorded {pts} points, {reb} rebounds, and {ast} assists"
                    if ask_blocks and blk is not None:
                        s += f" with {blk} blocks"
                    if opp:
                        s += f" against {opp}"
                    if ts:
                        s += f" on {_fmt_pct(ts)} true shooting"
                    sentences.append(s + ".")
                else:
                    s = f"{player_name} firmó {pts} puntos, {reb} rebotes y {ast} asistencias"
                    if ask_blocks and blk is not None:
                        s += f" y {blk} tapones"
                    if opp:
                        s += f" ante {opp}"
                    if ts:
                        s += f" con {_fmt_pct(ts)} de true shooting"
                    sentences.append(s + ".")

        avg_pts = averages.get("points", output.get("avg_points"))
        avg_reb = averages.get("rebounds", output.get("avg_rebounds"))
        avg_ast = averages.get("assists", output.get("avg_assists"))
        avg_ts = averages.get("ts_pct", output.get("avg_ts_pct"))
        if avg_pts is not None and (ask_recent or not sentences):
            if language == "en":
                s = f"Across his recent games he is averaging {_fmt_num(avg_pts)} points"
                if avg_reb is not None:
                    s += f", {_fmt_num(avg_reb)} rebounds"
                if avg_ast is not None:
                    s += f", and {_fmt_num(avg_ast)} assists"
                if avg_ts is not None:
                    s += f" with {_fmt_pct(avg_ts)} true shooting"
                sentences.append(s + ".")
            else:
                s = f"En sus partidos recientes promedia {_fmt_num(avg_pts)} puntos"
                if avg_reb is not None:
                    s += f", {_fmt_num(avg_reb)} rebotes"
                if avg_ast is not None:
                    s += f" y {_fmt_num(avg_ast)} asistencias"
                if avg_ts is not None:
                    s += f" con {_fmt_pct(avg_ts)} de true shooting"
                sentences.append(s + ".")

        return " ".join(sentences)

    def _render_compare_players(self, output: dict[str, Any], language: str) -> str:
        pa = output.get("player_a")
        pb = output.get("player_b")
        if not (isinstance(pa, dict) and isinstance(pb, dict)):
            plist = output.get("players") or []
            if len(plist) >= 2 and isinstance(plist[0], dict) and isinstance(plist[1], dict):
                pa, pb = plist[0], plist[1]
            else:
                return ""

        def _extract_stats(p: dict[str, Any]) -> tuple[str, Any, Any, Any, Any]:
            avg = p.get("averages") if isinstance(p.get("averages"), dict) else p
            name = p.get("player_name") or p.get("name") or ""
            pts = avg.get("points", p.get("avg_points", p.get("points")))
            reb = avg.get("rebounds", p.get("avg_rebounds", p.get("rebounds")))
            ast = avg.get("assists", p.get("avg_assists", p.get("assists")))
            ts = avg.get("ts_pct", p.get("avg_ts_pct", p.get("ts_pct")))
            return str(name), pts, reb, ast, ts

        na, pts_a, reb_a, ast_a, ts_a = _extract_stats(pa)
        nb, pts_b, reb_b, ast_b, ts_b = _extract_stats(pb)
        if not na or not nb:
            return ""

        if language == "en":
            s1 = f"{na} is putting up {_fmt_num(pts_a)} points, {_fmt_num(reb_a)} rebounds, and {_fmt_num(ast_a)} assists"
            if ts_a is not None:
                s1 += f" on {_fmt_pct(ts_a)} true shooting"
            s2 = f"Meanwhile, {nb} has {_fmt_num(pts_b)} points, {_fmt_num(reb_b)} rebounds, and {_fmt_num(ast_b)} assists"
            if ts_b is not None:
                s2 += f" on {_fmt_pct(ts_b)} true shooting"
            return f"{s1}. {s2}."

        s1 = f"{na} registra {_fmt_num(pts_a)} puntos, {_fmt_num(reb_a)} rebotes y {_fmt_num(ast_a)} asistencias"
        if ts_a is not None:
            s1 += f" con {_fmt_pct(ts_a)} de true shooting"
        s2 = f"Por su parte, {nb} suma {_fmt_num(pts_b)} puntos, {_fmt_num(reb_b)} rebotes y {_fmt_num(ast_b)} asistencias"
        if ts_b is not None:
            s2 += f" con {_fmt_pct(ts_b)} de true shooting"
        return f"{s1}. {s2}."

    def _render_team_analytics(self, output: dict[str, Any], language: str) -> str:
        data = (
            output.get("analytics")
            or output.get("team_analytics")
            or (output.get("team") if isinstance(output.get("team"), dict) else None)
            or output
        )
        if not isinstance(data, dict) or "ortg" not in data:
            return ""

        name = data.get("team_name") or data.get("team", "")
        wins = data.get("wins")
        losses = data.get("losses")
        ortg = data.get("ortg")
        drtg = data.get("drtg")
        net_rtg = data.get("net_rtg")
        pace = data.get("pace")
        streak = data.get("streak")

        if language == "en":
            s = f"{name} sit at {wins} wins and {losses} losses with an offensive rating of {_fmt_num(ortg)}, a defensive rating of {_fmt_num(drtg)}, and a net rating of {_fmt_num(net_rtg)}."
            if pace is not None:
                s += f" They play at a {_fmt_num(pace)} pace"
                if streak:
                    s += f" and are on a {streak} streak"
                s += "."
            return s

        s = f"{name} marchan con {wins} victorias y {losses} derrotas, con un rating ofensivo de {_fmt_num(ortg)}, defensivo de {_fmt_num(drtg)} y net rating de {_fmt_num(net_rtg)}."
        if pace is not None:
            s += f" Juegan a un ritmo de {_fmt_num(pace)}"
            if streak:
                s += f" y llevan una racha de {streak}"
            s += "."
        return s

    def _render_standings(self, output: dict[str, Any], language: str) -> str:
        rows = output.get("standings") or output.get("teams") or []
        if not isinstance(rows, list) or not rows:
            return ""

        top = [r for r in rows[:3] if isinstance(r, dict)]
        if not top:
            return ""

        entries: list[str] = []
        for r in top:
            name = r.get("team_name") or r.get("team", "")
            wins = r.get("wins")
            losses = r.get("losses")
            net = r.get("net_rtg")
            if language == "en":
                item = f"{name} at {wins} and {losses}"
                if net is not None:
                    item += f" with a {_fmt_num(net)} net rating"
            else:
                item = f"{name} con {wins} victorias y {losses} derrotas"
                if net is not None:
                    item += f" y {_fmt_num(net)} de net rating"
            entries.append(item)

        if language == "en":
            return f"At the top of the standings are {', '.join(entries)}."
        return f"En lo más alto de la clasificación están {', '.join(entries)}."

    def _render_season_leaders(self, output: dict[str, Any], language: str) -> str:
        leaders = output.get("leaders") or []
        if not isinstance(leaders, list) or not leaders:
            return ""

        category = str(output.get("category") or "points").lower()
        cat_labels_es = {
            "points": "puntos por partido",
            "rebounds": "rebotes por partido",
            "assists": "asistencias por partido",
            "three_pointers": "triples por partido",
            "blocks": "tapones por partido",
            "steals": "robos por partido",
            "fg_pct": "porcentaje de tiros de campo",
            "fg3_pct": "porcentaje de triples",
            "per": "eficiencia PER",
        }
        cat_labels_en = {
            "points": "points per game",
            "rebounds": "rebounds per game",
            "assists": "assists per game",
            "three_pointers": "three-pointers per game",
            "blocks": "blocks per game",
            "steals": "steals per game",
            "fg_pct": "field goal percentage",
            "fg3_pct": "three-point percentage",
            "per": "PER",
        }
        label = (cat_labels_en if language == "en" else cat_labels_es).get(
            category, category.replace("_", " ")
        )

        top = [item for item in leaders[:3] if isinstance(item, dict)]
        if not top:
            return ""

        def _fmt_entry(item: dict[str, Any]) -> str:
            name = str(item.get("player_name") or "").strip()
            team = str(item.get("team") or "").strip()
            val = str(item.get("display_value") or _fmt_num(item.get("stat_value"))).strip()
            if language == "en":
                team_part = f" of {team}" if team else ""
                return f"{name}{team_part} at {val}"
            team_part = f" de {team}" if team else ""
            return f"{name}{team_part} con {val}"

        entries = [_fmt_entry(item) for item in top]
        if language == "en":
            if len(entries) == 1:
                return f"Leading the NBA in {label} this season is {entries[0]}."
            if len(entries) == 2:
                return f"Leading the NBA in {label} this season is {entries[0]}, followed by {entries[1]}."
            return (
                f"Leading the NBA in {label} this season is {entries[0]}, "
                f"followed by {entries[1]} and {entries[2]}."
            )

        if len(entries) == 1:
            return f"En {label} esta temporada lidera {entries[0]}."
        if len(entries) == 2:
            return f"En {label} esta temporada lidera {entries[0]}, seguido por {entries[1]}."
        return (
            f"En {label} esta temporada lidera {entries[0]}, "
            f"seguido por {entries[1]} y {entries[2]}."
        )

    def _render_upcoming_schedule(self, output: dict[str, Any], language: str) -> str:
        games = output.get("games") or []
        if not isinstance(games, list) or not games:
            return ""

        team = str(output.get("team") or "").strip()
        top_games = [g for g in games[:3] if isinstance(g, dict)]
        if not top_games:
            return ""

        def _fmt_game(g: dict[str, Any], include_details: bool = True) -> str:
            away = str(g.get("away_team_name") or g.get("away_team") or "").strip()
            home = str(g.get("home_team_name") or g.get("home_team") or "").strip()
            g_date = str(g.get("game_date") or "").strip()
            tipoff = str(g.get("tipoff_label") or "").strip()
            broadcast = str(g.get("broadcast") or "").strip()
            if language == "en":
                s = f"{away} at {home}"
                if g_date:
                    s += f" on {g_date}"
                if include_details and tipoff:
                    s += f" ({tipoff})"
                if include_details and broadcast:
                    s += f" on {broadcast}"
                return s
            s = f"{away} ante {home}"
            if g_date:
                s += f" el {g_date}"
            if include_details and tipoff:
                s += f" ({tipoff})"
            if include_details and broadcast:
                s += f" por {broadcast}"
            return s

        if team:
            first_str = _fmt_game(top_games[0], include_details=True)
            if len(top_games) >= 2:
                second_str = _fmt_game(top_games[1], include_details=False)
                if language == "en":
                    return f"Next up for {team} is {first_str}, followed by {second_str}."
                return f"El próximo partido de {team} es {first_str}, y después jugarán {second_str}."
            if language == "en":
                return f"Next up for {team} is {first_str}."
            return f"El próximo partido de {team} es {first_str}."

        matchups = [_fmt_game(g, include_details=(idx == 0)) for idx, g in enumerate(top_games)]
        if language == "en":
            if len(matchups) == 1:
                return f"Coming up on the NBA schedule is {matchups[0]}."
            joined = ", ".join(matchups[:-1]) + f", and {matchups[-1]}"
            return f"Coming up on the NBA schedule: {joined}."

        if len(matchups) == 1:
            return f"En el próximo calendario de la NBA destaca {matchups[0]}."
        joined = ", ".join(matchups[:-1]) + f" y {matchups[-1]}"
        return f"En el próximo calendario de la NBA destacan {joined}."

    def _render_clutch(self, output: dict[str, Any], language: str) -> str:
        events = output.get("events") or output.get("plays") or []
        game = self._extract_game_dict(output)
        run = output.get("decisive_run") if isinstance(output.get("decisive_run"), dict) else None
        if not events and not game and not run:
            return ""

        sentences: list[str] = []
        if game:
            away = game.get("away_team_name") or game.get("away_team", "")
            home = game.get("home_team_name") or game.get("home_team", "")
            a_sc = game.get("away_score")
            h_sc = game.get("home_score")
            if a_sc is not None and h_sc is not None:
                if language == "en":
                    sentences.append(
                        f"In the closing stretch between {away} and {home}, the final score was {away} {a_sc}, {home} {h_sc}."
                    )
                else:
                    sentences.append(
                        f"En el cierre entre {away} y {home}, el marcador final fue {away} {a_sc}, {home} {h_sc}."
                    )

        if run and run.get("points_for") is not None and run.get("points_against") is not None:
            r_team = run.get("team", "")
            p_for = run["points_for"]
            p_against = run["points_against"]
            if language == "en":
                sentences.append(
                    f"{r_team} sealed the game with a decisive {p_for} to {p_against} run."
                )
            else:
                sentences.append(
                    f"{r_team} sentenció el partido con un parcial decisivo de {p_for} a {p_against}."
                )

        scoring = [
            e
            for e in events
            if isinstance(e, dict) and e.get("description")
        ]
        if scoring:
            key_plays = scoring[-2:] if not run else scoring[-1:]
            for ev in key_plays:
                clock = ev.get("clock", "")
                desc = str(ev.get("description", "")).strip().rstrip(".")
                if clock:
                    if language == "en":
                        sentences.append(f"With {clock} left, {desc}.")
                    else:
                        sentences.append(f"Con {clock} por jugar, {desc}.")
                else:
                    sentences.append(f"{desc}.")

        return " ".join(sentences)

    def _render_rag(self, output: dict[str, Any], language: str) -> str:
        hits = output.get("hits") or output.get("results") or output.get("documents") or []
        if not isinstance(hits, list) or not hits:
            return ""

        top = hits[0]
        if not isinstance(top, dict):
            return ""

        title = str(top.get("title") or "").strip().rstrip(".")
        snippet = str(top.get("snippet") or top.get("text") or "").strip()
        if not snippet and not title:
            return ""

        if snippet:
            # Keep first 2-3 clean sentences from snippet without clipping injury status
            sents = re.split(r"(?<=[.!?])\s+", snippet)
            body = " ".join(sents[:3]).strip()
            if title and any(
                kw in title.upper() and kw not in body.upper()
                for kw in ("PROBABLE", "OUT", "QUESTIONABLE")
            ):
                body = f"{title}. {body}"
            if language == "en":
                return f"According to the latest NBA report, {body}"
            return f"Según el último reporte de la NBA, {body}"
        return f"{title}."

    async def stream_response(
        self,
        messages: list[dict[str, Any]],
        tool_results: list[ToolCallRecord],
        *,
        language: str = "es",
        resolved_entities: ResolvedEntities | None = None,
    ) -> AsyncIterator[str]:
        user_text = _latest_user_message(messages)
        text = self._synthesize_from_tools(
            user_text=user_text,
            tool_results=tool_results,
            language=language,
            resolved_entities=resolved_entities,
        )
        # Yield small word-group chunks to exercise sentence-level streaming TTS end-to-end
        tokens = text.split(" ")
        chunk_size = 3
        for idx in range(0, len(tokens), chunk_size):
            piece = " ".join(tokens[idx : idx + chunk_size])
            if idx + chunk_size < len(tokens):
                piece += " "
            yield piece


def create_llm_provider(
    settings: Settings, *, allow_tools: bool = True
) -> LLMProvider:
    """Instantiate the configured LLM provider."""
    provider = settings.llm_provider
    if provider == "mock":
        return MockLLMProvider(allow_tools=allow_tools)
    if provider == "groq":
        return OpenAICompatLLMProvider(
            name="groq",
            base_url=GROQ_OPENAI_BASE_URL,
            model=settings.groq_model,
            api_key=settings.groq_api_key,
            allow_tools=allow_tools,
        )
    if provider == "gemini":
        return OpenAICompatLLMProvider(
            name="gemini",
            base_url=GEMINI_OPENAI_BASE_URL,
            model=settings.gemini_model,
            api_key=settings.gemini_api_key,
            allow_tools=allow_tools,
        )
    if provider == "ollama":
        return OpenAICompatLLMProvider(
            name="ollama",
            base_url=settings.ollama_base_url,
            model=settings.ollama_model,
            api_key="",
            allow_tools=allow_tools,
        )
    if provider == "openai":
        return OpenAICompatLLMProvider(
            name="openai",
            base_url=settings.openai_base_url,
            model=settings.openai_model,
            api_key=settings.openai_api_key,
            allow_tools=allow_tools,
        )
    raise ValueError(f"Unsupported llm_provider: {provider!r}")
