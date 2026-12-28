<p align="center">
  <img src="docs/brand/daimiel-logo.png" width="96" alt="Daimiel — NBA Morning Voice Agent logo">
</p>

<h1 align="center">Daimiel</h1>

<p align="center">
  <a href="https://github.com/pceba/Daimiel/actions/workflows/ci.yml"><img src="https://github.com/pceba/Daimiel/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
</p>

<p align="center">
  A real-time, voice-first <strong>NBA Morning Briefing &amp; Conversational AI Agent</strong> built on a <strong>$0/month production stack</strong> — combining live same-day ESPN NBA data, embedded <strong>DuckDB</strong> SQL analytics, <strong>Hybrid RAG</strong> (BM25 + dense vectors + RRF), <strong>WebSocket sentence-level audio streaming</strong>, mid-turn <strong>barge-in memory truncation</strong>, deterministic <strong>numeric grounding verification</strong>, and a <strong>37-case × 4-variant evaluation suite</strong>.
</p>

<p align="center">
  <img src="docs/screenshots/studio.png" width="49%" alt="Daimiel Light Voice Studio — Audio-reactive Basketball Orb, 4-Chapter Morning Program and Live NBA Scoreboard">
  <img src="docs/screenshots/inspector.png" width="49%" alt="Daimiel Engineering Inspector — Latency Waterfall, Entity Resolution, DuckDB Tool Calls and Numeric Grounding Verifier">
</p>

No opaque agent frameworks (pure Python + Pydantic + FastAPI + DuckDB + vanilla Web Audio). Every component is modular, measurable, and covered by **104 automated `pytest` tests** and GitHub Actions CI.

---

## Highlights

- **HappyRobot-Inspired Light Voice Studio (Desktop + Installable PWA)**: Clean light-mode voice interface with an **audio-reactive 3D Basketball Orb** + **18-bar live audio equalizer** (`Web Audio API AnalyserNode`), dynamic **Ambient Team Tint** per NBA franchise, subtle architectural **NBA half-court blueprint background**, **Focus Mode (`F`)**, Apple Music-style **Lyrics subtitles + clickable follow-up chips**, playback speed (`1× / 1.15× / 1.25×`) & replay controls, interactive **4-chapter Morning Program** with Watchlist & tone presets, **3-tab right sidebar (`Partidos | Clasificación | Líderes`)** with official logos, 5-game W/L form dots, `Auto · 60s` live refresh with score flash, and mobile **installable PWA** (`manifest.webmanifest`, `sw.js`, `safe-area` layout).
- **Bilingual Broadcast Voice & Pronunciation Normalizer**: Native **Gemini TTS** (`gemini-2.5-flash-preview-tts`, voices like `Charon`, `Fenrir`, `Puck`, `Kore`, `Aoede`) + `$0` **Microsoft Multilingual Neural** (`en-US-AndrewMultilingualNeural`, `Brian`, `Ava`) + deterministic NBA speech normalizer (`BOS → Boston`, `TS% → porcentaje de tiro real`, `OT → prórroga`) so NBA player & team names sound crisp in Spanish and English.
- **Full-Season NBA Knowledge ($0, No API Key)**: Live ESPN ETL (`sync_nba.py`) syncing same-day live/final/scheduled games, 5-day box scores, **90 full-season leaders across 9 categories**, **upcoming 3-day schedule**, **Playoff/Play-In standings** (`GB`, home/away splits), clutch play-by-play, injuries, and **ESPN + CBS NBA RSS feeds** into DuckDB + Hybrid RAG.
- **Real Analytical Depth (Not a Chatbot Wrapper)**:
  - DuckDB window-function views (`v_player_rolling_5`) computing 5-game rolling averages, season baselines, and Z-score form deltas.
  - Dean Oliver **Four Factors** decomposition (`v_game_four_factors`: `eFG%`, `TOV%`, `ORB%`, `FTr`) explaining *why* a team won.
  - Deterministic **clutch decisive run detector** from play-by-play data.
  - **Game Excitement Index (GEI)** storyline ranker with favorite-team boosting.
