"""Fine-tune the embedding model on contract questions, export it as int8 ONNX, and check the export.

Meant for a free GPU (Colab or Kaggle). Self-contained: needs only the files in data/train and

  pip install -U "sentence-transformers>=5" datasets onnx onnxruntime tokenizers

Typical runs (see train/README.md):

  python embedder_finetune.py --base BAAI/bge-small-en-v1.5 --out runs/bge-small-ft
  python embedder_finetune.py --base BAAI/bge-small-en-v1.5 --out runs/bge-small-seen --seen-only
  python embedder_finetune.py --base BAAI/bge-small-en-v1.5 --out runs/smoke --max-steps 3 --rows 64

The loss is in-batch negatives plus five mined hard negatives per question (cached, so the batch
can be large on a small GPU). CUAD asks the same 41 questions of every contract, so identical
questions would be each other's false negatives in a batch; the no-duplicates sampler keeps them
apart. The checkpoint is chosen on the validation contracts, never on the test contracts.

Output: <out>/model (sentence-transformers), <out>/onnx/model_quantized.onnx + tokenizer.json (the
form the app loads), <out>/report.json (validation recall before and after, parity of the export).
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np

QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


def load_rows(path: Path, seen_only: bool, limit: int) -> list[dict]:
    rows = [json.loads(x) for x in path.read_text().splitlines()]
    if seen_only:
        rows = [r for r in rows if r["seen"]]
    return rows[:limit] if limit else rows


class ContractRecall:
    """Chunk-level recall at 1, 4 and 8, searching only inside the question's contract, as the app does."""

    def __init__(self, data: Path, prefix: str, limit: int = 0):
        self.corpus = json.loads((data / "val_corpus.json").read_text())
        self.queries = [json.loads(x) for x in (data / "val_queries.jsonl").read_text().splitlines()]
        if limit:
            self.queries = self.queries[:limit]
            keep = {q["contract"] for q in self.queries}
            self.corpus = {f: t for f, t in self.corpus.items() if f in keep}
        self.prefix = prefix
        self.primary_metric = "val_score"
        self.greater_is_better = True
        self.name = ""

    def scores(self, encode_passages, encode_queries) -> dict:
        vecs = {f: encode_passages(t) for f, t in self.corpus.items()}
        qv = encode_queries([q["query"] for q in self.queries])
        out = {"seen": [], "unseen": []}
        for q, v in zip(self.queries, qv):
            order = np.argsort(-(vecs[q["contract"]] @ v))
            hit = [len(set(order[:k]) & set(q["positives"])) / len(q["positives"]) for k in (1, 4, 8)]
            out["seen" if q["seen"] else "unseen"].append(hit)
        res = {}
        for part, v in out.items():
            if v:
                m = np.mean(v, axis=0)
                res.update({f"val_{part}_recall@{k}": round(float(x), 4) for k, x in zip((1, 4, 8), m)})
        allv = np.mean(out["seen"] + out["unseen"], axis=0)
        res.update({f"val_recall@{k}": round(float(x), 4) for k, x in zip((1, 4, 8), allv)})
        res["val_score"] = round(float((allv[1] + allv[2]) / 2), 4)
        return res

    def __call__(self, model, output_path=None, epoch=-1, steps=-1) -> dict:
        enc = lambda t: model.encode(t, batch_size=64, normalize_embeddings=True,  # noqa: E731
                                     convert_to_numpy=True, show_progress_bar=False)
        return self.scores(enc, lambda qs: enc([self.prefix + q for q in qs]))


def as_evaluator(rec: ContractRecall):
    """Wrap the scorer in the library's evaluator base class so the trainer can select on it."""
    try:
        from sentence_transformers.sentence_transformer.evaluation import SentenceEvaluator
    except ImportError:
        from sentence_transformers.evaluation import SentenceEvaluator

    class Wrapped(SentenceEvaluator):
        def __init__(self):
            super().__init__()
            self.primary_metric = rec.primary_metric
            self.greater_is_better = True

        def __call__(self, model, output_path=None, epoch=-1, steps=-1):
            res = rec(model)
            print(f"  eval epoch {epoch} step {steps}: {res}", flush=True)
            return res

    return Wrapped()


