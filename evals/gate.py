"""Fail when retrieval drops below the recorded floor. Runs in CI after `retrieval --quick`."""

import json
import sys
from pathlib import Path

# Recall at 8 passages within one contract, in percent. Raise this when the score improves.
FLOOR = 86.0

if __name__ == "__main__":
    rows = json.loads(Path("data/evals/retrieval_quick.json").read_text())["results"]
    got = next(r for r in rows if r["scope"] == "contract" and r["mode"] == "fused")
    recall = got["all"]["recall"][3]
    print(f"recall@8 {recall}% (floor {FLOOR}%)")
    sys.exit(recall < FLOOR)
