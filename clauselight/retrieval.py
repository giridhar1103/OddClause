"""Hybrid retrieval: BM25 and dense vectors, merged by rank, then reranked by a cross-encoder."""

from __future__ import annotations

import math
import re
from collections import Counter

import numpy as np

_WORD = re.compile(r"[a-z0-9]+")
_STOP = frozenset("a an and are as at be by for from has have in is it its of on or that the this "
                  "to was were will with does do what which who how when any there can i my we our "
                  "you your".split())


def _stem(w: str) -> str:
    """Light suffix stripping: enough to match terminate, terminated and termination."""
    for suffix in ("ations", "ation", "ating", "ated", "ates", "ate", "ments", "ment", "ings",
                   "ing", "ions", "ion", "ies", "ed", "es", "s", "e", "y"):
        if w.endswith(suffix) and len(w) - len(suffix) >= 4:
            return w[:-len(suffix)]
    return w


def tokens(text: str) -> list[str]:
    return [_stem(w) for w in _WORD.findall(text.lower()) if w not in _STOP]


class BM25:
    def __init__(self, docs: list[str], k1: float = 1.2, b: float = 0.75):
        self.n = len(docs)
        lengths = np.zeros(self.n, dtype=np.float32)
        postings: dict[str, list[tuple[int, int]]] = {}
        for i, d in enumerate(docs):
            counts = Counter(tokens(d))
            lengths[i] = sum(counts.values())
            for t, c in counts.items():
                postings.setdefault(t, []).append((i, c))
        norm = k1 * (1 - b + b * lengths / max(float(lengths.mean()) if self.n else 1, 1))
        self.index = {}
        for t, plist in postings.items():
            ids = np.array([p[0] for p in plist])
            tf = np.array([p[1] for p in plist], dtype=np.float32)
            idf = math.log(1 + (self.n - len(plist) + 0.5) / (len(plist) + 0.5))
            self.index[t] = (ids, idf * tf * (k1 + 1) / (tf + norm[ids]))

    def scores(self, query: str) -> np.ndarray:
        out = np.zeros(self.n, dtype=np.float32)
        for t in set(tokens(query)):
            if t in self.index:
                ids, w = self.index[t]
                out[ids] += w
        return out


def top(scores: np.ndarray, k: int, positive: bool = False) -> list[int]:
    order = np.argsort(-scores, kind="stable")[:k]
    return [int(i) for i in order if not positive or scores[i] > 0]


def rrf(rankings: list[list[int]], k: int = 60, weights: list[float] | None = None) -> list[int]:
    """Reciprocal rank fusion."""
    score: dict[int, float] = {}
    for r, ranking in enumerate(rankings):
        w = weights[r] if weights else 1.0
        for rank, i in enumerate(ranking):
            score[i] = score.get(i, 0.0) + w / (k + rank + 1)
    return sorted(score, key=lambda i: -score[i])
