"""A cheap learned scorer for "these two statements clash", trained on the labelled contract pairs.

Features are what the app already computes or can compute in microseconds: the two embeddings, the local inference
model's scores, how the values compare, and whether a negation or a kind of rule flipped. A logistic regression on
top trains in seconds and runs in microseconds.

  python -m evals.pairscore        trains on the train part, picks nothing on test, reports test AUROC
"""

from __future__ import annotations

import json
import random
from pathlib import Path

import numpy as np

from oddclause.pairscore import features

from .nli import auroc, caught

PAIRS = Path("data/bench/pairs.jsonl")
OUT = Path("oddclause/pairscore.json")

def fit(x: np.ndarray, y: np.ndarray, l2: float = 1.0, steps: int = 400) -> tuple[np.ndarray, float, np.ndarray, np.ndarray]:
    """Logistic regression by gradient descent on standardised features."""
    mu, sd = x.mean(0), x.std(0) + 1e-6
    z = (x - mu) / sd
    w, b = np.zeros(z.shape[1]), 0.0
    lr = 0.5
    for _ in range(steps):
        p = 1 / (1 + np.exp(-(z @ w + b)))
        g = p - y
        w -= lr * (z.T @ g / len(y) + l2 * w / len(y))
        b -= lr * g.mean()
    return w, b, mu, sd


def predict(model, x: np.ndarray) -> np.ndarray:
    w, b, mu, sd = model
    return 1 / (1 + np.exp(-(((x - mu) / sd) @ w + b)))


def main() -> None:
    rows = [json.loads(x) for x in PAIRS.read_text().splitlines()]
    para = Path("data/bench/paraphrases.jsonl")
    if para.exists():
        rows += [json.loads(x) for x in para.read_text().splitlines()]
    rng = random.Random(3)
    parts = {k: [r for r in rows if r["part"] == k] for k in ("train", "dev", "test")}
    for k, n in (("train", 4000), ("dev", 900), ("test", 900)):
        rng.shuffle(parts[k])
        # Model-written pairs are kept whole: they are the kind the app sees most and has the fewest of.
        parts[k] = [r for r in parts[k] if r["source"] == "paraphrase"] + [r for r in parts[k] if r["source"] != "paraphrase"][:n]
    feats = {k: features([(r["a"], r["b"]) for r in v]) for k, v in parts.items()}
    ys = {k: np.array([r["label"] == "clash" for r in v], dtype=float) for k, v in parts.items()}
    best = None
    for l2 in (0.3, 3, 30, 300):
        m = fit(feats["train"], ys["train"], l2)
        s = predict(m, feats["dev"])
        score = auroc(s[ys["dev"] == 1], s[ys["dev"] == 0])
        print(f"l2 {l2}: dev AUROC {score:.3f}")
        if not best or score > best[0]:
            best = (score, l2, m)
    _, l2, m = best
    nli_only = feats["test"][:, 768 + 3]
    s = predict(m, feats["test"])
    y = ys["test"] == 1
    kinds = np.array([r["kind"] for r in parts["test"]])
    for name, sc in (("local NLI model alone", nli_only), ("learned scorer", s)):
        print(name, {"auroc": round(auroc(sc[y], sc[~y]), 3), "caught at 5% flagged": round(caught(sc[y], sc[~y]), 3),
                     **{f"vs {k}": round(auroc(sc[y & (kinds == 'changed')], sc[kinds == k]), 3) for k in ("reworded", "similar clause")},
                     "reworded clash vs free rewording": round(auroc(sc[kinds == "reworded clash"], sc[kinds == "free rewording"]), 3)
                     if (kinds == "free rewording").any() else None})
    w, b, mu, sd = m
    OUT.write_text(json.dumps({"l2": l2, "w": w.round(6).tolist(), "b": round(float(b), 6), "mu": mu.round(6).tolist(),
                               "sd": sd.round(6).tolist()}))
    print("saved", OUT)


if __name__ == "__main__":
    main()
