"""Compare contradiction models on the labelled contract pairs.

  python -m evals.nli MODEL [MODEL ...]      needs PyTorch and transformers

Reported for each: AUROC against every negative and against each kind, and the share of real clashes caught when 1 in
20 harmless pairs is flagged. Intervals are bootstrapped over contracts, because pairs from one contract are alike.
"""

from __future__ import annotations

import json
import random
import sys
import time
from pathlib import Path

import numpy as np

PAIRS = Path("data/bench/pairs.jsonl")


def auroc(pos: np.ndarray, neg: np.ndarray) -> float:
    order = np.argsort(np.concatenate([pos, neg]), kind="mergesort")
    vals = np.concatenate([pos, neg])[order]
    ranks = np.empty(len(vals))
    i = 0
    while i < len(vals):
        j = i
        while j + 1 < len(vals) and vals[j + 1] == vals[i]:
            j += 1
        ranks[i:j + 1] = (i + j) / 2 + 1
        i = j + 1
    back = np.empty(len(vals))
    back[order] = ranks
    return float((back[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def caught(pos: np.ndarray, neg: np.ndarray, flagged: float = 0.05) -> float:
    return float((pos > np.quantile(neg, 1 - flagged)).mean())


def report(rows: list[dict], score: np.ndarray, boot: int = 300) -> dict:
    y = np.array([r["label"] == "clash" for r in rows])
    kinds = np.array([r["kind"] for r in rows])
    src = np.array([r["source"] for r in rows])
    out = {"auroc": auroc(score[y], score[~y]), "caught_at_5pct": caught(score[y], score[~y])}
    for k in ("reworded", "similar clause"):
        m = kinds == k
        out[f"changed vs {k}"] = auroc(score[y & (src == "clause")], score[m])
    m = src == "contractnli"
    out["contractnli"] = auroc(score[m & y], score[m & ~y])
    who = np.array([r["contract"] for r in rows])
    groups = {c: np.where(who == c)[0] for c in set(who)}
    names, rng, vals = sorted(groups), np.random.default_rng(0), []
    for _ in range(boot):
        idx = np.concatenate([groups[names[i]] for i in rng.integers(0, len(names), len(names))])
        vals.append(auroc(score[idx][y[idx]], score[idx][~y[idx]]))
    out["auroc_95"] = [float(np.quantile(vals, q)) for q in (0.025, 0.975)]
    return out


def scorer(name: str):
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    torch.set_num_threads(4)
    tok = AutoTokenizer.from_pretrained(name)
    model = AutoModelForSequenceClassification.from_pretrained(name).eval()
    labels = {v.lower(): k for k, v in model.config.id2label.items()}
    at = next((i for v, i in labels.items() if "contra" in v), 0)

    def run(pairs: list[tuple[str, str]], batch: int = 16) -> np.ndarray:
        out = np.zeros(len(pairs))
        order = sorted(range(len(pairs)), key=lambda i: len(pairs[i][0]) + len(pairs[i][1]))
        with torch.inference_mode():
            for s in range(0, len(order), batch):
                idx = order[s:s + batch]
                z = model(**tok([pairs[i][0] for i in idx], [pairs[i][1] for i in idx], truncation=True, max_length=256, padding=True,
                                return_tensors="pt")).logits
                out[idx] = (torch.softmax(z, -1)[:, at] if z.shape[1] > 1 else z[:, 0]).float().numpy()
        return out
    return run


def main() -> None:
    which = "test"
    rows = [r for r in map(json.loads, PAIRS.read_text().splitlines()) if r["part"] == which]
    random.Random(5).shuffle(rows)
    rows = rows[:900]
    for name in sys.argv[1:]:
        try:
            run = scorer(name)
        except Exception as e:  # noqa: BLE001
            print(name, "could not be loaded:", str(e)[:120], flush=True)
            continue
        t0 = time.time()
        one = run([(r["a"], r["b"]) for r in rows])
        ms = (time.time() - t0) / len(rows) * 1000
        both = np.maximum(one, run([(r["b"], r["a"]) for r in rows]))
        print(name, f"{ms:.0f} ms a pair")
        for tag, s in (("one way", one), ("both ways", both)):
            print("  ", tag, {k: (round(v, 3) if isinstance(v, float) else [round(x, 3) for x in v]) for k, v in report(rows, s).items()}, flush=True)


if __name__ == "__main__":
    main()