def train(a) -> None:
    import torch
    from datasets import Dataset
    from sentence_transformers import (
        SentenceTransformer,
        SentenceTransformerTrainer,
        SentenceTransformerTrainingArguments,
        losses,
    )
    from sentence_transformers.training_args import BatchSamplers

    torch.manual_seed(a.seed)
    data, out = Path(a.data), Path(a.out)
    rows = load_rows(data / "embedder_train.jsonl", a.seen_only, a.rows)
    negs = sorted(k for k in rows[0] if k.startswith("negative_"))[:a.negatives]
    ds = Dataset.from_list([{"anchor": r["anchor"], "positive": r["positive"],
                             **{k: r[k] for k in negs}} for r in rows])
    print(f"{len(ds)} training rows, {len(negs)} hard negatives each", flush=True)

    model = SentenceTransformer(a.base, device="cuda" if torch.cuda.is_available() else "cpu")
    model.max_seq_length = a.max_tokens
    rec = ContractRecall(data, QUERY_PREFIX, a.val_limit)
    before = rec(model)
    print("before:", before, flush=True)

    if a.guide:
        guide = SentenceTransformer(a.base, device=model.device)
        loss = losses.CachedGISTEmbedLoss(model, guide, mini_batch_size=a.mini_batch)
    else:
        loss = losses.CachedMultipleNegativesRankingLoss(model, mini_batch_size=a.mini_batch)
    if a.matryoshka:
        loss = losses.MatryoshkaLoss(model, loss, [int(d) for d in a.matryoshka.split(",")])

    steps_per_epoch = max(1, len(ds) // a.batch)
    eval_steps = max(1, min(steps_per_epoch // 2, 200)) if not a.max_steps else a.max_steps
    args = SentenceTransformerTrainingArguments(
        output_dir=str(out / "checkpoints"),
        num_train_epochs=a.epochs,
        max_steps=a.max_steps or -1,
        per_device_train_batch_size=a.batch,
        learning_rate=a.lr,
        warmup_ratio=0.1,
        weight_decay=0.01,
        fp16=torch.cuda.is_available(),
        batch_sampler=BatchSamplers.NO_DUPLICATES,
        prompts={"anchor": QUERY_PREFIX},
        eval_strategy="steps",
        eval_steps=eval_steps,
        save_strategy="steps",
        save_steps=eval_steps,
        save_total_limit=2,
        load_best_model_at_end=True,
        metric_for_best_model="val_score",
        greater_is_better=True,
        logging_steps=max(1, eval_steps // 4),
        report_to="none",
        seed=a.seed,
    )
    trainer = SentenceTransformerTrainer(model=model, args=args, train_dataset=ds, loss=loss,
                                         evaluator=as_evaluator(rec))
    t0 = time.time()
    trainer.train()
    minutes = round((time.time() - t0) / 60, 1)
    after = rec(model)
    print("after:", after, flush=True)
    model.save(str(out / "model"))
    report = {"base": a.base, "rows": len(ds), "seen_only": a.seen_only, "settings": vars(a),
              "train_minutes": minutes, "device": str(model.device),
              "val_before": before, "val_after": after}
    (out / "report.json").write_text(json.dumps(report, indent=1))
    export(out / "model", out / "onnx")
    report["parity"] = parity(out / "model", out / "onnx", rec)
    (out / "report.json").write_text(json.dumps(report, indent=1))
    print(json.dumps({k: report[k] for k in ("train_minutes", "parity")}), flush=True)


def export(src: Path, dst: Path) -> None:
    """The bare encoder as ONNX (last hidden state, pooling is done by the app), then int8 weights."""
    import torch
    from onnxruntime.quantization import QuantType, quantize_dynamic
    from sentence_transformers import SentenceTransformer

    st = SentenceTransformer(str(src), device="cpu")
    enc = st[0].auto_model.eval()
    tok = st.tokenizer
    dst.mkdir(parents=True, exist_ok=True)
    sample = tok(["a short clause", "another clause that is a little longer"], padding=True,
                 return_tensors="pt")
    names = [k for k in ("input_ids", "attention_mask", "token_type_ids") if k in sample]

    class Bare(torch.nn.Module):
        def __init__(self, m):
            super().__init__()
            self.m = m

        def forward(self, *xs):
            return self.m(**dict(zip(names, xs))).last_hidden_state

    torch.onnx.export(Bare(enc), tuple(sample[k] for k in names), str(dst / "model.onnx"),
                      input_names=names, output_names=["last_hidden_state"],
                      dynamic_axes={**{k: {0: "batch", 1: "seq"} for k in names},
                                    "last_hidden_state": {0: "batch", 1: "seq"}},
                      opset_version=17, dynamo=False)
    # Per-channel int8 keeps cosine to the float model near 0.99; per-tensor int8 measured 0.97.
    quantize_dynamic(str(dst / "model.onnx"), str(dst / "model_quantized.onnx"),
                     weight_type=QuantType.QInt8, per_channel=True)
    tok.save_pretrained(str(dst))
    (dst / "pooling.json").write_text(json.dumps({"pooling": "cls", "dim": st.get_sentence_embedding_dimension(),
                                                  "query_prefix": QUERY_PREFIX}))


def onnx_encoder(folder: Path, file: str):
    import onnxruntime as ort
    from tokenizers import Tokenizer
    sess = ort.InferenceSession(str(folder / file), providers=["CPUExecutionProvider"])
    inputs = {i.name for i in sess.get_inputs()}
    tok = Tokenizer.from_file(str(folder / "tokenizer.json"))
    tok.enable_truncation(512)
    tok.enable_padding()

    def encode(texts: list[str]) -> np.ndarray:
        out = []
        for at in range(0, len(texts), 16):
            e = tok.encode_batch(texts[at:at + 16])
            feed = {"input_ids": np.array([x.ids for x in e], dtype=np.int64),
                    "attention_mask": np.array([x.attention_mask for x in e], dtype=np.int64),
                    "token_type_ids": np.array([x.type_ids for x in e], dtype=np.int64)}
            h = sess.run(None, {k: v for k, v in feed.items() if k in inputs})[0][:, 0]
            out.append(h / np.linalg.norm(h, axis=1, keepdims=True))
        return np.concatenate(out) if out else np.zeros((0, 1), np.float32)
    return encode


def parity(model_dir: Path, onnx_dir: Path, rec: ContractRecall) -> dict:
    """The int8 file must embed like the trained model and rank validation chunks the same way."""
    from sentence_transformers import SentenceTransformer
    st = SentenceTransformer(str(model_dir), device="cpu")
    texts = [t for ts in rec.corpus.values() for t in ts][:128]
    ref = st.encode(texts, normalize_embeddings=True, convert_to_numpy=True)
    res = {}
    for file in ("model.onnx", "model_quantized.onnx"):
        enc = onnx_encoder(onnx_dir, file)
        cos = (enc(texts) * ref).sum(1)
        res[file] = {"mean_cosine": round(float(cos.mean()), 4), "min_cosine": round(float(cos.min()), 4)}
    q8 = onnx_encoder(onnx_dir, "model_quantized.onnx")
    res["val_int8"] = rec.scores(q8, lambda qs: q8([QUERY_PREFIX + q for q in qs]))
    res["ok"] = res["model_quantized.onnx"]["mean_cosine"] >= 0.98
    (onnx_dir / "model.onnx").unlink(missing_ok=True)          # keep only the file the app loads
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="BAAI/bge-small-en-v1.5")
    ap.add_argument("--data", default="data/train")
    ap.add_argument("--out", required=True)
    ap.add_argument("--epochs", type=float, default=2)
    ap.add_argument("--batch", type=int, default=32, help="questions per batch; at most ~40 with CUAD alone")
    ap.add_argument("--mini-batch", type=int, default=16, help="what fits in GPU memory at once")
    ap.add_argument("--lr", type=float, default=3e-5)
    ap.add_argument("--negatives", type=int, default=5)
    ap.add_argument("--max-tokens", type=int, default=512)
    ap.add_argument("--matryoshka", default="", help="e.g. 384,256,128")
    ap.add_argument("--guide", action="store_true", help="GIST loss with the base model as guide")
    ap.add_argument("--seen-only", action="store_true", help="train on half the question types")
    ap.add_argument("--rows", type=int, default=0, help="limit rows (smoke test)")
    ap.add_argument("--val-limit", type=int, default=0, help="limit validation questions (smoke test)")
    ap.add_argument("--max-steps", type=int, default=0)
    ap.add_argument("--seed", type=int, default=0)
    train(ap.parse_args())


if __name__ == "__main__":
    main()
