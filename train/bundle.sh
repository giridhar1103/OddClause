#!/bin/bash
# Pack what a free GPU notebook needs: the training scripts, the prepared data and the NLI pairs.
# Run from the repository root after `python -m train.prepare`. Writes data/colab_bundle.zip.
set -euo pipefail
test -f data/train/manifest.json || { echo "run: python -m train.prepare"; exit 1; }
PAIRS=${PAIRS:-data/bench/pairs.jsonl}
test -f "$PAIRS" || { echo "missing $PAIRS (set PAIRS=path)"; exit 1; }
rm -f data/colab_bundle.zip
tmp=$(mktemp -d)
mkdir -p "$tmp/train" "$tmp/evals" "$tmp/data/train" "$tmp/data/bench"
cp train/embedder_finetune.py train/reranker_finetune.py "$tmp/train/"
touch "$tmp/train/__init__.py"
cp evals/nli.py evals/train_nli.py "$tmp/evals/"
touch "$tmp/evals/__init__.py"
cp data/train/*.json data/train/*.jsonl "$tmp/data/train/"
cp "$PAIRS" "$tmp/data/bench/pairs.jsonl"
python3 -c "import shutil, sys; shutil.make_archive('data/colab_bundle', 'zip', sys.argv[1])" "$tmp"
rm -rf "$tmp"
ls -lh data/colab_bundle.zip
