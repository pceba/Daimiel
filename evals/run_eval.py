"""Reproducible offline evaluation and 4-way architectural ablation runner."""

from __future__ import annotations

import argparse
import asyncio
import json
import tempfile
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from evals.metrics import (
    _percentile,
    aggregate_suite,
    evaluate_case_result,
    format_ablation_markdown,
)
from nba_voice_agent.agent import NBAVoiceAgent
from nba_voice_agent.config import PROJECT_ROOT, Settings
from nba_voice_agent.providers.llm import MockLLMProvider
from nba_voice_agent.providers.stt import MockSTTProvider
from nba_voice_agent.providers.tts import MockTTSProvider
from nba_voice_agent.retrieval import HybridRetriever
from nba_voice_agent.schemas import (
    EvalCase,
    EvalCaseResult,
    EvalSuiteSummary,
    TurnResponse,
)
from nba_voice_agent.telemetry import TelemetryStore
from nba_voice_agent.warehouse import NBAWarehouse

DEFAULT_EVAL_SET_PATH = PROJECT_ROOT / "data" / "eval_set.jsonl"
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "eval_snapshot.duckdb"
DEFAULT_CORPUS_PATH = PROJECT_ROOT / "data" / "eval_corpus.jsonl"
DEFAULT_OUT_DIR = PROJECT_ROOT / "reports"

CATEGORY_ORDER: tuple[str, ...] = (
    "slate_recap",
    "box_score",
    "advanced_analytics",
    "clutch_pbp",
    "rag_injury_news",
    "multi_turn_coref",
    "abstention_trap",
)


class AblationVariant(BaseModel):
    """Configuration for a single reproducible architectural ablation variant."""

    name: str
    description: str
    allow_tools: bool = True
    enable_entity_resolver: bool = True
    enable_rag: bool = True
    rag_mode: Literal["hybrid", "bm25", "dense"] = "hybrid"
    enable_verifier: bool = True


DEFAULT_VARIANTS: tuple[AblationVariant, ...] = (
    AblationVariant(
        name="llm_only_no_tools",
        description="LLM baseline without DuckDB analytics tools, entity resolution, or RAG.",
        allow_tools=False,
        enable_entity_resolver=False,
        enable_rag=False,
        rag_mode="hybrid",
        enable_verifier=True,
    ),
    AblationVariant(
        name="tools_no_er_no_rag",
        description="Structured DuckDB tools without Entity Resolution or RAG context.",
        allow_tools=True,
        enable_entity_resolver=False,
        enable_rag=False,
        rag_mode="hybrid",
        enable_verifier=True,
    ),
    AblationVariant(
        name="tools_er_bm25_rag",
        description="DuckDB tools + Entity Resolution + lexical BM25-only RAG.",
        allow_tools=True,
        enable_entity_resolver=True,
        enable_rag=True,
        rag_mode="bm25",
        enable_verifier=True,
    ),
    AblationVariant(
        name="full_pipeline_hybrid",
        description="Full pipeline: DuckDB tools + Entity Resolution + Hybrid (BM25+Dense RRF) RAG + Verifier.",
        allow_tools=True,
        enable_entity_resolver=True,
        enable_rag=True,
        rag_mode="hybrid",
        enable_verifier=True,
    ),
)

VARIANTS_BY_NAME: dict[str, AblationVariant] = {v.name: v for v in DEFAULT_VARIANTS}


def load_eval_cases(path: Path | str = DEFAULT_EVAL_SET_PATH) -> list[EvalCase]:
    """Load deterministic EvalCase records from a JSONL benchmark file."""
    eval_path = Path(path)
    if not eval_path.exists():
        raise FileNotFoundError(f"Evaluation dataset not found: {eval_path}")

    cases: list[EvalCase] = []
    with eval_path.open("r", encoding="utf-8") as fh:
        for line_no, raw_line in enumerate(fh, start=1):
            stripped = raw_line.strip()
            if not stripped:
                continue
            try:
                cases.append(EvalCase.model_validate(json.loads(stripped)))
            except Exception as exc:
                raise ValueError(
                    f"Invalid EvalCase JSON at {eval_path}:{line_no}: {exc}"
                ) from exc
    return cases


