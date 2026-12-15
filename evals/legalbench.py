"""The contract half of LegalBench-RAG (CUAD and ContractNLI), with exact answer spans.

Data comes from a public mirror that keeps the original corpus text and labels. The mini split is
rebuilt with the same seeding rule as the official benchmark script.
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from pathlib import Path

from huggingface_hub import snapshot_download

REPO = "thethomasmore/legalbench-rag-bilingual_v1_public"
MINI = 194


@dataclass
class Question:
    dataset: str
    query: str
    spans: list[tuple[str, int, int]]

    @property
    def short(self) -> str:
        """The question without the "Consider the X Agreement;" lead-in."""
        return self.query.split(";", 1)[-1].strip()


def load(root: Path = Path("data/legalbench")) -> tuple[dict[str, str], list[Question]]:
    snapshot_download(REPO, repo_type="dataset", local_dir=root,
                      allow_patterns=["corpus/en/**", "golden_set/en/*"])
    base = root / "corpus/en"
    docs = {str(p.relative_to(base)): p.read_bytes().decode("utf-8")
            for p in sorted(base.glob("*/*.txt"))}
    rows = [json.loads(x) for x in
            (root / "golden_set/en/contract.legalbench.jsonl").read_text().splitlines()]

    quotes: dict[str, set[str]] = {}
    for r in rows:
        for p in r["relevant_passages"]:
            quotes.setdefault(p["doc_id"], set()).add(p["text"])
    # Labels name documents by hash, so each is matched by the text it must contain. A handful of
    # contracts appear twice in the corpus; those labels fit either copy and the first is used.
    where = {}
    for doc_id, texts in quotes.items():
        where[doc_id] = next(f for f, t in docs.items() if all(q in t for q in texts))

    out = []
    for r in rows:
        spans = []
        for p in r["relevant_passages"]:
            f = where[p["doc_id"]]
            at = docs[f].index(p["text"])
            spans.append((f, at, at + len(p["text"])))
        out.append(Question(spans[0][0].split("/")[0], r["query"], spans))
    return docs, out


def mini(docs: dict[str, str], questions: list[Question]):
    chosen = []
    for name in ("cuad", "contractnli"):
        part = [q for q in questions if q.dataset == name]
        part.sort(key=lambda q: random.Random(q.spans[0][0]).random())
        chosen += part[:MINI]
    used = {s[0] for q in chosen for s in q.spans}
    return {f: t for f, t in docs.items() if f in used}, chosen


def score(spans: list[tuple[str, int, int]], got: list[tuple[str, int, int]]):
    """Character-level recall and precision, as in the official script."""
    hit = 0
    for f, a, b in spans:
        hit += sum(max(0, min(b, y) - max(a, x)) for g, x, y in got if g == f)
    want = sum(b - a for _, a, b in spans)
    read = sum(y - x for _, x, y in got)
    return (hit / want if want else 0.0), (hit / read if read else 0.0)
