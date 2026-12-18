"""How likely two statements clash, from a logistic regression trained on labelled contract pairs.

The features are cheap: two sentence embeddings, the local inference model's scores in both directions, how the
values compare, and whether a negation or a kind of rule flipped. Trained by evals/pairscore.py on CLAUSE and
ContractNLI pairs from contracts kept apart from those it is tested on.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import models, values
from .claims import modality

_NEG = re.compile(r"\b(?:not|no|never|without|neither|nor|none|cannot|may not|shall not)\b", re.I)
_MODES = ["must", "must not", "may", "is"]
_RELS = ["differ", "equal", "incomparable", "none"]


def scalars(a: str, b: str, ea: np.ndarray, eb: np.ndarray, nli: float, nli_back: float) -> list[float]:
    qa, qb = [q for q in values.read(a) if q.kind != "number"], [q for q in values.read(b) if q.kind != "number"]
    rel = values.relation(qa, qb) if qa and qb else "none"
    ma, mb = modality(a), modality(b)
    wa, wb = set(re.findall(r"[a-z0-9]+", a.lower())), set(re.findall(r"[a-z0-9]+", b.lower()))
    return [float(ea @ eb), nli, nli_back, max(nli, nli_back), *[float(rel == r) for r in _RELS],
            float(ma != mb), float({ma, mb} == {"may", "must not"}), float({ma, mb} == {"must", "must not"}),
            float(bool(_NEG.search(a)) != bool(_NEG.search(b))), len(wa & wb) / max(1, len(wa | wb)), len(wa ^ wb) / max(1, len(wa | wb)),
            float(bool(re.search(r"\d", a)) and bool(re.search(r"\d", b)) and set(re.findall(r"\d+", a)) != set(re.findall(r"\d+", b)))]


def features(pairs: list[tuple[str, str]]) -> np.ndarray:
    emb = models.embedder()
    texts = sorted({t for p in pairs for t in p})
    vec = dict(zip(texts, emb.passages(texts)))
    nli = models.contradiction()
    fwd = nli.scores([(a[:400], b[:400]) for a, b in pairs])
    back = nli.scores([(b[:400], a[:400]) for a, b in pairs])
    rows = []
    for (a, b), f, k in zip(pairs, fwd, back):
        ea, eb = vec[a], vec[b]
        rows.append(np.concatenate([np.abs(ea - eb), ea * eb, scalars(a, b, ea, eb, float(f), float(k))]))
    return np.array(rows, dtype=np.float32)


@lru_cache(1)
def _weights():
    path = Path(__file__).with_name("pairscore.json")
    if not path.exists():
        return None
    d = json.loads(path.read_text())
    return np.array(d["w"]), d["b"], np.array(d["mu"]), np.array(d["sd"])


def score(pairs: list[tuple[str, str]]) -> np.ndarray | None:
    """Probability of a clash for each pair, or None when no trained weights are present."""
    w = _weights()
    if w is None or not pairs:
        return None
    x = features(pairs)
    return 1 / (1 + np.exp(-(((x - w[2]) / w[3]) @ w[0] + w[1])))
