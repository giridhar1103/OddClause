"""Searching one stored contract."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import db, models
from .retrieval import BM25, rrf, top

POOL = 30     # candidates sent to the reranker, across all queries
DENSE = 60    # candidates taken from each first-stage ranking


@dataclass
class Passage:
    ord: int
    section: int
    path: list[str]
    start: int
    end: int
    page: int
    content: str
    doc: object = None             # document id
    n: int = 0                     # position among all the passages being searched
    keyword_rank: int | None = None
    vector_rank: int | None = None
    rerank_score: float | None = None

    @property
    def where(self) -> str:
        return " > ".join(self.path) or f"page {self.page}"


def plain(text: str, p: Passage) -> str:
    """Passage text with page line breaks removed, as shown to a model."""
    return " ".join(text[p.start:p.end].split())


def load(*document_ids) -> list[Passage]:
    """Passages of one or more documents, in reading order."""
    rows = db.rows("select document_id, ord, section, path, start_char, end_char, page, content from chunks "
                   "where document_id = any(%s) order by array_position(%s, document_id), ord",
                   list(document_ids), list(document_ids))
    return [Passage(r["ord"], r["section"], r["path"], r["start_char"], r["end_char"], r["page"],
                    r["content"], r["document_id"], n) for n, r in enumerate(rows)]


def nearest(passages: list[Passage], vec: np.ndarray, k: int) -> list[int]:
    at = {(p.doc, p.ord): i for i, p in enumerate(passages)}
    rows = db.rows("select document_id, ord from chunks where document_id = any(%s) order by embedding <=> %s "
                   "limit %s", list({p.doc for p in passages}), vec, k)
    return [at[r["document_id"], r["ord"]] for r in rows if (r["document_id"], r["ord"]) in at]


def search(passages: list[Passage], queries: list[str], k: int = 10) -> list[Passage]:
    """Hybrid search. Several queries are merged into one ranking before reranking."""
    if not passages:
        return []
    bm25 = BM25([p.content for p in passages])
    sparse = [top(bm25.scores(q), DENSE, positive=True) for q in queries]
    dense = [nearest(passages, models.embedder().query(q), DENSE) for q in queries]
    # The reranking budget is shared between queries, so three searches cost the same as one.
    each = max(10, POOL // len(queries))
    best: dict[int, float] = {}
    for q, s, d in zip(queries, sparse, dense):
        head = rrf([s, d], weights=[1, models.VECTOR_WEIGHT])[:each]
        for i, score in zip(head, models.reranker().scores(q, [passages[i].content for i in head])):
            best[i] = max(best.get(i, -1e9), float(score))
    weights = [1.0] * len(sparse) + [models.VECTOR_WEIGHT] * len(dense)
    fused = [i for i in rrf(sparse + dense, weights=weights) if i in best]
    by_rerank = sorted(best, key=lambda i: -best[i])
    out = []
    for i in rrf([by_rerank, fused], weights=[1, models.FIRST_STAGE_WEIGHT])[:k]:
        p = passages[i]
        p.rerank_score = round(best[i], 2)
        p.keyword_rank = min((r.index(i) + 1 for r in sparse if i in r), default=None)
        p.vector_rank = min((r.index(i) + 1 for r in dense if i in r), default=None)
        out.append(p)
    return out
