"""Embedding model bake-off. Runs locally and calls no language model.

  venv-train/bin/python -m evals.embedders run bge-base     one model, all three tests
  venv-train/bin/python -m evals.embedders probe bge-base   speed and memory, in a fresh process
  venv-train/bin/python -m evals.embedders report           table with paired intervals

Every model sees the same contracts and questions as evals/adapter.py: 150 training contracts,
40 validation contracts and the 388-question LegalBench-RAG mini split for testing. Search runs
inside the right contract, as the app does. Models marked `adapter` also get their own query
adapter, trained the same way as the production one; the others are scored as published.

Keep this to two threads (ODDCLAUSE_THREADS, default 2) and `nice`, because the live site shares
the machine.
"""

from __future__ import annotations

import argparse
import json
import os
import resource
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

from oddclause import models
from oddclause.models import EmbedSpec

from . import legalbench
from .adapter import build, hidden, per_question, splits, train

OUT = Path("evals/results/embedders.json")
SCORES = Path("data/evalcache/embedders")
BGE_QUERY = "Represent this sentence for searching relevant passages: "

# name: (spec, train an adapter, extra Matryoshka sizes to test). An adapter needs the 150 training
# contracts embedded too, about seven times the test work, so only bge-base, the natural step up from
# production, gets one. The rest are compared with bge-small before its adapter.
CANDIDATES: dict[str, tuple[EmbedSpec, bool, tuple[int, ...]]] = {
    "bge-small": (models.BGE_SMALL, True, ()),
    "bge-base": (EmbedSpec("Xenova/bge-base-en-v1.5", "onnx/model_quantized.onnx", 768, "cls",
                           BGE_QUERY), True, ()),
    "arctic-m": (EmbedSpec("Snowflake/snowflake-arctic-embed-m-v1.5", "onnx/model_quantized.onnx",
                           768, "cls", BGE_QUERY), True, (256,)),
    "gte-modernbert": (EmbedSpec("Alibaba-NLP/gte-modernbert-base", "onnx/model_int8.onnx", 768,
                                 "cls"), False, ()),
    "mxbai-large": (EmbedSpec("mixedbread-ai/mxbai-embed-large-v1", "onnx/model_quantized.onnx",
                              1024, "cls", BGE_QUERY), False, (256,)),
    "qwen3-0.6b": (EmbedSpec("onnx-community/Qwen3-Embedding-0.6B-ONNX", "onnx/model_int8.onnx",
                             1024, "last",
                             "Instruct: Given a question about a contract, retrieve the clause "
                             "that answers it\nQuery:"), False, (256,)),
}


def candidate(name: str) -> tuple[EmbedSpec, bool, tuple[int, ...]]:
    """A listed model, or `local:<folder>` for a model exported by train/embedder_finetune.py."""
    if not name.startswith("local:"):
        return CANDIDATES[name]
    folder = Path(name.removeprefix("local:")).resolve()
    meta = json.loads((folder / "pooling.json").read_text())
    return (EmbedSpec(str(folder), "model_quantized.onnx", meta["dim"], meta["pooling"],
                      meta.get("query_prefix", "")), True, ())


def label_of(name: str) -> str:
    return name if not name.startswith("local:") else Path(name[6:]).resolve().parent.name


TESTS = ("Same question types, new contracts", "New question types, new contracts",
         "A different dataset (NDAs)")


def cut(ix, rows, dim: int):
    """The same index with vectors cut to their first `dim` values, as Matryoshka models allow."""
    def norm(v):
        v = v[..., :dim]
        return v / np.linalg.norm(v, axis=-1, keepdims=True)
    ix = {f: {**v, "vecs": norm(v["vecs"])} for f, v in ix.items()}
    return ix, [(q, f, norm(v), pos) for q, f, v, pos in rows]


def groups(rows):
    cuad = [r for r in rows if r[0].dataset == "cuad"]
    return {TESTS[0]: cuad, TESTS[1]: [r for r in cuad if hidden(r[0])],
            TESTS[2]: [r for r in rows if r[0].dataset == "contractnli"]}


def run(name: str) -> None:
    spec, tune, sizes = candidate(name)
    name = label_of(name)
    train_docs, train_q, _, _, test_docs, test_q = splits(*legalbench.load())
    t0 = time.time()
    eix, erows = build(test_docs, test_q, spec)
    if tune:
        tix, trows = build(train_docs, train_q, spec)
    print(f"{name}: embedded in {time.time() - t0:.0f}s", flush=True)
    SCORES.mkdir(parents=True, exist_ok=True)
    variants = []
    for dim in (spec.dim, *sizes):
        label = name if dim == spec.dim else f"{name}@{dim}"
        e, er = (eix, erows) if dim == spec.dim else cut(eix, erows, dim)
        g = groups(er)
        full = half = None
        if tune:
            t, tr = (tix, trows) if dim == spec.dim else cut(tix, trows, dim)
            full = train(t, tr)
            half = train(t, [r for r in tr if not hidden(r[0])])
            np.save(SCORES / f"{label}.adapter.npy", full.astype(np.float32))
        rows, saved = [], {}
        for test, adapter in zip(TESTS, (full, half, full)):
            before = per_question(e, g[test], None)
            after = per_question(e, g[test], adapter) if tune else None
            for mode, v in before.items():
                saved[f"{test}|before|{mode}"] = v
            if after:
                for mode, v in after.items():
                    saved[f"{test}|after|{mode}"] = v
            pct = lambda d: {m: [round(100 * float(x), 1) for x in v.mean(0)] for m, v in d.items()}  # noqa: E731
            rows.append({"test": test, "questions": len(g[test]), "before": pct(before),
                         "after": pct(after) if after else None})
            print(label, json.dumps(rows[-1]), flush=True)
        np.savez(SCORES / f"{label}.npz", **saved)
        variants.append({"name": label, "repo": spec.repo, "file": spec.file, "dim": dim,
                         "pooling": spec.pooling, "adapter": tune, "rows": rows})
    save(variants)


