# Training

Fine-tuning for the three local models: the embedder, the reranker and the contradiction (NLI)
model. The plan, the reasons and the acceptance bar are in the training plan note; this file is the
how-to.

## Splits

All scripts use the splits in `evals/adapter.py`:

| Part | Contracts | Used for |
|---|---|---|
| train | CUAD contracts outside the two sets below; ACORD train queries | fitting |
| val | 40 CUAD contracts | picking a checkpoint |
| test | LegalBench-RAG mini split: 48 contracts, 388 questions | the final number, once |

ContractNLI is kept out of embedder training so the NDA test stays a test on a different kind of
document. ACORD clauses that also appear in a val or test contract are dropped (403 of 3,931).
`data/train/manifest.json` lists every contract in each part.

## Steps

On the server (CPU):

```
venv-train/bin/python -m train.prepare                                 # about 30 minutes
PAIRS=/root/clauselight-next/data/bench/pairs.jsonl train/bundle.sh     # data/colab_bundle.zip
```

On a free GPU: open `train/finetune.ipynb` in Colab or Kaggle with a T4, upload the bundle, run all
cells (about an hour), download `runs.zip`.

Back on the server, unzip into `data/runs/` and evaluate on the test split:

```
venv-train/bin/python -m evals.embedders run local:data/runs/bge-small-ft/onnx
venv-train/bin/python -m evals.embedders run local:data/runs/bge-small-seen/onnx
venv-train/bin/python -m evals.embedders report
venv-train/bin/python -m evals.retrieval --quick --contract-only \
    --embedder data/runs/bge-small-ft/onnx \
    --adapter data/evalcache/embedders/bge-small-ft.adapter.npy \
    --reranker data/runs/ettin-ft/onnx/model.onnx
```

## Export

Models are served as ONNX on CPU. The embedder uses per-channel int8 (cosine 0.991 to the float
model; per-tensor int8 gave 0.975). The reranker is sensitive to int8, so the float file is kept as
well. The published int8 reranker that production uses ranks with a correlation of only 0.936 to
its own float version. Each run writes `report.json` with validation recall before and after
training and a parity check of the exported files.

## Smoke tests

```
venv-train/bin/python -m train.prepare --contracts 20
venv-train/bin/python -m train.embedder_finetune --out data/runs/smoke --rows 64 --max-steps 3 --batch 8 --mini-batch 4 --val-limit 20
venv-train/bin/python -m train.reranker_finetune --out data/runs/rsmoke --rows 16 --max-steps 2 --val-limit 5 --max-tokens 128 --batch 4
venv-train/bin/python -m train.reranker_finetune check cross-encoder/ettin-reranker-17m-v1
```

The embedder smoke test takes about 12 minutes on two shared CPU threads and peaks near 3 GB, so
run it only when the box is quiet.
