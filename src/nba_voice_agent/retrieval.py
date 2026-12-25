"""Hybrid RAG retrieval engine (BM25 + local/ONNX dense vectors + RRF fusion)."""

from __future__ import annotations

import hashlib
import json
import logging
import math
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Literal, Protocol, runtime_checkable

import numpy as np

from nba_voice_agent.schemas import CorpusDocument, RetrievalHit

logger = logging.getLogger(__name__)

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")

# Curated Spanish + English stopwords (preserves NBA-meaningful tokens like "out", "3", "ot")
STOPWORDS: frozenset[str] = frozenset(
    {
        # Spanish
        "a",
        "al",
        "algo",
        "ante",
        "asi",
        "como",
        "con",
        "contra",
        "cual",
        "cuando",
        "de",
        "del",
        "desde",
        "donde",
        "el",
        "ella",
        "ellas",
        "ellos",
        "en",
        "entre",
        "era",
        "es",
        "esa",
        "ese",
        "eso",
        "esta",
        "este",
        "esto",
        "fue",
        "fueron",
        "ha",
        "han",
        "hasta",
        "hay",
        "la",
        "las",
        "le",
        "les",
        "lo",
        "los",
        "mas",
        "me",
        "mi",
        "muy",
        "ni",
        "nos",
        "o",
        "para",
        "pero",
        "por",
        "porque",
        "que",
        "quien",
        "se",
        "ser",
        "si",
        "sin",
        "sobre",
        "son",
        "su",
        "sus",
        "tambien",
        "te",
        "tras",
        "tu",
        "un",
        "una",
        "unas",
        "uno",
        "unos",
        "y",
        "ya",
        # English
        "about",
        "after",
        "all",
        "also",
        "am",
        "an",
        "and",
        "any",
        "are",
        "as",
        "at",
        "be",
        "been",
        "before",
        "being",
        "between",
        "both",
        "but",
        "by",
        "can",
        "could",
        "did",
        "do",
        "does",
        "during",
        "each",
        "for",
        "from",
        "had",
        "has",
        "have",
        "he",
        "her",
        "here",
        "him",
        "his",
        "how",
        "i",
        "if",
        "in",
        "into",
        "is",
        "it",
        "its",
        "just",
        "more",
        "most",
        "my",
        "of",
        "on",
        "or",
        "our",
        "over",
        "she",
        "should",
        "so",
        "some",
        "such",
        "than",
        "that",
        "the",
        "their",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "those",
        "through",
        "to",
        "too",
        "under",
        "very",
        "was",
        "we",
        "were",
        "what",
        "when",
        "where",
        "which",
        "while",
        "who",
        "will",
        "with",
        "would",
        "you",
        "your",
    }
)