- **Hybrid RAG over Unstructured NBA Context**: Combines pure-Python **BM25** lexical search with dense cosine vectors (`HashProjection` default / optional `fastembed` ONNX) fused via **Reciprocal Rank Fusion (RRF, `k=60`)** to answer injury, quote, and recap questions alongside SQL stats.
- **Deterministic NBA Entity Resolver**: Maps all 30 franchises (ES/EN aliases with uppercase collision guards), star nicknames (*Wemby*, *SGA*, *Joker*, *Greek Freak*, *Steph*), STT typos (`difflib`), Spanish imperative guards (*"Dame el resumen..."* never triggers Damian Lillard), and multi-turn / enclitic coreference (*"¿Y cómo tiró él?"*, *"Compáralo con Steph"*).
- **Dynamic Model Catalog & Multi-Provider Support (`Conectar IA`)**: Switch in 1 click from the UI (or `.env`) between **Google Gemini** (`gemini-helium`, `gemini-3-flash-preview`, `gemini-3.1-pro-preview`, `gemini-2.5-pro/flash`, plus live `/models` discovery), **Groq Free Tier**, **OpenAI**, **Local Ollama**, or deterministic **Mock** mode. Includes `reasoning_effort="low"`, `<think>` tag stripping, and automatic retry with exponential backoff.
- **Voice Engineering & Grounding Guardrails**:
  - **Dynamic Roster Biasing** for Whisper STT (injects last night's active NBA roster into the Whisper `prompt`).
  - **Numeric Grounding Verifier** checking every emitted statistic against tool outputs (0 tolerance on box-score integers, ≤1.5% on floats/percentages) + **Voice Style Sanitizer** (zero markdown/tables/URLs in spoken text).
  - **Slide-Over Engineering Inspector**: Latency Waterfall (`VAD → STT → Entity Resolve → Tools → LLM TTFT → TTS → TTFA`), Tool Call JSON, Grounding status, `$0.00` vs. enterprise Unit Economics, and Eval Ablation results.

---

## Architecture

```mermaid
flowchart TD
    subgraph Ingest ["Live NBA ETL & Analytical Warehouse ($0)"]
        ESPN["ESPN Public NBA JSON\n(same-day scoreboard, box scores,\nplay-by-play, standings, injuries, recaps)"] --> ETL["sync_nba.py\n(Pydantic validation + retry/backoff)"]
        Snap["snapshot_builder.py\n(pinned snapshot for CI & evals)"] -.-> DDB
        ETL --> DDB[("DuckDB Warehouse\n(games, player_box_scores,\nteam_analytics, play_by_play,\nSQL views: Four Factors & Rolling 5)")]
        ETL --> RAG["Hybrid RAG Index\n(BM25 + Dense/FastEmbed + RRF)"]
        DDB --> Briefing["MorningBriefingService\n(90s grounded script + cached MP3)"]
        RAG --> Briefing
    end

    subgraph Runtime ["FastAPI Streaming Voice Server (REST + WebSocket)"]
        UI["Light Voice-First Studio\n(Audio-Reactive Basketball Orb,\nRight Scoreboard Sidebar w/ Logos,\nConectar IA Modal, Inspector Drawer)"] <-->|WS audio/events| VAD["VoiceActivityDetector\n(RMS / Silero ONNX)"]
        VAD --> STT["STTProvider\n(Browser Speech / Groq Whisper\n+ Dynamic Roster Biasing)"]
        STT --> ER["NBAEntityResolver\n(30 teams, nicknames, STT fuzzy,\nES/EN multi-turn coreference)"]
        ER --> Agent["NBAVoiceAgent (streaming)\nOpenAI-compat: Gemini | Groq | OpenAI | Ollama | Mock"]
        Agent <--> Tools["NBAToolbox (11 deterministic tools)\nDuckDB SQL + Leaders + Schedule + Clutch PBP + Hybrid RAG"]
        Tools <--> DDB
        Tools <--> RAG
        Agent --> Chunker["Sentence Boundary Chunker\n+ Voice Style Sanitizer"]
        Chunker --> Verifier["Numeric Grounding Verifier"]
        Verifier --> TTS["TTSProvider (streaming)\nGemini TTS | edge-tts Multilingual | local | mock"]
        TTS -->|sentence audio chunks| UI
        Agent -.-> Telemetry[("TelemetryStore (JSONL)\nTTFA Waterfall + Unit Economics")]
    end

    Briefing -->|"instant cached playback"| UI
    Evals["evals/run_eval.py\n(37 cases × 4 ablations)"] --> Agent
```

---

## $0/Month Stack Options

Configure via the **`Conectar IA`** button in the UI or in `.env` (see [.env.example](.env.example)):

| Layer | Cloud Free Tier ($0) | 100% Local Offline ($0) | CI / Deterministic Mock ($0) |
| :--- | :--- | :--- | :--- |
| **NBA Data** | ESPN Public JSON (`sync_nba.py`) | Embedded **DuckDB** cache | Pinned `eval_snapshot.duckdb` |
| **RAG** | BM25 + local dense / `fastembed` | Same (CPU ONNX) | Deterministic BM25 + Hash Dense |
| **STT** | Browser `SpeechRecognition` or **Groq** `whisper-large-v3-turbo` | `faster-whisper` (CPU int8) | `MockSTTProvider` |
| **LLM** | **Google Gemini** (`gemini-3-flash-preview` / `gemini-helium` / `2.5`) or **Groq** (`llama-3.3-70b-versatile`) | **Ollama** (`qwen3.5:4b`, `gemma4`) | Data-driven `MockLLMProvider` |
| **TTS** | **Gemini TTS** (`Charon`, `Fenrir`, `Puck`, `Kore`, `Aoede`) or **`edge-tts`** (`en-US-AndrewMultilingualNeural`) | `kokoro-onnx` / `piper` hook | `MockTTSProvider` |

---

## Quantitative Evals & Architectural Ablations

Reproducible offline evaluation over **37 bilingual (ES/EN) cases** spanning 7 categories (`slate_recap`, `box_score`, `advanced_analytics`, `clutch_pbp`, `rag_injury_news`, `multi_turn_coref`, `abstention_trap`) against the pinned snapshot:

```bash
python -m evals.run_eval
```

Verified results from [reports/eval_report.md](reports/eval_report.md):

| Variant | Cases | Tool Acc | Entity Acc | Numeric Recall | Grounding Pass | Abstention F1 | Voice OK | P50 TTFA (ms) | P95 TTFA (ms) | P50 Total (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `llm_only_no_tools` | 37 | 8.1% | 31.1% | 3.6% | 0.0% | 0.0% | 100.0% | 0.2 | 0.3 | 0.5 |
| `tools_no_er_no_rag` | 37 | 46.0% | 41.9% | 52.7% | 100.0% | 57.1% | 100.0% | 12.9 | 29.3 | 15.1 |
| `tools_er_bm25_rag` | 37 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 7.5 | 27.2 | 9.2 |
| `full_pipeline_hybrid` | 37 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 9.5 | 32.4 | 12.2 |

**Key takeaway**: Removing deterministic Entity Resolution and Hybrid RAG cuts Tool Selection Accuracy from **100% → 46.0%** and Abstention F1 from **100% → 57.1%**, quantifying why structured pre-LLM entity/coreference resolution and hybrid retrieval are essential for reliable voice agents.

---

## Quickstart

### 1. Install

```bash
git clone https://github.com/pceba/Daimiel.git
cd Daimiel

python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -e ".[dev]"
```

### 2. Run the Voice Studio

```bash
nba-agent serve --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000**:
1. On first launch, the server automatically syncs the last 5 days of real NBA games (including today's live/final slate) from ESPN into `data/nba_live.duckdb`.
2. Click **`Escuchar resumen de hoy`** to hear the morning briefing in real neural Spanish/English audio (`edge-tts`, $0).
3. Click **`Conectar IA`** in the top bar to connect **Gemini**, **Groq**, **OpenAI**, or **Ollama local** (click **`Cargar modelos de mi API`** to auto-discover every model on your key).
4. Click **`Hablar con el agente`** for a hands-free voice call — tap the basketball orb or **`Interrumpir`** anytime for instant barge-in.
5. Click any game card in the right sidebar to get an immediate spoken breakdown, or open **`Inspector`** to view the Latency Waterfall, Tool Calls, Grounding Verifier, Unit Economics, and Eval Ablations.

### 3. CLI & Daily 07:00 AM Automation

```bash
# Sync live NBA games (including today) & pre-bake morning briefing audio
nba-agent sync --audio

# Generate or play cached morning briefing from terminal
nba-agent briefing --lang es --audio

# Interactive terminal REPL with latency & grounding telemetry
nba-agent chat --lang es

# Print copy-paste Windows Task Scheduler (schtasks) / cron commands for 07:00 AM pre-bake
nba-agent schedule-hint

# Run automated test suite (104 tests), linter, and evals
pytest -v
ruff check src evals tests
python -m evals.run_eval
```

### 4. Deploy to Cloud (Mobile PWA over HTTPS)

Daimiel includes production deployment configs for **Google Cloud Run** ([Dockerfile](Dockerfile), [deploy/cloudrun.md](deploy/cloudrun.md)) and **Render.com** ([render.yaml](render.yaml)) so you can open it from Chrome/Safari on mobile and tap **Install app** / **Add to Home Screen**:

```bash
# Google Cloud Run (europe-west1, WebSocket session affinity, scale-to-zero)
gcloud run deploy daimiel \
  --source . \
  --region europe-west1 \
  --allow-unauthenticated \
  --session-affinity \
  --min-instances 0 --max-instances 2
```

---

## Key Engineering Decisions

| Challenge | Solution |
| :--- | :--- |
| **Voice latency on reasoning models** | Sentence-level streaming TTS + `reasoning_effort="low"` on Gemini thinking models + `<think>` block stripping + cached pre-baked morning briefing. |
| **Gemini 3 / Helium tool-synthesis `400` errors** | Consolidated `system` instructions at index 0 and grounded tool outputs injected cleanly into the synthesis turn (avoiding synthetic `tool_calls` missing `thought_signature`), plus exponential backoff on transient `429/503`. |
| **Whisper mangling NBA player names** | Dynamic Roster Biasing (`providers/stt.py`) injects last night's active DuckDB roster into Whisper's `prompt` parameter. |
| **Mid-sentence user interruptions** | WebSocket `barge_in` cancels the active `asyncio.Event` task, clears queued browser audio, and truncates `SessionState` strictly to `spoken_sentences_completed`. |
| **DuckDB lifecycle safety on Windows** | Thread-safe `RLock` + transparent `_ensure_open()` reconnection inside `NBAWarehouse`, plus isolated live (`nba_live.duckdb`) vs. pinned eval (`eval_snapshot.duckdb`) databases. |

---

## Repository Structure

```text
Daimiel/
├── pyproject.toml                  # Dependencies, CLI entrypoint, pytest & ruff config
├── LICENSE                         # MIT License
├── .env.example                    # $0 provider presets (Gemini, Groq, Ollama, OpenAI, Mock)
├── .github/workflows/ci.yml        # Automated ruff + 104 pytest + 4-variant evals CI
├── Dockerfile                      # Production container for Google Cloud Run / Docker
├── render.yaml                     # Render.com free-tier Blueprint
├── deploy/
│   └── cloudrun.md                 # Cloud Run HTTPS + WebSocket deployment guide
├── docs/
│   ├── brand/                      # Daimiel brand mark (synced with web/icon-512.png)
│   └── screenshots/                # Light Voice Studio & Engineering Inspector captures
├── data/
│   ├── eval_snapshot.duckdb        # Pinned 28-game snapshot for deterministic CI & evals
│   ├── eval_corpus.jsonl           # 12 pinned recaps, injuries & tactical quotes
│   └── eval_set.jsonl              # 37 bilingual multi-turn evaluation cases
├── src/nba_voice_agent/
│   ├── config.py                   # Pydantic Settings (defaults: live DuckDB + Edge-TTS)
│   ├── schemas.py                  # Strict Pydantic domain, tool, voice & trace contracts
│   ├── warehouse.py                # Thread-safe self-healing DuckDB + SQL analytical views
│   ├── ingest/
│   │   ├── sync_nba.py             # Same-day live ESPN NBA public JSON ETL
│   │   └── snapshot_builder.py     # Deterministic eval snapshot builder
│   ├── retrieval.py                # Hybrid RAG: BM25 + Dense/FastEmbed + RRF
│   ├── entities.py                 # Deterministic NBA Entity Resolver & coreference
│   ├── profile_store.py            # Persistent UserProfile JSON store (favorites, watchlist, tone)
│   ├── tools.py                    # 11 OpenAI-schema deterministic NBA analytics/RAG tools
│   ├── verifier.py                 # Numeric Grounding Verifier + Voice Style Sanitizer
│   ├── telemetry.py                # JSONL trace store, P50/P95 waterfall & unit economics
│   ├── providers/
│   │   ├── vad.py                  # RMS / Silero ONNX endpointing VAD
│   │   ├── stt.py                  # Groq Whisper / faster-whisper + Roster Biasing
│   │   ├── tts.py                  # Gemini TTS + edge-tts Multilingual + NBA speech normalizer + Mock
│   │   └── llm.py                  # OpenAI-compat streaming (Gemini/Groq/OpenAI/Ollama) + Mock
│   ├── agent.py                    # Streaming voice orchestrator, chunker & barge-in state
│   ├── briefing.py                 # Grounded 90s morning briefing generator + disk cache
│   ├── server.py                   # FastAPI REST + WebSocket streaming voice server
│   └── cli.py                      # `nba-agent` CLI
├── web/                            # Zero-build Light Voice Studio UI + installable PWA (manifest, sw.js, icons)
├── evals/                          # Deterministic metrics & 4-variant ablation runner
├── reports/                        # Generated eval_summary.json & eval_report.md
└── tests/                          # 104 unit, WebSocket, server & eval tests
```

---

## License

[MIT](LICENSE)
