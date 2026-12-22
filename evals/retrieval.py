"""Retrieval benchmark. Runs locally and calls no language model.

  python -m evals.retrieval              every configuration on the mini split
  python -m evals.retrieval --quick      the production setup only

Two settings are reported. `corpus` searches all contracts at once and is comparable with published
LegalBench-RAG numbers. `contract` searches only the right contract, which is what the app does.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from functools import lru_cache
from pathlib import Path

import numpy as np

from oddclause import models
from oddclause.chunking import STRATEGIES, contextual
from oddclause.retrieval import BM25, rrf, top

from . import legalbench

KS = (1, 2, 4, 8, 16, 32)
CACHE = Path("data/evalcache")
OUT = Path("evals/results/retrieval.json")


def title_of(file: str) -> str:
    name = file.split("/")[1].removesuffix(".txt")
    return " ".join(name.replace("_", " ").replace("-", " ").split())[:120]


@lru_cache(2)
def embedder_for(spec: models.EmbedSpec) -> models.Embedder:
    return models.embedder() if spec == models.EMBED else models.Embedder(spec)


SPEC = models.EMBED     # changed by --embedder


def embed(texts: list[str], spec: models.EmbedSpec | None = None, kind: str = "passage") -> np.ndarray:
    """Vectors for passages or questions, cached on disk by model and text."""
    spec = spec or SPEC
    lead = spec.query_prefix if kind == "query" else spec.passage_prefix
    full = [lead + t for t in texts]
    # The production model keeps its original cache key so earlier runs are reused.
    name = [spec.repo, spec.file] if spec == models.EMBED else [repr(spec)]
    key = hashlib.sha256("\0".join([*name, *full]).encode())
    path = CACHE / f"{key.hexdigest()[:20]}.npy"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        np.save(path, embedder_for(spec).passages(full, prefix=""))
    return np.load(path)


class Index:
    def __init__(self, docs: dict[str, str], strategy: str, context: bool):
        self.spans, self.texts = [], []
        t0 = time.time()
        for f, text in docs.items():
            for c in STRATEGIES[strategy](text):
                self.spans.append((f, c.start, c.end))
                self.texts.append(contextual(text, c, title_of(f)) if context
                                  else text[c.start:c.end])
        self.chunk_s = time.time() - t0
        self.vecs = embed(self.texts)
        self.bm25 = BM25(self.texts)
        self.files = np.array([s[0] for s in self.spans])


def first_stage(ix: Index, q: legalbench.Question, qvec, scope: str,
                weight: float = 1) -> dict[str, list[int]]:
    text = q.query if scope == "corpus" else q.short
    mask = np.ones(len(ix.spans), bool) if scope == "corpus" else ix.files == q.spans[0][0]
    dense = [i for i in top(np.where(mask, ix.vecs @ qvec, -1), 60) if mask[i]]
    sparse = top(np.where(mask, ix.bm25.scores(text), 0), 60, positive=True)
    return {"bm25": sparse, "dense": dense, "hybrid": rrf([sparse, dense], weights=[1, weight])}


def reranked(ix: Index, q: legalbench.Question, hybrid: list[int], pool: int = 30):
    head = hybrid[:pool]
    scores = models.reranker().scores(q.short, [ix.texts[i] for i in head])
    by_score = [head[i] for i in np.argsort(-scores, kind="stable")]
    # `fused` blends the reranker's order with the order it was given.
    blend = rrf([by_score, head], weights=[1, models.FIRST_STAGE_WEIGHT])
    return {"rerank": by_score + hybrid[pool:], "fused": blend + hybrid[pool:]}


def summarise(questions, spans, ranked: list[list[int]]) -> dict:
    per: dict[str, dict[int, list]] = {}
    for q, got in zip(questions, ranked):
        got = [spans[i] for i in got[:max(KS)]]
        for k in KS:
            per.setdefault(q.dataset, {}).setdefault(k, []).append(legalbench.score(q.spans,
                                                                                   got[:k]))
    out = {}
    for d, ks in per.items():
        mean = {k: np.mean(v, axis=0) for k, v in ks.items()}
        out[d] = {"recall": [round(100 * float(mean[k][0]), 2) for k in KS],
                  "precision": [round(100 * float(mean[k][1]), 2) for k in KS]}
    out["all"] = {m: [round(float(np.mean([out[d][m][i] for d in per])), 2)
                      for i in range(len(KS))] for m in ("recall", "precision")}
    return out


def use_models(embedder: str | None, adapter: str | None, reranker: str | None) -> None:
    """Point the benchmark at locally trained models instead of the production ones."""
    global SPEC
    if embedder:
        from .embedders import candidate
        SPEC = candidate("local:" + embedder)[0]
    if adapter:
        models.ADAPTER = Path(adapter)
        models._adapter.cache_clear()
    if reranker:
        path = Path(reranker).resolve()
        local = (models.Reranker(str(path.parent), path.name) if path.suffix == ".onnx"
                 else models.Reranker(str(path), "model_quantized.onnx"))
        models.reranker = lambda: local


# (chunking, section titles added, fine-tuned question adapter). The first one is production.
SETUPS = [("clause", True, True), ("clause", True, False), ("clause", False, False),
          ("paragraph", False, False), ("recursive", False, False), ("fixed", False, False)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--contract-only", action="store_true", help="skip the all-contracts setting")
    ap.add_argument("--embedder", help="folder exported by train/embedder_finetune.py")
    ap.add_argument("--adapter", help="query adapter .npy for that embedder")
    ap.add_argument("--reranker", help="folder exported by train/reranker_finetune.py, or one .onnx file in it")
    args = ap.parse_args()
    use_models(args.embedder, args.adapter, args.reranker)
    docs, questions = legalbench.mini(*legalbench.load())
    print(f"{len(docs)} contracts, {len(questions)} questions", flush=True)
    qv = {"corpus": embed([q.query for q in questions], kind="query"),
          "contract": embed([q.short for q in questions], kind="query")}
    out = Path("data/evals/retrieval_quick.json") if args.quick else OUT
    out.parent.mkdir(parents=True, exist_ok=True)
    results: list[dict] = []

    def record(setup, scope, ix, rankings: dict[str, list[list[int]]], seconds: float) -> None:
        size = round(float(np.mean([b - a for _, a, b in ix.spans])))
        for mode, ranked in rankings.items():
            r = summarise(questions, ix.spans, ranked)
            results.append({"chunking": setup[0], "context": setup[1], "tuned": setup[2],
                            "mode": mode, "scope": scope,
                            "chunks": len(ix.spans), "mean_chars": size,
                            "ms_per_query": round(1000 * seconds / len(questions), 1), **r})
            a = r["all"]
            name = setup[0] + " +titles" * setup[1] + " +tuned" * setup[2]
            print(f"{name:22s} {scope:8s} {mode:7s} "
                  f"R@1 {a['recall'][0]:5.1f} R@4 {a['recall'][2]:5.1f} R@8 {a['recall'][3]:5.1f} "
                  f"R@16 {a['recall'][4]:5.1f}  P@1 {a['precision'][0]:5.1f} "
                  f"P@8 {a['precision'][3]:4.1f}", flush=True)
        out.write_text(json.dumps({
            "ks": KS, "contracts": len(docs), "questions": len(questions),
            "embedder": args.embedder or models.EMBED_REPO, "reranker": args.reranker or models.RERANK_REPO,
            "adapter": args.adapter or "production",
            "run_at": time.strftime("%Y-%m-%d"), "results": results}, indent=1))

    stage1 = {}
    for setup in SETUPS[:1] if args.quick else SETUPS:
        t0 = time.time()
        ix = Index(docs, *setup[:2])
        print(f"\n{setup}: {len(ix.spans)} chunks in {time.time() - t0:.0f}s", flush=True)
        for scope in ("contract",) if args.contract_only else ("corpus", "contract"):
            t0 = time.time()
            vecs = models.adapt(qv[scope]) if setup[2] else qv[scope]
            got = [first_stage(ix, q, v, scope, models.VECTOR_WEIGHT if setup[2] else 1)
                   for q, v in zip(questions, vecs)]
            stage1[setup, scope] = (ix, [g["hybrid"] for g in got])
            record(setup, scope, ix, {m: [g[m] for g in got] for m in got[0]}, time.time() - t0)
    print("\nreranking", flush=True)
    for (setup, scope), (ix, hybrid) in stage1.items():
        # Reranking the whole corpus is reported for the production setup only.
        if scope == "corpus" and setup != SETUPS[0]:
            continue
        t0 = time.time()
        got = [reranked(ix, q, h) for q, h in zip(questions, hybrid)]
        record(setup, scope, ix, {m: [g[m] for g in got] for m in got[0]}, time.time() - t0)


if __name__ == "__main__":
    main()
