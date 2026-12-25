"""Unit and integration tests for HybridRetriever (BM25 + Dense + RRF)."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import pytest

from nba_voice_agent.retrieval import HybridRetriever
from nba_voice_agent.schemas import RetrievalHit

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CORPUS_PATH = PROJECT_ROOT / "data" / "eval_corpus.jsonl"


@pytest.fixture(scope="module")
def retriever() -> HybridRetriever:
    return HybridRetriever.from_jsonl(CORPUS_PATH)


def test_corpus_loads_all_documents(retriever: HybridRetriever) -> None:
    assert len(retriever) == 12
    doc_types = {doc.doc_type for doc in retriever.documents}
    assert doc_types == {"recap", "injury", "news"}


@pytest.mark.parametrize("mode", ["bm25", "dense", "hybrid"])
def test_bm25_dense_hybrid_modes_return_ranked_hits(
    retriever: HybridRetriever,
    mode: Literal["bm25", "dense", "hybrid"],
) -> None:
    hits = retriever.search("Tatum Celtics overtime Knicks", top_k=4, mode=mode)
    assert len(hits) > 0
    assert all(isinstance(h, RetrievalHit) for h in hits)
    assert all(h.snippet.strip() for h in hits)
    assert hits[0].doc_id == "recap_bos_nyk_20261223"

    if mode == "bm25":
        assert all(h.bm25_score > 0.0 for h in hits)
    elif mode == "dense":
        assert all(h.dense_score > 0.0 for h in hits)
    else:
        assert all(h.rrf_score > 0.0 for h in hits)


def test_team_filter_phi(retriever: HybridRetriever) -> None:
    hits = retriever.search("Embiid Bucks Sixers game", top_k=6, team_filter="PHI")
    assert len(hits) >= 2
    assert all("PHI" in h.teams for h in hits)


def test_doc_type_filter_injury(retriever: HybridRetriever) -> None:
    hits = retriever.search("knee calf plantar status", top_k=6, doc_type="injury")
    assert len(hits) == 3
    assert all(h.doc_type == "injury" for h in hits)


def test_combined_team_and_doc_type_filter(retriever: HybridRetriever) -> None:
    hits = retriever.search(
        "status next game",
        top_k=4,
        team_filter="BOS",
        doc_type="injury",
    )
    assert len(hits) == 1
    assert hits[0].doc_id == "injury_porzingis_20261223"


def test_embiid_injury_query_ranks_knee_swelling_first(retriever: HybridRetriever) -> None:
    hits = retriever.search("Why did Joel Embiid sit out with knee swelling?", top_k=4)
    assert len(hits) > 0
    assert hits[0].doc_id == "injury_embiid_20261223"
    assert "knee" in hits[0].title.lower() or "knee" in hits[0].snippet.lower()


def test_porzingis_query_ranks_porzingis_doc_first(retriever: HybridRetriever) -> None:
    hits = retriever.search("Kristaps Porzingis calf injury status probable", top_k=4)
    assert len(hits) > 0
    assert hits[0].doc_id == "injury_porzingis_20261223"


def test_lakers_perimeter_defense_quote_ranks_first(retriever: HybridRetriever) -> None:
    hits = retriever.search(
        "JJ Redick Lakers perimeter defense quote Jokic Murray pick and roll",
        top_k=4,
    )
    assert len(hits) > 0
    assert hits[0].doc_id == "news_lakers_perimeter_def_20261223"


def test_wembanyama_rim_protection_quote_ranks_first(retriever: HybridRetriever) -> None:
    hits = retriever.search(
        "Wembanyama quote on rim protection blocks against Thunder",
        top_k=4,
    )
    assert len(hits) > 0
    assert hits[0].doc_id == "news_wemby_rim_protection_20261223"


def test_empty_and_nonsense_query_behavior(retriever: HybridRetriever) -> None:
    assert retriever.search("", top_k=4) == []
    assert retriever.search("   ", top_k=4) == []
    assert retriever.search("Tatum", top_k=0) == []
    assert retriever.search("zzzzqqqqxxxx1234", top_k=4, mode="bm25") == []
    assert retriever.search("Tatum", top_k=4, team_filter="ZZZ") == []


@pytest.mark.parametrize("mode", ["hybrid", "bm25", "dense"])
def test_rrf_score_monotonicity(
    retriever: HybridRetriever,
    mode: Literal["hybrid", "bm25", "dense"],
) -> None:
    hits = retriever.search("points assists three-point shooting win", top_k=6, mode=mode)
    assert len(hits) >= 3
    scores = [h.rrf_score for h in hits]
    assert all(s > 0.0 for s in scores)
    assert all(scores[i] >= scores[i + 1] for i in range(len(scores) - 1))
