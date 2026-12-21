"""Fine-tune the 17M reranker on contract questions and export it in the layout the app loads.

Uses the same data/train files as embedder_finetune.py. Small enough to train on a free GPU in
minutes, or on this server's CPU overnight.

  pip install -U "sentence-transformers>=5" datasets onnx onnxruntime tokenizers
  python reranker_finetune.py --out runs/ettin-ft
  python reranker_finetune.py --out runs/ettin-distil --teacher BAAI/bge-reranker-v2-m3   (GPU)
  python reranker_finetune.py --out runs/smoke --rows 32 --max-steps 2 --val-limit 10

Default loss: each question against its answer and five mined hard negatives (listwise softmax).
With --teacher, a large reranker scores every pair first and the small one learns the teacher's
margins (MarginMSE), which usually transfers more than the labels alone.

Output: <out>/model (sentence-transformers CrossEncoder), <out>/onnx/ with model.onnx (float),
model_quantized.onnx (int8),
tokenizer.json and the 2_Dense, 3_LayerNorm, 4_Dense heads, <out>/report.json.
"""

from __future__ import annotations

import argparse
import json
import shutil
import time
from pathlib import Path

import numpy as np

BASE = "cross-encoder/ettin-reranker-17m-v1"


class RerankRecall:
    """Validation recall at 1, 4 and 8 after reranking the top 30 of the production first stage.
    For simplicity the candidates are the question's positives plus its contract's other chunks, in
    file order, capped at 30; good enough to pick a checkpoint, not a reported number."""

    def __init__(self, data: Path, limit: int = 0):
        self.corpus = json.loads((data / "val_corpus.json").read_text())
        self.queries = [json.loads(x) for x in (data / "val_queries.jsonl").read_text().splitlines()]
        if limit:
            self.queries = self.queries[:limit]
        self.primary_metric = "val_score"

    def candidates(self, q) -> list[int]:
        texts = self.corpus[q["contract"]]
        rest = [i for i in range(len(texts)) if i not in q["positives"]]
        return (q["positives"] + rest)[:30]

    def __call__(self, score_pairs) -> dict:
        hits = []
        for q in self.queries:
            cand = self.candidates(q)
            texts = self.corpus[q["contract"]]
            s = score_pairs([(q["query"], texts[i]) for i in cand])
            # Positives come first in the list, so ties go against them: no free wins.
            order = [cand[i] for i in np.lexsort((-np.arange(len(cand)), -s))]
            pos = set(q["positives"])
            hits.append([len(set(order[:k]) & pos) / len(pos) for k in (1, 4, 8)])
        m = np.mean(hits, axis=0)
        res = {f"val_recall@{k}": round(float(x), 4) for k, x in zip((1, 4, 8), m)}
        res["val_score"] = round(float((m[0] + m[1]) / 2), 4)
        return res


