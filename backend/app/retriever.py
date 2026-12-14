"""Hybrid retrieval: BM25 + dense -> Reciprocal Rank Fusion -> Top-K, with a hard metadata filter."""

import math
import re
from collections import Counter
from typing import Any

import numpy as np

from .embeddings import Embedder
from .models import Clause

RRF_K = 60
_TOK = re.compile(r"[a-z0-9₹%]+")
_STOP = frozenset("a an the of or and for with to in on at is are be by from this that what which when how do does it as if".split())


def terms(text: str) -> list[str]:
    """Tokenize text into lowercased alphanumeric/currency terms excluding stopwords."""
    return [word for word in _TOK.findall(text.lower()) if word not in _STOP]


class BM25:
    """Okapi BM25 sparse scorer over tokenized policy clauses."""

    def __init__(self, docs: list[str], k1: float = 1.5, b: float = 0.75) -> None:
        self.tf: list[Counter[str]] = [Counter(terms(doc)) for doc in docs]
        self.dl = np.array([sum(t.values()) for t in self.tf], dtype=float)
        self.avg = float(self.dl.mean()) if len(self.dl) else 0.0
        self.k1 = k1
        self.b = b
        df = Counter(word for tf in self.tf for word in tf)
        doc_count = len(docs)
        self.idf: dict[str, float] = {
            word: math.log(1 + (doc_count - freq + 0.5) / (freq + 0.5))
            for word, freq in df.items()
        }

    def score(self, query: str) -> np.ndarray:
        """Compute BM25 scores for all indexed documents against a query."""
        scores = np.zeros(len(self.tf))
        query_terms = terms(query)
        for idx, tf in enumerate(self.tf):
            length_ratio = (self.dl[idx] / self.avg) if self.avg > 0 else 1.0
            length_norm = self.k1 * (1 - self.b + self.b * length_ratio)
            for word in query_terms:
                if word in tf:
                    scores[idx] += self.idf[word] * tf[word] * (self.k1 + 1) / (tf[word] + length_norm)
        return scores


class HybridRetriever:
    """Policy-isolated hybrid BM25 + dense vector retriever using Reciprocal Rank Fusion."""

    def __init__(self, clauses: list[Clause], embedder: Embedder) -> None:
        self.clauses = clauses
        self.emb = embedder
        texts = [f"{clause.header} {clause.text}" for clause in clauses]
        self.bm25 = BM25(texts)
        embedder.fit(texts)
        self.mat = embedder.embed(texts)
        self.pids = np.array([clause.policy_id for clause in clauses])
        self.by_id: dict[tuple[str, str], Clause] = {
            (clause.policy_id, clause.clause_id): clause for clause in clauses
        }

    def has_policy(self, policy_id: str) -> bool:
        """Return True if at least one clause is loaded for the policy."""
        return bool((self.pids == policy_id).any())

    def get(self, policy_id: str, clause_id: str) -> Clause | None:
        """Look up a specific clause by policy ID and clause ID."""
        return self.by_id.get((policy_id, clause_id))

    def search(self, query: str, policy_id: str, top_k: int = 5, k_candidates: int = 20) -> list[dict[str, Any]]:
        """Retrieve the top-k clauses for a single policy using RRF over dense and BM25 ranks."""
        mask = self.pids == policy_id  # metadata filter BEFORE ranking: never retrieve another policy's wording
        if not mask.any():
            return []
        dense = self.mat @ self.emb.embed([query])[0]
        sparse = self.bm25.score(query)
        ranks: dict[int, dict[str, int]] = {}
        for name, scores in (("dense", dense), ("bm25", sparse)):
            filtered = np.where(mask, scores, -np.inf)
            for rank, idx in enumerate(np.argsort(-filtered)[:k_candidates], 1):
                if filtered[idx] > 0:
                    ranks.setdefault(int(idx), {})[name] = rank
        rrf = {idx: sum(1 / (RRF_K + rank) for rank in rank_map.values()) for idx, rank_map in ranks.items()}
        best = sorted(rrf, key=lambda idx: rrf[idx], reverse=True)[:top_k]
        return [
            {
                "clause": self.clauses[idx],
                "rrf": round(rrf[idx], 5),
                "dense": round(float(dense[idx]), 3),
                "bm25": round(float(sparse[idx]), 2),
                "ranks": ranks[idx],
            }
            for idx in best
        ]

    def has_evidence(self, hits: list[dict[str, Any]]) -> bool:
        """Evidence gate: if nothing is lexically or semantically close, the system abstains instead of guessing."""
        return bool(hits) and (
            max(hit["dense"] for hit in hits) >= self.emb.min_sim
            or max(hit["bm25"] for hit in hits) >= 1.0
        )
