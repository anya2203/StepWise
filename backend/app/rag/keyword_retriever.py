from __future__ import annotations

import math
import re
from typing import Optional

from .schemas import CurriculumChunk

# Match compact algebraic expressions (e.g. b^2, 4ac, ax^2, d>0, a!=0, x=0) as well as words/numbers.
_MATH_TOKEN_RE = re.compile(
    r"[a-z]+\^\d+|[a-z0-9]+(?:!=|<=|>=|[=<>])[a-z0-9]+|[a-z0-9]+",
    flags=re.IGNORECASE,
)


def _normalize_math_symbols(text: str) -> str:
    """Normalize common Unicode mathematical symbols so keyword lookup matches ASCII queries."""
    replacements = {
        "²": "^2",
        "³": "^3",
        "−": "-",
        "–": "-",
        "—": "-",
        "×": "*",
        "·": "*",
        "≠": "!=",
        "≤": "<=",
        "≥": ">=",
        "√": " sqrt ",
        "±": " +- ",
    }
    normalized = text
    for src, dst in replacements.items():
        normalized = normalized.replace(src, dst)
    # Collapse spaces around binary comparison operators like "a != 0" -> "a!=0" and "D > 0" -> "D>0",
    # without gluing RHS exponent terms like "D = b^2" into "d=b^2".
    normalized = re.sub(
        r"\b([a-zA-Z0-9])\s*(!=|<=|>=|=|<|>)\s*([a-zA-Z0-9])(?!\^)\b",
        r"\1\2\3",
        normalized,
    )
    return normalized.lower()


def tokenize_math_text(text: str) -> list[str]:
    """
    Tokenize mathematical curriculum prose and expressions for BM25 keyword retrieval.
    Preserves algebraic tokens such as `b^2`, `4ac`, `ax^2`, `a!=0`, `d>0`, `d=0`, `d<0`,
    while also emitting sub-tokens for hyphenated or operator expressions.
    """
    if not text or not text.strip():
        return []
    normalized = _normalize_math_symbols(text)
    raw_tokens = _MATH_TOKEN_RE.findall(normalized)
    tokens: list[str] = []
    for tok in raw_tokens:
        tokens.append(tok)
        # Also emit clean word/symbol components for compound comparisons like "a!=0" -> "a", "0"
        if any(op in tok for op in ("!=", "<=", ">=", "=", "<", ">")):
            parts = [p for p in re.split(r"!=|<=|>=|=|<|>", tok) if p]
            tokens.extend(parts)
    return tokens


class BM25KeywordRetriever:
    """BM25Okapi keyword retriever over CurriculumChunk records."""

    def __init__(self, chunks: Optional[list[CurriculumChunk]] = None) -> None:
        self.chunks: list[CurriculumChunk] = list(chunks or [])
        self._tokenized_corpus: list[list[str]] = []
        self._bm25 = None

        if self.chunks:
            from rank_bm25 import BM25Okapi

            self._tokenized_corpus = [
                tokenize_math_text(f"{c.topic} {c.chunk_type} {c.content}")
                for c in self.chunks
            ]
            # BM25Okapi requires at least one non-empty token list to avoid division by zero.
            if any(self._tokenized_corpus):
                self._bm25 = BM25Okapi(self._tokenized_corpus)
                # Use Lucene-style strictly positive IDF: log(1 + (N - df + 0.5) / (df + 0.5))
                # so small corpora (N <= 2) or common math terms never collapse to zero/negative IDF.
                n_docs = len(self._tokenized_corpus)
                doc_freqs: dict[str, int] = {}
                for doc_tokens in self._tokenized_corpus:
                    for term in set(doc_tokens):
                        doc_freqs[term] = doc_freqs.get(term, 0) + 1
                self._bm25.idf = {
                    term: math.log(1.0 + (n_docs - freq + 0.5) / (freq + 0.5))
                    for term, freq in doc_freqs.items()
                }

    @property
    def is_empty(self) -> bool:
        return self._bm25 is None or len(self.chunks) == 0

    def search(
        self,
        query: str,
        *,
        top_k: int = 5,
        allowed_indices: Optional[set[int]] = None,
    ) -> list[tuple[int, float]]:
        """
        Return up to top_k (chunk_index, bm25_score) pairs with score > 0, sorted descending.
        """
        if self.is_empty or top_k <= 0:
            return []
        if allowed_indices is not None and len(allowed_indices) == 0:
            return []

        query_tokens = tokenize_math_text(query)
        if not query_tokens:
            return []

        scores = self._bm25.get_scores(query_tokens)
        scored_hits: list[tuple[int, float]] = []
        for idx, raw_score in enumerate(scores):
            if allowed_indices is not None and idx not in allowed_indices:
                continue
            score = float(raw_score)
            if score > 0.0:
                scored_hits.append((idx, score))

        scored_hits.sort(key=lambda item: (-item[1], item[0]))
        return scored_hits[:top_k]