def normalize_text(text: str) -> str:
    """Lowercase and strip diacritics for accent-insensitive ES/EN matching."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def tokenize(text: str, remove_stopwords: bool = True) -> list[str]:
    """Tokenize normalized text into alphanumeric terms."""
    norm = normalize_text(text)
    tokens = _TOKEN_RE.findall(norm)
    if not remove_stopwords:
        return tokens
    return [tok for tok in tokens if tok not in STOPWORDS and len(tok) > 1 or tok.isdigit()]


@runtime_checkable
class EmbeddingBackend(Protocol):
    """Protocol for dense text embedding backends."""

    dim: int

    def embed(self, texts: list[str]) -> np.ndarray:
        """Return an L2-normalized float32 matrix of shape (len(texts), dim)."""
        ...


class HashProjectionEmbeddingBackend:
    """Deterministic $0 offline vectorizer using word + char 3/4-gram feature hashing.

    Produces L2-normalized 512-dim float32 vectors in <5ms with zero model downloads,
    supporting cross-lingual cognates, morphological variants, and STT spelling noise.
    """

    def __init__(self, dim: int = 512) -> None:
        self.dim = dim

    @staticmethod
    def _hash_feature(feature: str, dim: int) -> tuple[int, float, int, float]:
        digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
        val1 = int.from_bytes(digest[:4], "little")
        val2 = int.from_bytes(digest[4:], "little")
        idx1 = val1 % dim
        sign1 = 1.0 if ((val1 >> 31) & 1) == 0 else -1.0
        idx2 = val2 % dim
        sign2 = 1.0 if ((val2 >> 31) & 1) == 0 else -1.0
        return idx1, sign1, idx2, sign2

    def _embed_one(self, text: str) -> np.ndarray:
        vec = np.zeros(self.dim, dtype=np.float32)
        tokens = tokenize(text, remove_stopwords=True)
        if not tokens:
            tokens = tokenize(text, remove_stopwords=False)
        if not tokens:
            return vec

        # Word unigrams (strong semantic signal)
        for tok in tokens:
            idx1, sign1, idx2, sign2 = self._hash_feature(f"w:{tok}", self.dim)
            vec[idx1] += 2.0 * sign1
            vec[idx2] += 1.0 * sign2

            # Character 3-grams and 4-grams with word boundaries (morphological + typo resilience)
            padded = f"<{tok}>"
            if len(padded) >= 3:
                for i in range(len(padded) - 2):
                    g3 = padded[i : i + 3]
                    c1, s1, _, _ = self._hash_feature(f"c3:{g3}", self.dim)
                    vec[c1] += 0.9 * s1
            if len(padded) >= 4:
                for i in range(len(padded) - 3):
                    g4 = padded[i : i + 4]
                    c1, s1, _, _ = self._hash_feature(f"c4:{g4}", self.dim)
                    vec[c1] += 1.1 * s1

        # Word bigrams (phrase structure)
        for i in range(len(tokens) - 1):
            bg = f"b:{tokens[i]}_{tokens[i + 1]}"
            idx1, sign1, _, _ = self._hash_feature(bg, self.dim)
            vec[idx1] += 1.5 * sign1

        norm = float(np.linalg.norm(vec))
        if norm > 1e-12:
            vec /= norm
        return vec

    def embed(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        return np.vstack([self._embed_one(t) for t in texts]).astype(np.float32, copy=False)


class FastEmbedBackend:
    """Optional ONNX dense embedding backend powered by fastembed (BAAI/bge-small-en-v1.5)."""

    def __init__(self, model_name: str = "BAAI/bge-small-en-v1.5") -> None:
        try:
            from fastembed import TextEmbedding  # type: ignore[import-not-found]
        except ImportError as exc:
            raise ImportError(
                "fastembed is not installed. Install optional extra `local-embeddings` "
                "or use the default HashProjectionEmbeddingBackend."
            ) from exc
        self._model = TextEmbedding(model_name=model_name)
        probe = next(iter(self._model.embed(["probe"])))
        self.dim = int(len(probe))

    def embed(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        matrix = np.asarray(list(self._model.embed(texts)), dtype=np.float32)
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        norms = np.maximum(norms, 1e-12)
        return matrix / norms


def load_corpus_jsonl(path: Path | str) -> list[CorpusDocument]:
    """Load CorpusDocument records from a JSONL file."""
    file_path = Path(path)
    if not file_path.exists():
        return []
    docs: list[CorpusDocument] = []
    with file_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            raw = line.strip()
            if not raw:
                continue
            docs.append(CorpusDocument.model_validate(json.loads(raw)))
    return docs


class HybridRetriever:
    """Hybrid BM25 + Dense Vector retriever with Reciprocal Rank Fusion (RRF)."""

    def __init__(
        self,
        documents: list[CorpusDocument] | Path | str | None = None,
        *,
        corpus_path: Path | str | None = None,
        embedding_backend: EmbeddingBackend | None = None,
        use_fastembed: bool = False,
        k1: float = 1.5,
        b: float = 0.75,
        rrf_k: int = 60,
    ) -> None:
        self.k1 = k1
        self.b = b
        self.rrf_k = rrf_k

        if embedding_backend is not None:
            self.backend: EmbeddingBackend = embedding_backend
        elif use_fastembed:
            try:
                self.backend = FastEmbedBackend()
            except ImportError:
                logger.warning(
                    "fastembed requested but not installed; falling back to local "
                    "HashProjectionEmbeddingBackend."
                )
                self.backend = HashProjectionEmbeddingBackend()
        else:
            self.backend = HashProjectionEmbeddingBackend()

        if isinstance(documents, (Path, str)):
            loaded_docs = load_corpus_jsonl(documents)
        elif documents is not None:
            loaded_docs = list(documents)
        elif corpus_path is not None:
            loaded_docs = load_corpus_jsonl(corpus_path)
        else:
            loaded_docs = []

        self.documents: list[CorpusDocument] = []
        self._doc_tf: list[dict[str, float]] = []
        self._doc_lengths: np.ndarray = np.zeros(0, dtype=np.float64)
        self._avgdl: float = 1.0
        self._idf: dict[str, float] = {}
        self._doc_embeddings: np.ndarray = np.zeros((0, self.backend.dim), dtype=np.float32)

        self._build_index(loaded_docs)

    @classmethod
    def from_jsonl(
        cls,
        path: Path | str,
        *,
        embedding_backend: EmbeddingBackend | None = None,
        use_fastembed: bool = False,
        k1: float = 1.5,
        b: float = 0.75,
        rrf_k: int = 60,
    ) -> HybridRetriever:
        """Build a HybridRetriever directly from a JSONL corpus file."""
        return cls(
            corpus_path=path,
            embedding_backend=embedding_backend,
            use_fastembed=use_fastembed,
            k1=k1,
            b=b,
            rrf_k=rrf_k,
        )

    def __len__(self) -> int:
        return len(self.documents)

    def _build_index(self, docs: list[CorpusDocument]) -> None:
        self.documents = docs
        n_docs = len(docs)
        if n_docs == 0:
            self._doc_tf = []
            self._doc_lengths = np.zeros(0, dtype=np.float64)
            self._avgdl = 1.0
            self._idf = {}
            self._doc_embeddings = np.zeros((0, self.backend.dim), dtype=np.float32)
            return

        doc_tf: list[dict[str, float]] = []
        doc_freq: Counter[str] = Counter()
        lengths = np.zeros(n_docs, dtype=np.float64)
        embed_texts: list[str] = []

        for idx, doc in enumerate(docs):
            tf: dict[str, float] = {}

            def _add_weighted(tokens: list[str], weight: float) -> None:
                for tok in tokens:
                    tf[tok] = tf.get(tok, 0.0) + weight

            _add_weighted(tokenize(doc.text), 1.0)
            _add_weighted(tokenize(doc.title), 2.5)
            _add_weighted(tokenize(" ".join(doc.teams)), 3.0)
            _add_weighted(tokenize(" ".join(doc.players)), 3.0)
            _add_weighted(tokenize(doc.doc_type), 1.5)

            doc_tf.append(tf)
            lengths[idx] = sum(tf.values())
            for term in tf:
                doc_freq[term] += 1

            # Compose rich dense representation boosting title, teams, and players
            embed_texts.append(
                f"{doc.title}. {doc.title}. "
                f"Teams: {' '.join(doc.teams)}. "
                f"Players: {' '.join(doc.players)}. "
                f"Type: {doc.doc_type}. "
                f"{doc.text}"
            )

        self._doc_tf = doc_tf
        self._doc_lengths = lengths
        self._avgdl = float(np.mean(lengths)) if float(np.mean(lengths)) > 0 else 1.0
        self._idf = {
            term: math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5))
            for term, df in doc_freq.items()
        }
        self._doc_embeddings = self.backend.embed(embed_texts)

    def _bm25_scores(self, query_tokens: list[str], candidate_indices: list[int]) -> dict[int, float]:
        if not query_tokens or not candidate_indices:
            return {idx: 0.0 for idx in candidate_indices}

        q_counts = Counter(query_tokens)
        scores: dict[int, float] = {}
        k1 = self.k1
        b = self.b
        avgdl = self._avgdl

        for idx in candidate_indices:
            tf_map = self._doc_tf[idx]
            dl = float(self._doc_lengths[idx])
            denom_norm = k1 * (1.0 - b + b * (dl / avgdl))
            total = 0.0
            for term, q_mult in q_counts.items():
                tf = tf_map.get(term, 0.0)
                if tf <= 0.0:
                    continue
                idf = self._idf.get(term, 0.0)
                total += q_mult * idf * ((tf * (k1 + 1.0)) / (tf + denom_norm))
            scores[idx] = total
        return scores

    def _dense_scores(self, query: str, candidate_indices: list[int]) -> dict[int, float]:
        if not query.strip() or not candidate_indices:
            return {idx: 0.0 for idx in candidate_indices}

        q_vec = self.backend.embed([query])[0]
        sub_matrix = self._doc_embeddings[candidate_indices]
        sims = sub_matrix @ q_vec
        return {idx: float(sims[pos]) for pos, idx in enumerate(candidate_indices)}

    @staticmethod
    def _extract_snippet(doc: CorpusDocument, query_tokens: list[str], max_chars: int = 260) -> str:
        text = " ".join(doc.text.split())
        if len(text) <= max_chars:
            return text

        sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(text) if s.strip()]
        if not sentences:
            return text[: max_chars - 3].rstrip() + "..."

        q_set = set(query_tokens)
        best_idx = 0
        best_overlap = -1
        for i, sent in enumerate(sentences):
            s_tokens = set(tokenize(sent))
            overlap = len(q_set & s_tokens)
            if overlap > best_overlap:
                best_overlap = overlap
                best_idx = i

        snippet = sentences[best_idx]
        if best_idx + 1 < len(sentences) and len(snippet) + 1 + len(sentences[best_idx + 1]) <= max_chars:
            snippet = f"{snippet} {sentences[best_idx + 1]}"

        if len(snippet) > max_chars:
            trimmed = snippet[: max_chars - 3].rsplit(" ", 1)[0].rstrip(",;:")
            return f"{trimmed}..."
        return snippet

    def search(
        self,
        query: str,
        top_k: int = 4,
        mode: Literal["hybrid", "bm25", "dense"] = "hybrid",
        team_filter: str | None = None,
        doc_type: str | None = None,
    ) -> list[RetrievalHit]:
        """Search the corpus using BM25, dense embeddings, or Reciprocal Rank Fusion."""
        if not self.documents or top_k <= 0:
            return []

        team_upper = team_filter.strip().upper() if team_filter else None
        doc_type_lower = doc_type.strip().lower() if doc_type else None

        candidates: list[int] = []
        for idx, doc in enumerate(self.documents):
            if team_upper and team_upper not in {t.upper() for t in doc.teams}:
                continue
            if doc_type_lower and doc.doc_type.lower() != doc_type_lower:
                continue
            candidates.append(idx)

        if not candidates:
            return []

        query_tokens = tokenize(query)
        bm25_map = self._bm25_scores(query_tokens, candidates)
        dense_map = self._dense_scores(query, candidates)

        # Build ranked lists for RRF
        bm25_ranked = sorted(
            [i for i in candidates if bm25_map[i] > 0.0],
            key=lambda i: (bm25_map[i], dense_map[i], self.documents[i].doc_id),
            reverse=True,
        )
        dense_ranked = sorted(
            [i for i in candidates if dense_map[i] > 0.0],
            key=lambda i: (dense_map[i], bm25_map[i], self.documents[i].doc_id),
            reverse=True,
        )

        rrf_map: dict[int, float] = {i: 0.0 for i in candidates}
        if mode == "hybrid":
            for rank, idx in enumerate(bm25_ranked, start=1):
                rrf_map[idx] += 1.0 / (self.rrf_k + rank)
            for rank, idx in enumerate(dense_ranked, start=1):
                rrf_map[idx] += 1.0 / (self.rrf_k + rank)
            ordered = sorted(
                [i for i in candidates if rrf_map[i] > 0.0],
                key=lambda i: (rrf_map[i], bm25_map[i], dense_map[i]),
                reverse=True,
            )
        elif mode == "bm25":
            for rank, idx in enumerate(bm25_ranked, start=1):
                rrf_map[idx] = 1.0 / (self.rrf_k + rank)
            ordered = bm25_ranked
        elif mode == "dense":
            for rank, idx in enumerate(dense_ranked, start=1):
                rrf_map[idx] = 1.0 / (self.rrf_k + rank)
            ordered = dense_ranked
        else:
            raise ValueError(f"Unsupported retrieval mode: {mode!r}")

        hits: list[RetrievalHit] = []
        for idx in ordered[:top_k]:
            doc = self.documents[idx]
            hits.append(
                RetrievalHit(
                    doc_id=doc.doc_id,
                    doc_type=doc.doc_type,
                    title=doc.title,
                    snippet=self._extract_snippet(doc, query_tokens),
                    teams=list(doc.teams),
                    players=list(doc.players),
                    bm25_score=round(bm25_map[idx], 6),
                    dense_score=round(dense_map[idx], 6),
                    rrf_score=round(rrf_map[idx], 6),
                )
            )
        return hits