def save(entries: list[dict]) -> None:
    data = json.loads(OUT.read_text()) if OUT.exists() else {"models": []}
    keep = {e["name"] for e in entries}
    old = {m["name"]: m for m in data["models"]}
    for e in entries:
        e.setdefault("probe", old.get(e["name"], {}).get("probe"))
    data["models"] = [m for m in data["models"] if m["name"] not in keep] + entries
    data.update({"ks": [1, 4, 8], "threads": int(os.environ.get("ODDCLAUSE_THREADS", 2)),
                 "run_at": time.strftime("%Y-%m-%d")})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, indent=1))


def probe(name: str) -> None:
    """Cold numbers: no cache, a fresh process, 200 test passages and 40 single questions."""
    from oddclause.chunking import clause, contextual

    from .retrieval import title_of
    spec = candidate(name)[0]
    docs, questions = legalbench.mini(*legalbench.load())
    texts = []
    for f, t in docs.items():
        texts += [contextual(t, c, title_of(f)) for c in clause(t)]
        if len(texts) >= 200:
            break
    texts = texts[:200]
    rss0 = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    e = models.Embedder(spec)
    loaded = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    t0 = time.time()
    e.passages(texts)
    per_1000 = 1000 * (time.time() - t0) / len(texts)
    lat = []
    for q in questions[:40]:
        t0 = time.time()
        e.questions([q.short])
        lat.append(1000 * (time.time() - t0))
    from huggingface_hub import hf_hub_download
    path = Path(hf_hub_download(spec.repo, spec.file))
    size = sum(p.stat().st_size for p in path.parent.glob(path.name + "*"))
    print(json.dumps({"seconds_per_1000_passages": round(per_1000, 1),
                      "query_ms_p50": round(float(np.median(lat)), 1),
                      "query_ms_p95": round(float(np.percentile(lat, 95)), 1),
                      "load_rss_mb": round((loaded - rss0) / 1024),
                      "peak_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024),
                      "file_mb": round(size / 2**20)}))


def probe_and_save(name: str) -> None:
    out = subprocess.run([sys.executable, "-m", "evals.embedders", "probe", name],
                         capture_output=True, text=True, check=True).stdout.strip().splitlines()[-1]
    name = label_of(name)
    data = json.loads(OUT.read_text())
    for m in data["models"]:
        if m["name"] == name or m["name"].startswith(name + "@"):
            m["probe"] = json.loads(out)
    OUT.write_text(json.dumps(data, indent=1))
    print(name, out, flush=True)


def interval(a: np.ndarray, b: np.ndarray, n: int = 4000) -> tuple[float, float, float]:
    """Mean difference b - a with a paired bootstrap 95% interval, in points."""
    d = b - a
    rng = np.random.default_rng(0)
    boot = d[rng.integers(0, len(d), (n, len(d)))].mean(1)
    return tuple(round(100 * float(x), 1) for x in (d.mean(), *np.percentile(boot, [2.5, 97.5])))


def report() -> dict:
    """Dense recall@8 per test. Raw models are compared with bge-small before its adapter; models
    with an adapter, with production (bge-small and its adapter). Intervals are paired bootstraps."""
    data = json.loads(OUT.read_text())
    base = np.load(SCORES / "bge-small.npz")
    table = {}
    for m in data["models"]:
        s = np.load(SCORES / f"{m['name']}.npz")
        row = {}
        for test in TESTS:
            raw = s[f"{test}|before|dense"][:, 2]
            cell = {"raw": round(100 * float(raw.mean()), 1),
                    "raw_vs_bge_small_raw": interval(base[f"{test}|before|dense"][:, 2], raw)}
            if f"{test}|after|dense" in s:
                tuned = s[f"{test}|after|dense"][:, 2]
                cell["adapted"] = round(100 * float(tuned.mean()), 1)
                cell["adapted_vs_production"] = interval(base[f"{test}|after|dense"][:, 2], tuned)
            row[test] = cell
        table[m["name"]] = {"tests": row, "probe": m.get("probe")}
        p = m.get("probe") or {}
        print(f"{m['name']:18s}", " | ".join(
            f"{c['raw']:5.1f}" + (f" ({c['adapted']:5.1f})" if "adapted" in c else "         ")
            for c in row.values()),
            f"| {p.get('seconds_per_1000_passages', '?')} s/1k {p.get('query_ms_p50', '?')} ms {p.get('peak_rss_mb', '?')} MB")
    data["report"] = table
    OUT.write_text(json.dumps(data, indent=1))
    return table


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "probe", "measure", "report"])
    ap.add_argument("name", nargs="?")
    a = ap.parse_args()
    if a.cmd == "run":
        run(a.name)
    elif a.cmd == "probe":
        probe(a.name)
    elif a.cmd == "measure":
        probe_and_save(a.name)
    else:
        report()


if __name__ == "__main__":
    main()