def resolve_variants(variant_names: Sequence[str] | None = None) -> list[AblationVariant]:
    """Resolve requested variant names (supporting comma-separated tokens) in order."""
    if not variant_names:
        return list(DEFAULT_VARIANTS)

    selected: list[AblationVariant] = []
    seen: set[str] = set()
    for raw in variant_names:
        for token in raw.split(","):
            name = token.strip()
            if not name or name in seen:
                continue
            if name not in VARIANTS_BY_NAME:
                valid = ", ".join(VARIANTS_BY_NAME)
                raise ValueError(
                    f"Unknown ablation variant {name!r}. Valid variants: {valid}"
                )
            selected.append(VARIANTS_BY_NAME[name])
            seen.add(name)

    if not selected:
        return list(DEFAULT_VARIANTS)
    return selected


def _build_eval_settings(
    *,
    db_path: Path,
    corpus_path: Path,
    trace_path: Path,
) -> Settings:
    """Create isolated deterministic Settings unaffected by local .env overrides."""
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        NBA_AGENT_LLM_PROVIDER="mock",
        NBA_AGENT_STT_PROVIDER="mock",
        NBA_AGENT_TTS_PROVIDER="mock",
        NBA_AGENT_LANGUAGE="es",
        NBA_AGENT_FAVORITE_TEAMS=["BOS", "LAL", "DEN"],
        NBA_AGENT_DB_PATH=db_path,
        NBA_AGENT_CORPUS_PATH=corpus_path,
        NBA_AGENT_TRACE_PATH=trace_path,
    )


async def run_variant(
    variant: AblationVariant,
    cases: Sequence[EvalCase],
    *,
    warehouse: NBAWarehouse,
    retriever: HybridRetriever,
    db_path: Path = DEFAULT_DB_PATH,
    corpus_path: Path = DEFAULT_CORPUS_PATH,
) -> EvalSuiteSummary:
    """Execute all eval cases sequentially for a single ablation variant with isolated telemetry."""
    with tempfile.TemporaryDirectory(prefix=f"nba_eval_{variant.name}_") as tmp_dir:
        tmp_trace_path = Path(tmp_dir) / f"{variant.name}_traces.jsonl"
        settings = _build_eval_settings(
            db_path=db_path,
            corpus_path=corpus_path,
            trace_path=tmp_trace_path,
        )
        telemetry = TelemetryStore(tmp_trace_path)
        llm_provider = MockLLMProvider(allow_tools=variant.allow_tools)
        agent = NBAVoiceAgent(
            settings=settings,
            warehouse=warehouse,
            retriever=retriever,
            llm_provider=llm_provider,
            stt_provider=MockSTTProvider(),
            tts_provider=MockTTSProvider(),
            telemetry=telemetry,
            enable_entity_resolver=variant.enable_entity_resolver,
            enable_rag=variant.enable_rag,
            enable_verifier=variant.enable_verifier,
            rag_mode=variant.rag_mode,
        )

        case_results: list[EvalCaseResult] = []
        for idx, case in enumerate(cases):
            session_id = f"eval_{variant.name}_{idx:03d}_{case.case_id}"
            agent.reset_session(session_id)
            final_response: TurnResponse | None = None
            for turn_text in case.turns:
                final_response = await agent.run_turn(
                    turn_text,
                    session_id=session_id,
                    with_audio=False,
                )
            agent.reset_session(session_id)
            if final_response is None:
                raise RuntimeError(
                    f"EvalCase {case.case_id!r} contains no turns to execute."
                )
            case_results.append(evaluate_case_result(case, final_response))

    return aggregate_suite(
        variant_name=variant.name,
        case_results=case_results,
        cases=list(cases),
    )


