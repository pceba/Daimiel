# NBA Morning Voice Agent

A real-time streaming **Voice & Conversational AI Agent** specialized in the NBA — designed to deliver a personalized 90-second morning briefing and answer live follow-up questions with verified box scores, DuckDB SQL analytics, clutch play-by-play runs, and Hybrid RAG over injury reports and game recaps on a **$0/month stack**.

Built in pure Python (zero opaque agent frameworks) with strict Pydantic contracts, WebSocket sentence-level audio streaming, mid-turn *barge-in* memory truncation, deterministic numeric grounding verification, latency waterfall telemetry, and a reproducible 37-case quantitative evaluation suite.

---

## Architecture

```mermaid
flowchart TD
    subgraph MorningBatch ["Morning Batch Pipeline (07:00 AM / CLI sync)"]
        ESPN["ESPN Public NBA JSON\n(scoreboard, box scores, play-by-play,\ninjuries, standings, recaps)"] --> ETL["sync_nba.py\n(Pydantic + retry/backoff)"]
        Snap["Pinned Snapshot Builder\n(CI / offline deterministic mode)"] --> DDB
        ETL --> DDB[("DuckDB Warehouse\n(games, player_box_scores,\nteam_analytics, play_by_play,\nSQL views: Four Factors & Rolling 5)")]
        ETL --> RAG["Hybrid RAG Index\n(BM25 + Dense/FastEmbed + RRF)"]
        DDB --> PreBake["MorningBriefingService\n(90s grounded script + cached audio)"]
        RAG --> PreBake
    end

    subgraph Realtime ["FastAPI Streaming Voice Server (WebSocket + REST)"]
        UI["Broadcast Studio Web UI\n(AudioWorklet/MediaRecorder + Barge-in\n+ Latency Waterfall + Evals Tab)"] <-->|WS audio & JSON events| VAD["VoiceActivityDetector\n(RMS/Silero ONNX endpointing)"]
        VAD --> STT["STTProvider\n(Groq Whisper / faster-whisper / Mock\n+ Dynamic Roster Biasing)"]
        STT --> Resolver["NBAEntityResolver\n(30 teams, nicknames, STT fuzzy,\nmulti-turn ES/EN coreference)"]
        Resolver --> Agent["NBAVoiceAgent (streaming loop)\nLLMProvider: Groq | Gemini | Ollama | Mock"]
        Agent <--> Tools["NBAToolbox (9 deterministic tools)\nSQL Analytics + Clutch PBP + Hybrid RAG"]
        Tools <--> DDB
        Tools <--> RAG
        Agent --> Chunker["Sentence Boundary Chunker\n+ Voice Style Sanitizer"]
        Chunker --> Verifier["Numeric Grounding Verifier\n(0-tol ints, 1.5% floats/pcts)"]
        Verifier --> TTS["TTSProvider (streaming)\nedge-tts | kokoro/piper | mock"]
        TTS -->|sentence audio chunks| UI
        Agent -.-> Telemetry[("TelemetryStore (JSONL)\nTTFA Waterfall + Unit Economics")]
    end

    PreBake -->|"<100ms cached playback"| UI
    Evals["evals/run_eval.py\n(37 cases × 4 ablations)"] --> Agent
```

---

## Key AI Engineering Highlights

1. **Streaming Voice Pipeline with Barge-In & Memory Truncation**
   - Sentence-level streaming (`server.py` WebSocket `/ws/voice/{session_id}` + `web/app.js` audio queue): sentence 0 starts playing immediately while the LLM streams the remaining sentences.
   - Mid-turn **barge-in** (`{"type": "barge_in", "spoken_sentences_completed": k}`): cancels the active `asyncio.Event` task, clears queued browser audio, and truncates assistant memory in `SessionState` strictly to what the user actually heard.
