"""Command-line interface (`nba-agent`) for snapshots, live sync, briefings, chat, and serving."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from nba_voice_agent.agent import NBAVoiceAgent
from nba_voice_agent.briefing import MorningBriefingService
from nba_voice_agent.config import PROJECT_ROOT, Settings, get_settings
from nba_voice_agent.ingest import build_eval_snapshot, sync_nba_data
from nba_voice_agent.retrieval import HybridRetriever
from nba_voice_agent.warehouse import NBAWarehouse


def _cmd_snapshot(args: argparse.Namespace, settings: Settings) -> int:
    db_path = Path(args.db_path) if args.db_path else settings.db_path
    corpus_path = Path(args.corpus_path) if args.corpus_path else settings.corpus_path
    counts = build_eval_snapshot(db_path=db_path, corpus_path=corpus_path)
    print(
        json.dumps(
            {
                "status": "ok",
                "db_path": str(db_path),
                "corpus_path": str(corpus_path),
                "counts": counts,
            },
            indent=2,
        )
    )
    return 0


def _cmd_sync(args: argparse.Namespace, settings: Settings) -> int:
    dates = [args.date] if args.date else None
    counts = sync_nba_data(
        db_path=settings.db_path,
        corpus_path=settings.corpus_path,
        dates=dates,
    )
    print("Live ESPN sync complete:")
    print(json.dumps(counts, indent=2))

    # Pre-bake morning briefing right after sync so morning loads return in <10ms
    with NBAWarehouse(settings.db_path, read_only=True) as warehouse:
        retriever = HybridRetriever.from_jsonl(settings.corpus_path)
        service = MorningBriefingService(settings, warehouse, retriever)
        briefing, _ = asyncio.run(
            service.generate_briefing(
                game_date=args.date,
                language=settings.language,
                with_audio=args.audio,
                force_refresh=True,
            )
        )
    print(
        f"\nPre-baked morning briefing ({briefing.briefing_date}, {briefing.language}) "
        f"| grounding={'PASS' if briefing.grounding.passed else 'FAIL'}"
    )
    if briefing.audio_path:
        print(f"Cached audio: {briefing.audio_path}")
    return 0


def _cmd_briefing(args: argparse.Namespace, settings: Settings) -> int:
    lang = args.lang or settings.language
    with NBAWarehouse(settings.db_path, read_only=True) as warehouse:
        retriever = HybridRetriever.from_jsonl(settings.corpus_path)
        service = MorningBriefingService(settings, warehouse, retriever)
        briefing, was_cached = asyncio.run(
            service.generate_briefing(
                game_date=args.date,
                language=lang,
                with_audio=args.audio,
                force_refresh=args.refresh,
            )
        )

    badge = "GROUNDED" if briefing.grounding.passed else "UNVERIFIED"
    cache_label = "CACHE HIT (<10ms)" if was_cached else "FRESHLY GENERATED"
    print(
        f"=== NBA Morning Briefing [{briefing.briefing_date} | {briefing.language.upper()}] "
        f"| {cache_label} | [{badge}] ==="
    )
    print(briefing.script)
    print(f"\nGrounding: {briefing.grounding.summary}")
    if briefing.audio_path:
        print(f"Audio:     {briefing.audio_path}")
    return 0


def _cmd_chat(args: argparse.Namespace, settings: Settings) -> int:
    lang = args.lang or settings.language
    session_id = "cli-session"

    with NBAWarehouse(settings.db_path, read_only=True) as warehouse:
        retriever = HybridRetriever.from_jsonl(settings.corpus_path)
        agent = NBAVoiceAgent(settings, warehouse, retriever)

        print(
            f"NBA Voice Agent REPL (lang={lang}, llm={agent.llm_provider.name}, "
            f"db={settings.db_path.name})"
        )
        print("Type a question, '/reset' to clear memory, '/barge N' to truncate, or 'quit'.\n")

        while True:
            try:
                user_input = input("you> ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\nBye!")
                break

            if not user_input:
                continue
            if user_input.lower() in {"quit", "exit", "/quit", "/exit"}:
                print("Bye!")
                break
            if user_input.lower() == "/reset":
                agent.reset_session(session_id)
                print("[session reset]\n")
                continue
            if user_input.lower().startswith("/barge "):
                parts = user_input.split()
                n = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 1
                truncated = agent.handle_barge_in(session_id, n)
                print(f"[barge-in truncated memory]: {truncated}\n")
                continue

            resp = asyncio.run(
                agent.run_turn(
                    user_input,
                    session_id=session_id,
                    language=lang,
                    with_audio=False,
                )
            )
            lat = resp.trace.latency
            g = resp.trace.grounding
            badge = "GROUNDED" if g.passed else f"UNVERIFIED:{g.unverified_numbers}"
            tools_used = [tc.tool_name for tc in resp.trace.tool_calls]

            print(f"\nagent> {resp.answer}")
            print(
                f"  [{badge}] tools={tools_used} | "
                f"ER={lat.entity_resolve_ms:.1f}ms tools={lat.tools_ms:.1f}ms "
                f"TTFT={lat.llm_ttft_ms:.1f}ms verify={lat.verifier_ms:.1f}ms "
                f"TTFA={lat.ttfa_ms:.1f}ms total={lat.total_ms:.1f}ms | "
                f"cost=${resp.trace.economics.actual_cost_usd:.4f}\n"
            )
    return 0


def _cmd_serve(args: argparse.Namespace, _settings: Settings) -> int:
    import uvicorn  # noqa: PLC0415

    uvicorn.run(
        "nba_voice_agent.server:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
    )
    return 0


def _cmd_schedule_hint(_args: argparse.Namespace, settings: Settings) -> int:
    python_exe = sys.executable
    proj = PROJECT_ROOT
    lang = settings.language

    print("=== $0 Daily 07:00 AM Pre-Bake Schedule Hints ===\n")
    print("1) Windows Task Scheduler (PowerShell / cmd):")
    print(
        f'schtasks /Create /SC DAILY /ST 07:00 /TN "NBA_Morning_Briefing" '
        f'/TR "\\"{python_exe}\\" -m nba_voice_agent.cli sync --audio" /F'
    )
    print("\n   (Or pre-bake briefing from current DB without live sync:)")
    print(
        f'schtasks /Create /SC DAILY /ST 07:00 /TN "NBA_Morning_Briefing" '
        f'/TR "\\"{python_exe}\\" -m nba_voice_agent.cli briefing --lang {lang} --audio --refresh" /F'
    )
    print("\n2) Linux / macOS cron (`crontab -e`):")
    print(
        f"0 7 * * * cd {proj} && {python_exe} -m nba_voice_agent.cli sync --audio "
        f">> {proj}/data/briefings/cron.log 2>&1"
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nba-agent",
        description="NBA Morning Voice Agent CLI ($0 streaming voice & DuckDB analytics).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_snap = sub.add_parser("snapshot", help="Build deterministic DuckDB & RAG eval snapshot.")
    p_snap.add_argument("--db-path", type=str, default=None, help="Override DuckDB destination.")
    p_snap.add_argument("--corpus-path", type=str, default=None, help="Override JSONL corpus path.")

    p_sync = sub.add_parser("sync", help="Sync live ESPN NBA data and pre-bake morning briefing.")
    p_sync.add_argument("--date", type=str, default=None, help="Optional date (YYYY-MM-DD).")
    p_sync.add_argument("--audio", action="store_true", help="Also synthesize cached briefing audio.")

    p_brief = sub.add_parser("briefing", help="Generate or print cached morning briefing.")
    p_brief.add_argument("--lang", choices=["es", "en"], default=None, help="Briefing language.")
    p_brief.add_argument("--date", type=str, default=None, help="Optional game date (YYYY-MM-DD).")
    p_brief.add_argument("--audio", action="store_true", help="Synthesize/load briefing audio.")
    p_brief.add_argument("--refresh", action="store_true", help="Force regeneration bypassing cache.")

    p_chat = sub.add_parser("chat", help="Interactive terminal REPL with latency & grounding telemetry.")
    p_chat.add_argument("--lang", choices=["es", "en"], default=None, help="Conversation language.")

    p_serve = sub.add_parser("serve", help="Launch FastAPI + WebSocket voice server via uvicorn.")
    p_serve.add_argument("--host", type=str, default="127.0.0.1", help="Bind host.")
    p_serve.add_argument("--port", type=int, default=8000, help="Bind port.")
    p_serve.add_argument("--reload", action="store_true", help="Enable auto-reload.")

    sub.add_parser("schedule-hint", help="Print Windows schtasks & cron commands for 07:00 AM pre-bake.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    settings = get_settings()

    dispatch = {
        "snapshot": _cmd_snapshot,
        "sync": _cmd_sync,
        "briefing": _cmd_briefing,
        "chat": _cmd_chat,
        "serve": _cmd_serve,
        "schedule-hint": _cmd_schedule_hint,
    }
    handler = dispatch[args.command]
    return handler(args, settings)


if __name__ == "__main__":
    raise SystemExit(main())