def _format_category_breakdown_markdown(summary: EvalSuiteSummary) -> str:
    """Build a per-category breakdown table for the target pipeline summary."""
    by_cat: dict[str, list[EvalCaseResult]] = {}
    for res in summary.cases:
        by_cat.setdefault(res.category, []).append(res)

    ordered_cats = [c for c in CATEGORY_ORDER if c in by_cat]
    for cat in sorted(by_cat):
        if cat not in ordered_cats:
            ordered_cats.append(cat)

    lines = [
        "| Category | Cases | Tool Acc | Entity Acc | Numeric Recall | Grounding Pass | Abstention Acc | Voice OK | P50 TTFA (ms) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for cat in ordered_cats:
        items = by_cat[cat]
        n = len(items)
        tool_acc = sum(r.tool_accuracy for r in items) / n
        ent_acc = sum(r.entity_accuracy for r in items) / n
        num_acc = sum(r.numeric_accuracy for r in items) / n
        ground_rate = sum(1.0 for r in items if r.grounding_passed) / n
        abs_rate = sum(1.0 for r in items if r.abstention_correct) / n
        voice_rate = sum(1.0 for r in items if r.voice_style_ok) / n
        p50_ttfa = _percentile([r.ttfa_ms for r in items], 50.0)
        lines.append(
            f"| {cat} | {n} | {tool_acc * 100:.1f}% | {ent_acc * 100:.1f}% "
            f"| {num_acc * 100:.1f}% | {ground_rate * 100:.1f}% "
            f"| {abs_rate * 100:.1f}% | {voice_rate * 100:.1f}% | {p50_ttfa:.1f} |"
        )
    return "\n".join(lines)


def _is_imperfect_case(result: EvalCaseResult) -> bool:
    return (
        result.tool_accuracy < 1.0
        or result.entity_accuracy < 1.0
        or result.numeric_accuracy < 1.0
        or (not result.grounding_passed)
        or (not result.abstention_correct)
        or (not result.voice_style_ok)
    )


def _format_failure_analysis_markdown(
    summary: EvalSuiteSummary,
    cases_by_id: dict[str, EvalCase],
) -> str:
    """List every non-1.0 case in the primary variant with transparent diagnostic details."""
    failures = [res for res in summary.cases if _is_imperfect_case(res)]
    if not failures:
        return (
            f"All **{summary.total_cases}/{summary.total_cases}** cases achieved 1.0 across "
            "tool selection, entity resolution, numeric/substring recall, grounding verification, "
            "abstention correctness, and spoken-style compliance."
        )

    lines = [
        f"Found **{len(failures)}/{summary.total_cases}** non-1.0 case(s) in `{summary.variant_name}`:",
        "",
        "| Case ID | Category | Failing Metrics | Expected Tools | Actual Tools | Answer Snippet |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for res in failures:
        case = cases_by_id.get(res.case_id)
        reasons: list[str] = []
        if res.tool_accuracy < 1.0:
            reasons.append(f"tool={res.tool_accuracy:.2f}")
        if res.entity_accuracy < 1.0:
            reasons.append(f"entity={res.entity_accuracy:.2f}")
        if res.numeric_accuracy < 1.0:
            reasons.append(f"numeric={res.numeric_accuracy:.2f}")
        if not res.grounding_passed:
            reasons.append("grounding=FAIL")
        if not res.abstention_correct:
            reasons.append("abstention=FAIL")
        if not res.voice_style_ok:
            reasons.append("voice_style=FAIL")

        exp_tools = ", ".join(case.expected_tools) if (case and case.expected_tools) else "none"
        act_tools = ", ".join(res.tools_called) if res.tools_called else "none"
        snippet = res.answer.replace("|", "/").replace("\n", " ").strip()
        if len(snippet) > 120:
            snippet = snippet[:117].rstrip() + "..."
        lines.append(
            f"| `{res.case_id}` | `{res.category}` | {', '.join(reasons)} "
            f"| `{exp_tools}` | `{act_tools}` | {snippet} |"
        )
    return "\n".join(lines)


def build_eval_report_markdown(
    summaries: Sequence[EvalSuiteSummary],
    cases: Sequence[EvalCase],
    *,
    generated_at_utc: str,
) -> str:
    """Build the full Markdown evaluation report with ablation, category, and failure sections."""
    cases_by_id = {c.case_id: c for c in cases}
    primary = next(
        (s for s in summaries if s.variant_name == "full_pipeline_hybrid"),
        summaries[-1] if summaries else None,
    )

    sections: list[str] = [
        "# NBA Voice Agent — Reproducible Evaluation & Ablation Report",
        "",
        f"- **Generated (UTC):** `{generated_at_utc}`",
        f"- **Dataset Size:** `{len(cases)}` benchmark cases across 7 NBA categories",
        f"- **Variants Evaluated:** `{len(summaries)}`",
        "- **Judge Cost:** `$0.00` (100% deterministic metrics; zero LLM-as-a-judge)",
        "",
        "## Executive Ablation Comparison",
        "",
        format_ablation_markdown(list(summaries)),
    ]

    if primary is not None:
        sections.extend(
            [
                "",
                f"## Category Breakdown (`{primary.variant_name}`)",
                "",
                _format_category_breakdown_markdown(primary),
                "",
                f"## Failure Analysis (`{primary.variant_name}`)",
                "",
                _format_failure_analysis_markdown(primary, cases_by_id),
            ]
        )

    return "\n".join(sections).strip() + "\n"


def write_eval_artifacts(
    summaries: Sequence[EvalSuiteSummary],
    cases: Sequence[EvalCase],
    out_dir: Path | str = DEFAULT_OUT_DIR,
    *,
    generated_at_utc: str | None = None,
) -> tuple[Path, Path]:
    """Write `eval_summary.json` and `eval_report.md` into `out_dir`."""
    output_dir = Path(out_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = generated_at_utc or datetime.now(UTC).isoformat()

    summary_payload = {
        "available": True,
        "generated_at_utc": timestamp,
        "dataset_size": len(cases),
        "variants": [summary.model_dump() for summary in summaries],
    }
    json_path = output_dir / "eval_summary.json"
    json_path.write_text(
        json.dumps(summary_payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    report_md = build_eval_report_markdown(
        summaries=summaries,
        cases=cases,
        generated_at_utc=timestamp,
    )
    md_path = output_dir / "eval_report.md"
    md_path.write_text(report_md, encoding="utf-8")
    return json_path, md_path


async def run_ablation_suite_async(
    *,
    eval_set_path: Path | str = DEFAULT_EVAL_SET_PATH,
    db_path: Path | str = DEFAULT_DB_PATH,
    corpus_path: Path | str = DEFAULT_CORPUS_PATH,
    out_dir: Path | str | None = None,
    variant_names: Sequence[str] | None = None,
    cases: Sequence[EvalCase] | None = None,
) -> list[EvalSuiteSummary]:
    """Run the reproducible ablation suite asynchronously and optionally write report artifacts."""
    resolved_db = Path(db_path)
    resolved_corpus = Path(corpus_path)
    eval_cases = list(cases) if cases is not None else load_eval_cases(eval_set_path)
    variants = resolve_variants(variant_names)

    retriever = HybridRetriever.from_jsonl(resolved_corpus)
    summaries: list[EvalSuiteSummary] = []

    with NBAWarehouse(resolved_db, read_only=True) as warehouse:
        for variant in variants:
            summary = await run_variant(
                variant=variant,
                cases=eval_cases,
                warehouse=warehouse,
                retriever=retriever,
                db_path=resolved_db,
                corpus_path=resolved_corpus,
            )
            summaries.append(summary)

    if out_dir is not None:
        write_eval_artifacts(summaries, eval_cases, out_dir=out_dir)

    return summaries


def run_ablation_suite(
    *,
    eval_set_path: Path | str = DEFAULT_EVAL_SET_PATH,
    db_path: Path | str = DEFAULT_DB_PATH,
    corpus_path: Path | str = DEFAULT_CORPUS_PATH,
    out_dir: Path | str | None = None,
    variant_names: Sequence[str] | None = None,
    cases: Sequence[EvalCase] | None = None,
) -> list[EvalSuiteSummary]:
    """Synchronous entrypoint to run the reproducible ablation suite."""
    return asyncio.run(
        run_ablation_suite_async(
            eval_set_path=eval_set_path,
            db_path=db_path,
            corpus_path=corpus_path,
            out_dir=out_dir,
            variant_names=variant_names,
            cases=cases,
        )
    )


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m evals.run_eval",
        description="Run reproducible NBA Voice Agent architectural ablation evaluations.",
    )
    parser.add_argument(
        "--eval-set",
        type=Path,
        default=DEFAULT_EVAL_SET_PATH,
        help="Path to the JSONL evaluation dataset (default: data/eval_set.jsonl).",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help="Directory where eval_summary.json and eval_report.md are written (default: reports/).",
    )
    parser.add_argument(
        "--variants",
        nargs="+",
        default=None,
        help=(
            "Optional subset of variants to run (space- or comma-separated). "
            f"Available: {', '.join(VARIANTS_BY_NAME)}"
        ),
    )
    parser.add_argument(
        "--db-path",
        type=Path,
        default=DEFAULT_DB_PATH,
        help="Path to the DuckDB snapshot (default: data/eval_snapshot.duckdb).",
    )
    parser.add_argument(
        "--corpus-path",
        type=Path,
        default=DEFAULT_CORPUS_PATH,
        help="Path to the JSONL RAG corpus (default: data/eval_corpus.jsonl).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for `python -m evals.run_eval`."""
    parser = _build_arg_parser()
    args = parser.parse_args(argv)

    summaries = run_ablation_suite(
        eval_set_path=args.eval_set,
        db_path=args.db_path,
        corpus_path=args.corpus_path,
        out_dir=args.out_dir,
        variant_names=args.variants,
    )
    print(format_ablation_markdown(summaries))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
