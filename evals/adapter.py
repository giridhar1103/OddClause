"""Fine-tune a query adapter for contracts and measure it honestly.

  venv-train/bin/python -m evals.adapter

The embedder stays frozen. A 384 x 384 matrix, started at the identity, is trained on clauses that
lawyers labelled, so that a question lands closer to the clause that answers it. Serving it costs
one matrix multiplication per question, and stored vectors do not change.

Test contracts are never trained on. CUAD asks the same 41 questions of every contract, so a second
run also hides half of the question types, which shows what carries over to new questions.
"""

from __future__ import annotations

import json
import random
import time
import zlib
from pathlib import Path

import numpy as np
import torch

from oddclause import models
from oddclause.chunking import clause, contextual
from oddclause.retrieval import BM25, rrf, top

from . import legalbench
from .retrieval import embed, title_of

TRAIN_CONTRACTS, VALIDATION_CONTRACTS = 150, 40
OUT = Path("evals/results/adapter.json")


def build(docs: dict[str, str], questions, spec: models.EmbedSpec = models.EMBED):
    """Per contract: vectors, spans and keyword index. Per question: vector and positive chunks."""
    ix, at, texts = {}, 0, []
    for f, t in docs.items():
        ch = clause(t)
        body = [contextual(t, c, title_of(f)) for c in ch]
        ix[f] = {"spans": [(f, c.start, c.end) for c in ch], "slice": (at, at + len(ch)),
                 "bm25": BM25(body)}
        texts += body
        at += len(ch)
    vecs = embed(texts, spec)
    for v in ix.values():
        v["vecs"] = vecs[slice(*v["slice"])]
    qv = embed([q.short for q in questions], spec, kind="query")
    rows = []
    for q, v in zip(questions, qv):
        f = q.spans[0][0]
        pos = [i for i, (_, a, b) in enumerate(ix[f]["spans"])
               if any(g == f and min(b, y) - max(a, x) > 0.5 * min(b - a, y - x)
                      for g, x, y in q.spans)]
        rows.append((q, f, v, pos))
    return ix, rows


def train(ix, rows, epochs: int = 12) -> np.ndarray:
    torch.manual_seed(0)
    torch.set_num_threads(2)
    rows = [r for r in rows if r[3] and len(ix[r[1]]["spans"]) > 4]
    dim = next(iter(ix.values()))["vecs"].shape[1]
    w = torch.nn.Parameter(torch.eye(dim))
    opt = torch.optim.AdamW([w], lr=1e-3, weight_decay=0.0)
    vecs = {f: torch.from_numpy(v["vecs"]) for f, v in ix.items()}
    order = random.Random(0)
    for _ in range(epochs):
        order.shuffle(rows)
        for at in range(0, len(rows), 32):
            loss = 0.0
            for _, f, v, pos in rows[at:at + 32]:
                q = torch.nn.functional.normalize(torch.from_numpy(v) @ w, dim=0)
                logits = vecs[f] @ q / 0.05
                # Every other clause in the same contract is a negative.
                loss = loss + torch.logsumexp(logits, 0) - torch.logsumexp(logits[pos], 0)
            # Staying near the identity keeps what the embedder already knows.
            loss = loss / len(rows[at:at + 32]) + 0.02 * ((w - torch.eye(dim)) ** 2).sum()
            opt.zero_grad()
            loss.backward()
            opt.step()
    return w.detach().numpy()


def per_question(ix, rows, w: np.ndarray | None, weight: float = 1.0) -> dict[str, np.ndarray]:
    """Recall at 1, 4 and 8 for every question, dense and hybrid."""
    got: dict[str, list] = {"dense": [], "hybrid": []}
    for q, f, v, _ in rows:
        v = v if w is None else v @ w
        dense = top(ix[f]["vecs"] @ (v / np.linalg.norm(v)), 60)
        sparse = top(ix[f]["bm25"].scores(q.short), 60, positive=True)
        hybrid = rrf([sparse, dense], weights=[1, weight])
        for mode, ranked in (("dense", dense), ("hybrid", hybrid)):
            spans = [ix[f]["spans"][i] for i in ranked]
            got[mode].append([legalbench.score(q.spans, spans[:k])[0] for k in (1, 4, 8)])
    return {m: np.array(v) for m, v in got.items()}


def measure(ix, rows, w: np.ndarray | None, weight: float = 1.0) -> dict:
    return {m: [round(100 * float(x), 1) for x in v.mean(axis=0)]
            for m, v in per_question(ix, rows, w, weight).items()}


def hidden(q) -> bool:
    """Half of the CUAD question types, held back from one adapter to test new questions."""
    return zlib.crc32(q.short.encode()) % 2 == 0


def splits(docs: dict[str, str], questions):
    """Training, validation and test contracts. Every model in every run gets the same ones."""
    test_docs, test_q = legalbench.mini(docs, questions)
    test_text = {t[:2000] for t in test_docs.values()}
    pool = sorted(f for f, t in docs.items()
                  if f.startswith("cuad/") and f not in test_docs and t[:2000] not in test_text
                  and len(t) < 90_000)
    chosen = set(random.Random(1).sample(pool, TRAIN_CONTRACTS))
    rest = [f for f in pool if f not in chosen]
    held = set(random.Random(2).sample(rest, VALIDATION_CONTRACTS))

    def about(files: set[str]):
        return [q for q in questions if {s[0] for s in q.spans} <= files]

    return ({f: docs[f] for f in sorted(chosen)}, about(chosen),
            {f: docs[f] for f in sorted(held)}, about(held), test_docs, test_q)


def main() -> None:
    train_docs, train_q, val_docs, val_q, test_docs, test_q = splits(*legalbench.load())
    print(len(train_docs), "training contracts,", len(train_q), "questions", flush=True)
    t0 = time.time()
    tix, trows = build(train_docs, train_q)
    eix, erows = build(test_docs, test_q)
    vix, vrows = build(val_docs, val_q)
    print(f"embedded in {time.time() - t0:.0f}s", flush=True)

    cuad = [r for r in erows if r[0].dataset == "cuad"]
    nli = [r for r in erows if r[0].dataset == "contractnli"]
    unseen = [r for r in cuad if hidden(r[0])]
    full = train(tix, trows)
    half = train(tix, [r for r in trows if not hidden(r[0])])
    np.save(models.ADAPTER, full.astype(np.float32))
    # How much the vector ranking should count against keywords is chosen on validation contracts
    # and question types the adapter has not seen.
    trial = [r for r in vrows if hidden(r[0])]
    for weight in (1, 1.5, 2, 3):
        got = measure(vix, trial, half, weight)
        print("validation", len(trial), "weight", weight, got["hybrid"], flush=True)
    table = [
        {"test": "Same question types, new contracts", "questions": len(cuad),
         "before": measure(eix, cuad, None), "after": measure(eix, cuad, full)},
        {"test": "New question types, new contracts", "questions": len(unseen),
         "before": measure(eix, unseen, None), "after": measure(eix, unseen, half)},
        {"test": "A different dataset (NDAs)", "questions": len(nli),
         "before": measure(eix, nli, None), "after": measure(eix, nli, full)},
    ]
    for r in table:
        print(json.dumps(r), flush=True)
    OUT.write_text(json.dumps({"ks": [1, 4, 8], "train_contracts": len(train_docs),
                               "train_questions": len(train_q), "rows": table,
                               "run_at": time.strftime("%Y-%m-%d")}, indent=1))


if __name__ == "__main__":
    main()
