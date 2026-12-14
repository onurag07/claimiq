"""Hybrid retrieval: BM25 + dense -> Reciprocal Rank Fusion -> Top-K, with a hard metadata filter."""
import math
import re
from collections import Counter

import numpy as np

from .models import Clause

RRF_K = 60
_TOK = re.compile(r"[a-z0-9₹%]+")
_STOP = frozenset("a an the of or and for with to in on at is are be by from this that what which when how do does it as if".split())


def terms(s: str) -> list[str]:
    return [w for w in _TOK.findall(s.lower()) if w not in _STOP]


class BM25:
    def __init__(self, docs: list[str], k1: float = 1.5, b: float = 0.75):
        self.tf = [Counter(terms(d)) for d in docs]
        self.dl = np.array([sum(t.values()) for t in self.tf], dtype=float)
        self.avg, self.k1, self.b = self.dl.mean(), k1, b
        df = Counter(w for t in self.tf for w in t)
        n = len(docs)
        self.idf = {w: math.log(1 + (n - f + 0.5) / (f + 0.5)) for w, f in df.items()}

    def score(self, query: str) -> np.ndarray:
        s = np.zeros(len(self.tf))
        for i, tf in enumerate(self.tf):
            norm = self.k1 * (1 - self.b + self.b * self.dl[i] / self.avg)
            for w in terms(query):
                if w in tf:
                    s[i] += self.idf[w] * tf[w] * (self.k1 + 1) / (tf[w] + norm)
        return s


class HybridRetriever:
    def __init__(self, clauses: list[Clause], embedder):
        self.clauses, self.emb = clauses, embedder
        texts = [f"{c.header} {c.text}" for c in clauses]
        self.bm25 = BM25(texts)
        embedder.fit(texts)
        self.mat = embedder.embed(texts)
        self.pids = np.array([c.policy_id for c in clauses])
        self.by_id = {(c.policy_id, c.clause_id): c for c in clauses}

    def has_policy(self, policy_id: str) -> bool:
        return bool((self.pids == policy_id).any())

    def get(self, policy_id: str, clause_id: str) -> Clause | None:
        return self.by_id.get((policy_id, clause_id))

    def search(self, query: str, policy_id: str, top_k: int = 5, k_candidates: int = 20) -> list[dict]:
        mask = self.pids == policy_id  # metadata filter BEFORE ranking: never retrieve another policy's wording
        if not mask.any():
            return []
        dense = self.mat @ self.emb.embed([query])[0]
        sparse = self.bm25.score(query)
        ranks: dict[int, dict[str, int]] = {}
        for name, s in (("dense", dense), ("bm25", sparse)):
            s = np.where(mask, s, -np.inf)
            for r, i in enumerate(np.argsort(-s)[:k_candidates], 1):
                if s[i] > 0:
                    ranks.setdefault(int(i), {})[name] = r
        rrf = {i: sum(1 / (RRF_K + r) for r in d.values()) for i, d in ranks.items()}
        best = sorted(rrf, key=rrf.get, reverse=True)[:top_k]
        return [{"clause": self.clauses[i], "rrf": round(rrf[i], 5), "dense": round(float(dense[i]), 3),
                 "bm25": round(float(sparse[i]), 2), "ranks": ranks[i]} for i in best]

    def has_evidence(self, hits: list[dict]) -> bool:
        """Evidence gate: if nothing is lexically or semantically close, the system abstains instead of guessing."""
        return bool(hits) and (max(h["dense"] for h in hits) >= self.emb.min_sim or max(h["bm25"] for h in hits) >= 1.0)