2. **Dynamic Roster Biasing for Speech-to-Text (`providers/stt.py`)**
   - Automatically extracts the active player roster from last night's DuckDB slate and injects it into Whisper's `prompt` parameter so multilingual STT avoids mangling NBA surnames (*Wembanyama*, *Antetokounmpo*, *Gilgeous-Alexander*, *Doncic*).
3. **Structured DuckDB Analytics + Unstructured Hybrid RAG**
   - **DuckDB** (`warehouse.py`) runs real analytical SQL views: 5-game rolling windows (`v_player_rolling_5` with season baseline deltas & Z-scores), Dean Oliver **Four Factors** decomposition (`v_game_four_factors`), deterministic **clutch decisive run detection**, and **Game Excitement Index (GEI)** storyline ranking with favorite-team boosting.
   - **Hybrid RAG** (`retrieval.py`) fuses BM25 lexical search with dense cosine vectors via **Reciprocal Rank Fusion (RRF)** (`k=60`) over injury reports, game recaps, and post-game quotes (optional `fastembed` ONNX plugin).
4. **Deterministic NBA Entity Resolver (`entities.py`)**
   - Resolves all 30 franchises (ES/EN aliases with uppercase guards for colliding words like Spanish `por`/`mil`), star nicknames (`Wemby`, `SGA`, `Joker`, `Greek Freak`), STT typos (`difflib`), Spanish imperative guards (`"Dame el resumen"` never triggers Damian Lillard), and multi-turn/enclitic coreference (`"¿Y cómo tiró él?"`, `"Compáralo con Steph"`).
5. **Numeric Grounding Verifier & Voice Style Sanitizer (`verifier.py`)**
   - Cross-checks every number emitted by the agent against tool outputs (strict integer matching, 1.5% tolerance on floats/percentages with ratio↔percentage awareness) and enforces spoken-language formatting (no markdown tables, bullets, headers, or URLs).
6. **Observability & Unit Economics (`telemetry.py`)**
   - Logs per-turn latency breakdowns (`VAD`, `STT`, `Entity Resolve`, `Tools`, `LLM TTFT`, `TTS First Chunk`, `TTFA`, `Total`) and contrasts `$0.00` actual spend on the free stack against projected enterprise spend per 1,000 turns (GPT-4o + Whisper + ElevenLabs).

---

## $0/Month Stack Options

Switch seamlessly via `.env` (see [.env.example](.env.example)):

| Layer | Cloud Free Tier ($0, Fastest) | 100% Local Offline ($0) | CI / Deterministic Mock ($0) |
| :--- | :--- | :--- | :--- |
| **NBA Data** | ESPN Public JSON (`sync_nba.py`) | Cached in **DuckDB** | Pinned `eval_snapshot.duckdb` |
| **RAG** | `BM25` + local dense / `fastembed` | Same (CPU ONNX) | Deterministic BM25 + Hash Dense |
| **STT** | **Groq** `whisper-large-v3-turbo` | `faster-whisper` (CPU int8) | `MockSTTProvider` |
| **LLM** | **Groq** `llama-3.3-70b-versatile` or **Gemini 2.5 Flash** | **Ollama** `qwen2.5:7b` | Data-driven `MockLLMProvider` |
| **TTS** | **`edge-tts`** (`es-ES-AlvaroNeural` / `en-US-AndrewNeural`) | `kokoro-onnx` / `piper` hook | `MockTTSProvider` |

---

## Quantitative Evals & Ablations

Run the full 37-case deterministic evaluation suite (spanning 7 categories: `slate_recap`, `box_score`, `advanced_analytics`, `clutch_pbp`, `rag_injury_news`, `multi_turn_coref`, and `abstention_trap` in Spanish & English) across 4 architectural ablations:

```bash
python -m evals.run_eval
```

Latest verified results from [reports/eval_report.md](reports/eval_report.md):

