"""Build the comparison library from CUAD: 510 public contracts with clauses labelled by lawyers.

  python -m clauselight.library
"""

from __future__ import annotations

import json

import numpy as np
from huggingface_hub import hf_hub_download

from . import db, models
from .terms import TERMS


def main() -> None:
    db.init()
    path = hf_hub_download("theatticusproject/cuad", "CUAD_v1/CUAD_v1.json", repo_type="dataset")
    labels = {t.label.lower(): t.label for t in TERMS if t.label}
    items: list[tuple[str, str, str]] = []
    for d in json.load(open(path))["data"]:
        name = " ".join(d["title"].replace("_", " ").split())
        for q in d["paragraphs"][0]["qas"]:
            label = labels.get(q["id"].split("__")[-1].lower())
            texts = {" ".join(a["text"].split()) for a in q["answers"]} if label else set()
            items += [(label, name, t) for t in sorted(texts) if len(t) >= 20]
    print(len(items), "clauses")
    vecs = models.embedder().passages([i[2] for i in items])
    typical = np.zeros(len(items))
    for label in labels.values():
        idx = np.array([i for i, it in enumerate(items) if it[0] == label])
        sims = vecs[idx] @ vecs[idx].T
        names = np.array([items[i][1] for i in idx])
        # Clauses from the same contract say the same thing, so they do not count as neighbours.
        sims[names[:, None] == names[None, :]] = -1
        typical[idx] = np.sort(sims, axis=1)[:, -5:].mean(axis=1)
    with db.pool().connection() as c, c.transaction():
        c.execute("truncate library restart identity")
        with c.cursor() as cur:
            cur.executemany("insert into library (label, contract, content, typical, embedding) "
                            "values (%s, %s, %s, %s, %s)",
                            [(*it, float(t), v) for it, t, v in zip(items, typical, vecs)])
    for r in db.rows("select label, count(*) n, count(distinct contract) c from library "
                     "group by 1 order by 1"):
        print(f"{r['label']:32s} {r['n']:5d} clauses in {r['c']} contracts")


if __name__ == "__main__":
    main()
