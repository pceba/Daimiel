"""NBA data ingestion package: deterministic evaluation snapshot builder and live ESPN ETL."""

from __future__ import annotations

from typing import Any

__all__ = ["build_eval_snapshot", "sync_nba_data"]


def __getattr__(name: str) -> Any:
    if name == "build_eval_snapshot":
        from nba_voice_agent.ingest.snapshot_builder import build_eval_snapshot

        return build_eval_snapshot
    if name == "sync_nba_data":
        from nba_voice_agent.ingest.sync_nba import sync_nba_data

        return sync_nba_data
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