def train(a) -> None:
    import torch
    from datasets import Dataset
    from sentence_transformers.cross_encoder import (
        CrossEncoder,
        CrossEncoderTrainer,
        CrossEncoderTrainingArguments,
        losses,
    )

    torch.manual_seed(a.seed)
    data, out = Path(a.data), Path(a.out)
    rows = [json.loads(x) for x in (data / "embedder_train.jsonl").read_text().splitlines()]
    rows = rows[:a.rows] if a.rows else rows
    negs = sorted(k for k in rows[0] if k.startswith("negative_"))[:a.negatives]
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = CrossEncoder(a.base, device=device, max_length=a.max_tokens)
    rec = RerankRecall(data, a.val_limit)

    def scorer(m):
        return lambda pairs: np.asarray(m.predict(pairs, batch_size=32, show_progress_bar=False))

    before = rec(scorer(model))
    print("before:", before, flush=True)

    if a.teacher:
        teacher = CrossEncoder(a.teacher, device=device, max_length=a.max_tokens)
        flat = []
        for r in rows:
            sp = float(teacher.predict([(r["anchor"], r["positive"])], show_progress_bar=False)[0])
            sn = teacher.predict([(r["anchor"], r[k]) for k in negs], show_progress_bar=False)
            flat += [{"query": r["anchor"], "positive": r["positive"], "negative": r[k],
                      "label": sp - float(s)} for k, s in zip(negs, sn)]
        ds = Dataset.from_list(flat)
        loss = losses.MarginMSELoss(model)
        del teacher
    else:
        ds = Dataset.from_list([{"query": r["anchor"], "positive": r["positive"],
                                 **{k: r[k] for k in negs}} for r in rows])
        loss = losses.MultipleNegativesRankingLoss(model, num_negatives=len(negs))
    print(f"{len(ds)} training rows", flush=True)

    try:
        from sentence_transformers.base.evaluation import SentenceEvaluator
    except ImportError:
        from sentence_transformers.evaluation import SentenceEvaluator

    class Wrapped(SentenceEvaluator):
        def __init__(self):
            super().__init__()
            self.primary_metric = "val_score"
            self.greater_is_better = True

        def __call__(self, m, output_path=None, epoch=-1, steps=-1):
            res = rec(scorer(m))
            print(f"  eval epoch {epoch} step {steps}: {res}", flush=True)
            return res

    steps_per_epoch = max(1, len(ds) // a.batch)
    eval_steps = a.max_steps or max(1, min(steps_per_epoch // 2, 300))
    args = CrossEncoderTrainingArguments(
        output_dir=str(out / "checkpoints"), num_train_epochs=a.epochs, max_steps=a.max_steps or -1,
        per_device_train_batch_size=a.batch, learning_rate=a.lr, warmup_ratio=0.1, weight_decay=0.01,
        fp16=torch.cuda.is_available(), eval_strategy="steps", eval_steps=eval_steps,
        save_strategy="steps", save_steps=eval_steps, save_total_limit=2, load_best_model_at_end=True,
        metric_for_best_model="val_score", greater_is_better=True, logging_steps=max(1, eval_steps // 4),
        report_to="none", seed=a.seed)
    trainer = CrossEncoderTrainer(model=model, args=args, train_dataset=ds, loss=loss, evaluator=Wrapped())
    t0 = time.time()
    trainer.train()
    after = rec(scorer(model))
    print("after:", after, flush=True)
    model.save(str(out / "model"))
    report = {"base": a.base, "teacher": a.teacher, "rows": len(ds), "settings": vars(a),
              "train_minutes": round((time.time() - t0) / 60, 1), "device": device,
              "val_before": before, "val_after": after}
    export(out / "model", out / "onnx")
    report["parity"] = parity(out / "model", out / "onnx", rec)
    (out / "report.json").write_text(json.dumps(report, indent=1))
    print(json.dumps({k: report[k] for k in ("train_minutes", "parity")}), flush=True)


def export(src: Path, dst: Path) -> None:
    """Encoder to ONNX with uint8 weights; the scoring head stays as safetensors, as the app expects."""
    import torch
    from onnxruntime.quantization import QuantType, quantize_dynamic
    from transformers import AutoModel, AutoTokenizer

    tok = AutoTokenizer.from_pretrained(str(src))
    enc = AutoModel.from_pretrained(str(src)).eval()
    dst.mkdir(parents=True, exist_ok=True)
    # Two pairs of different lengths, so the traced graph includes padding.
    sample = tok(["question", "a longer question about the contract"],
                 ["a clause", "a clause that runs a little longer than the first one does"],
                 padding=True, return_tensors="pt")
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
    # This encoder is sensitive to int8: per-tensor or signed int8 scrambled its ranking (rank
    # correlation 0.33 to 0.90). Unsigned, per-channel, matrix products only kept 0.93, close to the
    # published file (0.94). The float file is kept too; at 17M parameters it is cheap to serve.
    quantize_dynamic(str(dst / "model.onnx"), str(dst / "model_quantized.onnx"),
                     weight_type=QuantType.QUInt8, per_channel=True, op_types_to_quantize=["MatMul"])
    tok.save_pretrained(str(dst))
    for part in ("1_Pooling", "2_Dense", "3_LayerNorm", "4_Dense"):
        if (src / part).exists():
            shutil.copytree(src / part, dst / part, dirs_exist_ok=True)


def parity(model_dir: Path, onnx_dir: Path, rec: RerankRecall) -> dict:
    """Scores from the ONNX encoder plus the stored head must match the trained model."""
    import math

    import onnxruntime as ort
    from safetensors.numpy import load_file
    from sentence_transformers.cross_encoder import CrossEncoder
    from tokenizers import Tokenizer

    ce = CrossEncoder(str(model_dir), device="cpu")
    tok = Tokenizer.from_file(str(onnx_dir / "tokenizer.json"))
    tok.enable_truncation(ce.max_length or 512)
    tok.enable_padding()
    dense = load_file(str(onnx_dir / "2_Dense/model.safetensors"))["linear.weight"].T
    ln = load_file(str(onnx_dir / "3_LayerNorm/model.safetensors"))
    o = load_file(str(onnx_dir / "4_Dense/model.safetensors"))
    erf = np.vectorize(math.erf, otypes=[np.float32])
    res = {}
    pairs = [(q["query"], rec.corpus[q["contract"]][i]) for q in rec.queries[:16] for i in rec.candidates(q)[:4]]
    ref = np.asarray(ce.predict(pairs, show_progress_bar=False))
    for file in ("model.onnx", "model_quantized.onnx"):
        sess = ort.InferenceSession(str(onnx_dir / file), providers=["CPUExecutionProvider"])
        inputs = {i.name for i in sess.get_inputs()}
        got = []
        for at in range(0, len(pairs), 16):
            e = tok.encode_batch(pairs[at:at + 16])
            feed = {"input_ids": np.array([x.ids for x in e], dtype=np.int64),
                    "attention_mask": np.array([x.attention_mask for x in e], dtype=np.int64),
                    "token_type_ids": np.array([x.type_ids for x in e], dtype=np.int64)}
            x = sess.run(None, {k: v for k, v in feed.items() if k in inputs})[0][:, 0] @ dense
            x = x * 0.5 * (1 + erf(x / math.sqrt(2)))
            x = (x - x.mean(1, keepdims=True)) / np.sqrt(x.var(1, keepdims=True) + 1e-5)
            got.append((x * ln["norm.weight"] + ln["norm.bias"]) @ o["linear.weight"][0] + o["linear.bias"][0])
        got = np.concatenate(got)
        res[file] = {"max_abs_diff": round(float(np.abs(got - ref).max()), 4),
                     "rank_corr": round(float(np.corrcoef(np.argsort(np.argsort(got)),
                                                          np.argsort(np.argsort(ref)))[0, 1]), 4)}
    res["ok"] = res["model.onnx"]["rank_corr"] >= 0.99
    return res


def check(model_dir: str, data: str) -> None:
    """Export and parity only, for a model that is already trained (or the published one)."""
    from sentence_transformers.cross_encoder import CrossEncoder
    src = Path(model_dir)
    if not src.exists():
        src = Path("data/runs/published")
        CrossEncoder(model_dir, device="cpu").save(str(src))
    export(src, src.parent / (src.name + "-onnx"))
    print(json.dumps(parity(src, src.parent / (src.name + "-onnx"), RerankRecall(Path(data), 16))))


def main() -> None:
    import sys
    if sys.argv[1:2] == ["check"]:
        return check(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "data/train")
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=BASE)
    ap.add_argument("--teacher", default="")
    ap.add_argument("--data", default="data/train")
    ap.add_argument("--out", required=True)
    ap.add_argument("--epochs", type=float, default=1)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--lr", type=float, default=2e-5)
    ap.add_argument("--negatives", type=int, default=5)
    ap.add_argument("--max-tokens", type=int, default=512)
    ap.add_argument("--rows", type=int, default=0)
    ap.add_argument("--val-limit", type=int, default=0)
    ap.add_argument("--max-steps", type=int, default=0)
    ap.add_argument("--seed", type=int, default=0)
    train(ap.parse_args())


if __name__ == "__main__":
    main()
