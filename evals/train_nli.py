"""Fine-tune the local contradiction model on contract sentence pairs, and export it for ONNX Runtime.

  python -m evals.train_nli BASE OUT_DIR      needs PyTorch and transformers (a separate training environment)

Trains on the train part of data/bench/pairs.jsonl only. The dev part picks the checkpoint; the test part is left alone
for the report. The three labels map onto the model's own head: a clash is a contradiction, a restatement an
entailment, and a different clause neutral, so nothing is learned from scratch.
"""

from __future__ import annotations

import json
import os
import random
import sys
import time
from pathlib import Path

import numpy as np

from .nli import auroc

PAIRS = Path("data/bench/pairs.jsonl")


def main() -> None:
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    torch.manual_seed(0)
    torch.set_num_threads(3)
    base, out = sys.argv[1], Path(sys.argv[2])
    device = "cuda" if torch.cuda.is_available() else "cpu"
    tok = AutoTokenizer.from_pretrained(base)
    model = AutoModelForSequenceClassification.from_pretrained(base).to(device)
    names = {v.lower(): k for k, v in model.config.id2label.items()}
    head = {"clash": next(i for v, i in names.items() if "contra" in v), "agree": next(i for v, i in names.items() if "entail" in v),
            "other": next(i for v, i in names.items() if "neutral" in v)}
    rows = [json.loads(x) for x in PAIRS.read_text().splitlines()]
    train = [r for r in rows if r["part"] == "train"]
    dev = [r for r in rows if r["part"] == "dev"]
    rng = random.Random(0)
    # Both orders, since the app scores a pair in both.
    # One order each, chosen at random, keeps training short on a small CPU.
    examples = [(r["a"], r["b"], head[r["label"]]) if rng.random() < 0.5 else (r["b"], r["a"], head[r["label"]]) for r in train]
    # The word table is most of the model. Contract words are ordinary English, so it stays as it is, which also keeps
    # the optimiser's memory small.
    # On a GPU the whole model can train (NLI_FREEZE_WORDS=0) and run longer (NLI_EPOCHS, NLI_BATCH).
    if os.environ.get("NLI_FREEZE_WORDS", "1") == "1":
        for name, w in model.named_parameters():
            if "word_embeddings" in name:
                w.requires_grad = False
    epochs, batch = int(os.environ.get("NLI_EPOCHS", 1)), int(os.environ.get("NLI_BATCH", 8))
    lr = float(os.environ.get("NLI_LR", 4e-5))
    steps = epochs * len(examples) // batch
    opt = torch.optim.AdamW([w for w in model.parameters() if w.requires_grad], lr=lr, weight_decay=0.01)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=lr, total_steps=steps, pct_start=0.06, anneal_strategy="linear")

    def score(data: list[dict]) -> np.ndarray:
        model.eval()
        out_ = np.zeros(len(data))
        with torch.inference_mode():
            for s in range(0, len(data), 16):
                part = data[s:s + 16]
                enc = tok([r["a"] for r in part], [r["b"] for r in part], truncation=True, max_length=128, padding=True, return_tensors="pt")
                z = model(**enc.to(device)).logits
                out_[s:s + 16] = torch.softmax(z, -1)[:, head["clash"]].float().cpu().numpy()
        model.train()
        return out_

    def dev_auroc() -> float:
        s = score(dev)
        y = np.array([r["label"] == "clash" for r in dev])
        return auroc(s[y], s[~y])

    dev = dev[::3]
    best = dev_auroc()
    print(f"before training: dev AUROC {best:.3f}", flush=True)
    model.train()
    t0, step = time.time(), 0
    for epoch in range(epochs):
        rng.shuffle(examples)
        for s in range(0, len(examples) - batch + 1, batch):
            part = examples[s:s + batch]
            enc = tok([a for a, _, _ in part], [b for _, b, _ in part], truncation=True, max_length=128, padding=True, return_tensors="pt").to(device)
            loss = torch.nn.functional.cross_entropy(model(**enc).logits, torch.tensor([y for _, _, y in part], device=device))
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sched.step()
            opt.zero_grad()
            step += 1
            if step % 50 == 0:
                print(f"step {step}/{steps} loss {loss.item():.3f} {time.time() - t0:.0f}s", flush=True)
        now = dev_auroc()
        print(f"epoch {epoch + 1}: dev AUROC {now:.3f}", flush=True)
        if now > best:
            best = now
            model.save_pretrained(out)
            tok.save_pretrained(out)
    print(f"best dev AUROC {best:.3f}; saved to {out}" if (out / "config.json").exists() else "no improvement; nothing saved")


def export(src: str, dst: str) -> None:
    """ONNX with int8 weights, the same form the app loads."""
    import torch
    from onnxruntime.quantization import QuantType, quantize_dynamic
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    tok = AutoTokenizer.from_pretrained(src)
    model = AutoModelForSequenceClassification.from_pretrained(src).eval()
    Path(dst).mkdir(parents=True, exist_ok=True)
    enc = tok(["a"], ["b"], return_tensors="pt")
    names = [k for k in ("input_ids", "attention_mask", "token_type_ids") if k in enc]
    torch.onnx.export(model, tuple(enc[k] for k in names), f"{dst}/model.onnx", input_names=names, output_names=["logits"],
                      dynamic_axes={k: {0: "batch", 1: "seq"} for k in names} | {"logits": {0: "batch"}}, opset_version=17, dynamo=False)
    quantize_dynamic(f"{dst}/model.onnx", f"{dst}/model_quint8.onnx", weight_type=QuantType.QUInt8)
    Path(f"{dst}/model.onnx").unlink()
    tok.save_pretrained(dst)
    (Path(dst) / "config.json").write_text(json.dumps(model.config.to_dict(), indent=1))


if __name__ == "__main__":
    export(sys.argv[2], sys.argv[3]) if sys.argv[1] == "export" else main()