| Variant | Cases | Tool Acc | Entity Acc | Numeric Recall | Grounding Pass | Abstention F1 | Voice OK | P50 TTFA (ms) | P95 TTFA (ms) | P50 Total (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `llm_only_no_tools` | 37 | 8.1% | 31.1% | 3.6% | 0.0% | 0.0% | 100.0% | 0.2 | 0.3 | 0.5 |
| `tools_no_er_no_rag` | 37 | 46.0% | 41.9% | 52.7% | 100.0% | 57.1% | 100.0% | 12.9 | 29.3 | 15.1 |
| `tools_er_bm25_rag` | 37 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 7.5 | 27.2 | 9.2 |
| `full_pipeline_hybrid` | 37 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 9.5 | 32.4 | 12.2 |

> **Why these ablations matter**: Removing Entity Resolution + Hybrid RAG drops Tool Accuracy from **100% → 46%** and Abstention F1 from **100% → 57.1%**, proving quantitatively why deterministic entity/coreference resolution and RAG matter before the LLM even speaks.

---

## Quickstart

```bash
# 1. Create virtualenv & install
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"

# 2. (Optional) Configure free live voice/LLM keys in .env
cp .env.example .env

# 3. Launch the Broadcast Studio UI + WebSocket Server
nba-agent serve --host 127.0.0.1 --port 8000
# Open http://127.0.0.1:8000
```

### Useful CLI Commands

```bash
# Sync real NBA games, play-by-play, injuries & standings from ESPN ($0, no API key)
nba-agent sync

# Pre-bake your 90s morning briefing with neural audio (cached on disk)
nba-agent briefing --lang es --audio

# Interactive terminal chat with latency waterfall & grounding badges
nba-agent chat --lang es

# Print copy-paste Windows Task Scheduler / cron setup for 07:00 AM daily pre-bake
nba-agent schedule-hint

# Run automated tests (98 tests) & linter
pytest -v
ruff check src evals tests
```

---

## Project Layout

```text
ai-engineering-project/
├── pyproject.toml
├── .env.example
├── data/
│   ├── eval_snapshot.duckdb        # Pinned 28-game NBA snapshot (DuckDB)
│   ├── eval_corpus.jsonl           # 12 recaps, injuries & tactical quotes
│   └── eval_set.jsonl              # 37 bilingual multi-turn eval cases
├── src/nba_voice_agent/
│   ├── config.py                   # Pydantic Settings ($0 presets)
│   ├── schemas.py                  # Strict Pydantic domain, tool & trace contracts
│   ├── warehouse.py                # DuckDB warehouse + SQL analytical views
│   ├── ingest/
│   │   ├── snapshot_builder.py     # Deterministic snapshot builder
│   │   └── sync_nba.py             # Live ESPN NBA public JSON ETL
│   ├── retrieval.py                # Hybrid RAG (BM25 + Dense/FastEmbed + RRF)
│   ├── entities.py                 # Entity Resolver (teams, nicknames, coreference)
│   ├── tools.py                    # 9 OpenAI-schema deterministic tools
│   ├── verifier.py                 # Numeric Grounding Verifier + Voice Sanitizer
│   ├── telemetry.py                # Trace store + latency waterfall + unit economics
│   ├── providers/
│   │   ├── vad.py                  # RMS / Silero ONNX endpointing VAD
│   │   ├── stt.py                  # Groq Whisper / faster-whisper + Roster Biasing
│   │   ├── tts.py                  # edge-tts streaming / local / mock
│   │   └── llm.py                  # OpenAI-compat (Groq/Gemini/Ollama) + Mock
│   ├── agent.py                    # Streaming orchestrator + sentence chunking + barge-in
│   ├── briefing.py                 # Cached 90s morning briefing generator
│   ├── server.py                   # FastAPI REST + WebSocket streaming server
│   └── cli.py                      # nba-agent CLI
├── web/                            # Zero-build Broadcast Studio Web UI
├── evals/                          # Deterministic metrics + 4-variant ablation runner
├── reports/                        # Generated eval_summary.json & eval_report.md
└── tests/                          # 98 automated unit, WebSocket & eval tests
```
