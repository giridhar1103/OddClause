"""Build the embedder fine-tuning data from local benchmark files. Runs on CPU, calls no language model.

  venv-train/bin/python -m train.prepare                     all training contracts, plus ACORD train queries
  venv-train/bin/python -m train.prepare --contracts 20      a small run to test the pipeline

Splits are the ones in evals/adapter.py, so nothing here touches the 48 test contracts or the 40
validation contracts:

  train  CUAD contracts outside the test and validation sets (ContractNLI is left out on purpose, so
         the NDA test stays a test of a different kind of document)
  val    the 40 validation contracts, used only to pick a checkpoint
  test   the LegalBench-RAG mini split, used only by evals/embedders.py at the end

For each training question the positive is the chunk that holds the lawyer-marked answer, chunked
the way the app chunks. Hard negatives are other chunks of the same contract that the production
first stage (BM25 plus adapted bge-small, fused) ranks high, minus anything that overlaps an answer
to that question. The top two non-answers are skipped because CUAD labels miss some true answers.

Writes data/train/: embedder_train.jsonl, embedder_train_seen.jsonl (half of the question types,
for the generalization test), val_corpus.json, val_queries.jsonl, manifest.json.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import time
from pathlib import Path

import numpy as np

from evals import legalbench
from evals.adapter import build, hidden, splits
from oddclause import models
from oddclause.retrieval import rrf, top

OUT = Path("data/train")
ACORD = Path("data/acord/raw/ACORD Dataset & ReadMe (external)")


def mine(ix, rows, n: int, skip: int, depth: int, seed: int = 0) -> list[dict]:
    """One training row per question: anchor, positive, and `n` hard negatives."""
    rng = random.Random(seed)
    w = np.load(models.ADAPTER)
    out = []
    for q, f, v, pos in rows:
        if not pos:
            continue
        c = ix[f]
        texts = c["texts"]
        qv = v @ w
        dense = top(c["vecs"] @ (qv / np.linalg.norm(qv)), depth)
        sparse = top(c["bm25"].scores(q.short), depth, positive=True)
        ranked = rrf([sparse, dense], weights=[1, models.VECTOR_WEIGHT])
        # Anything touching a marked answer is never a negative.
        touched = {i for i, (_, a, b) in enumerate(c["spans"])
                   if any(g == f and min(b, y) - max(a, x) > 0 for g, x, y in q.spans)}
        pool = [i for i in ranked if i not in touched][skip:depth]
        if len(pool) < n:
            continue
        negs = sorted(rng.sample(pool[:max(n * 3, n)], n), key=pool.index)
        for p in pos:
            out.append({"anchor": q.short, "positive": texts[p],
                        **{f"negative_{k + 1}": texts[i] for k, i in enumerate(negs)},
                        "source": "cuad", "contract": f, "seen": not hidden(q)})
    return out


def norm(t: str) -> str:
    return re.sub(r"\W+", " ", t.lower()).strip()


def acord(n: int, banned: list[str], seed: int = 0) -> list[dict]:
    """ACORD train queries: clauses rated 3 or 4 are positives, clauses rated 0 are hard negatives.
    A clause that also appears in a validation or test contract is dropped."""
    if not ACORD.exists():
        print("ACORD not found; skipping (see train/README.md)")
        return []
    rng = random.Random(seed)
    corpus = {}
    for line in (ACORD / "corpus.jsonl").read_text().splitlines():
        r = json.loads(line)
        corpus[r["_id"]] = r["text"].replace('""', '"')      # the source doubles quotes
    banned_text = [norm(t) for t in banned]
    leaked = {i for i, t in corpus.items() if any(norm(t)[:200] in b for b in banned_text)}
    queries = {}
    for line in (ACORD / "queries.jsonl").read_text().splitlines():
        r = json.loads(line)
        queries[r["_id"]] = r["text"]
    rel: dict[str, dict[str, int]] = {}
    for line in (ACORD / "qrels/train.tsv").read_text().splitlines()[1:]:
        qid, cid, score = line.rsplit("\t", 2)
        qid = qid.strip('"').replace('""', '"')
        if cid not in leaked:
            rel.setdefault(qid, {})[cid] = int(score)
    out = []
    for qid, scores in rel.items():
        if qid not in queries:
            continue
        pos = [c for c, s in scores.items() if s >= 3]
        neg = [c for c, s in scores.items() if s == 0]
        if len(neg) < n:
            continue
        for p in pos:
            pick = rng.sample(neg, n)
            out.append({"anchor": queries[qid], "positive": corpus[p],
                        **{f"negative_{k + 1}": corpus[c] for k, c in enumerate(pick)},
                        "source": "acord", "contract": "", "seen": True})
    print(f"ACORD: {len(out)} rows from {len(rel)} queries; {len(leaked)} clauses dropped as leaked")
    return out


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--contracts", type=int, default=0, help="limit training contracts (0 = all)")
    ap.add_argument("--negatives", type=int, default=5)
    ap.add_argument("--skip", type=int, default=2, help="top non-answers to skip (likely unlabeled answers)")
    ap.add_argument("--depth", type=int, default=30)
    ap.add_argument("--no-acord", action="store_true")
    a = ap.parse_args()

    docs, questions = legalbench.load()
    _, _, val_docs, val_q, test_docs, test_q = splits(docs, questions)
    blocked = set(val_docs) | set(test_docs)
    blocked_text = {t[:2000] for f, t in docs.items() if f in blocked}
    train_files = sorted(f for f, t in docs.items()
                         if f.startswith("cuad/") and f not in blocked and t[:2000] not in blocked_text
                         and len(t) < 90_000)
    if a.contracts:
        train_files = random.Random(3).sample(train_files, a.contracts)
    train_set = set(train_files)
    train_q = [q for q in questions if {s[0] for s in q.spans} <= train_set]
    assert not train_set & blocked, "a training contract is also a validation or test contract"
    print(f"{len(train_files)} training contracts, {len(train_q)} questions", flush=True)

    t0 = time.time()
    tix, trows = build({f: docs[f] for f in train_files}, train_q)
    vix, vrows = build(val_docs, val_q)
    print(f"embedded in {time.time() - t0:.0f}s", flush=True)
    for ix, d in ((tix, docs), (vix, val_docs)):
        _attach_texts(ix, d)

    rows = mine(tix, trows, a.negatives, a.skip, a.depth)
    if not a.no_acord:
        rows += acord(a.negatives, [docs[f] for f in blocked])
    random.Random(0).shuffle(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    write = lambda p, rs: p.write_text("".join(json.dumps(r) + "\n" for r in rs))  # noqa: E731
    write(OUT / "embedder_train.jsonl", rows)
    write(OUT / "embedder_train_seen.jsonl", [r for r in rows if r["seen"]])
    (OUT / "val_corpus.json").write_text(json.dumps({f: v["texts"] for f, v in vix.items()}))
    write(OUT / "val_queries.jsonl", [{"query": q.short, "contract": f, "positives": pos,
                                       "seen": not hidden(q)} for q, f, _, pos in vrows if pos])
    manifest = {
        "made_at": time.strftime("%Y-%m-%d %H:%M"),
        "settings": vars(a),
        "counts": {"train_contracts": len(train_files), "train_questions": len(train_q),
                   "train_rows": len(rows), "seen_rows": sum(r["seen"] for r in rows),
                   "acord_rows": sum(r["source"] == "acord" for r in rows),
                   "val_contracts": len(val_docs), "val_questions": sum(1 for r in vrows if r[3]),
                   "test_contracts": len(test_docs), "test_questions": len(test_q)},
        "contracts": {"train": train_files, "val": sorted(val_docs), "test": sorted(test_docs)},
        "files": {p.name: digest(p) for p in sorted(OUT.glob("*.json*")) if p.name != "manifest.json"},
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=1))
    print(json.dumps(manifest["counts"]), flush=True)


def _attach_texts(ix, docs) -> None:
    """build() keeps spans and vectors; the trainer also needs the chunk text the app would index."""
    from evals.retrieval import title_of
    from oddclause.chunking import clause, contextual
    for f, v in ix.items():
        v["texts"] = [contextual(docs[f], c, title_of(f)) for c in clause(docs[f])]
        assert len(v["texts"]) == len(v["spans"])


if __name__ == "__main__":
    main()
