"""End-to-end answer test on whole PDFs, scored against lawyers' labels without a judge model.

  python -m evals.answers        all six contracts
  python -m evals.answers 1      only the first, as a quick check (nothing is published)

For each contract, questions are drawn from clause types the CUAD lawyers found in it and from types
they found to be absent. An answer is right when it quotes text the lawyers marked, or, for a type
they marked absent, when it says the contract does not cover it or answers "No".

The first SKIP eligible contracts were used while building the app and are left out of the result.
"""

from __future__ import annotations

import json
import random
import statistics
import sys
import time
import zlib
from pathlib import Path

from huggingface_hub import HfApi, hf_hub_download

from clauselight import db, ingest, llm, seed, verify
from clauselight.answer import Answerer

from . import legalbench

OUT = Path("evals/results/answers.json")
REPO = "theatticusproject/cuad"
CONTRACTS, EACH, SKIP = 6, 3, 6

ASK = {
    "Governing Law": "Which state or country's law applies to this agreement?",
    "Anti-Assignment": "Can either side hand this agreement over to another company?",
    "Cap On Liability": "Is there a limit on how much one side can owe the other?",
    "Termination For Convenience": "Can either side walk away without giving a reason?",
    "Renewal Term": "What happens when the term runs out, does it renew?",
    "Non-Compete": "Does this stop anyone from running a competing business?",
    "Audit Rights": "Can one side inspect the other's books or records?",
    "Insurance": "Does anyone have to carry insurance?",
    "Ip Ownership Assignment": "Does anyone hand over ownership of intellectual property?",
    "No-Solicit Of Employees": "Are there limits on hiring the other side's employees?",
    "Liquidated Damages": "Is there a fixed amount payable if someone breaks or ends this early?",
    "Most Favored Nation": "Does either side promise the other its best price or terms?",
    "Source Code Escrow": "Is any source code held in escrow?",
    "Change Of Control": "What happens if one of the companies is sold or merges?",
}


def choose() -> list[tuple[str, str, dict]]:
    """Contracts outside the retrieval test set and the samples, of a typical length."""
    data = json.load(open(hf_hub_download(REPO, "CUAD_v1/CUAD_v1.json", repo_type="dataset")))
    files = {Path(f).stem.lower(): f for f in HfApi().list_repo_files(REPO, repo_type="dataset")
             if f.lower().endswith(".pdf")}
    used = {t[:1500] for t in legalbench.mini(*legalbench.load())[0].values()}
    samples = {Path(s).stem.lower() for s in seed.SAMPLES}
    out = []
    for d in sorted(data["data"], key=lambda d: zlib.crc32(d["title"].encode())):
        para = d["paragraphs"][0]
        name = d["title"].lower()
        if (name not in files or name in samples or para["context"][:1500] in used
                or not 12_000 < len(para["context"]) < 70_000):
            continue
        labels = {}
        for q in para["qas"]:
            kind = q["id"].split("__")[-1]
            if kind in ASK:
                labels[kind] = [a["text"] for a in q["answers"]]
        if sum(map(bool, labels.values())) >= EACH and sum(not v for v in labels.values()) >= EACH:
            out.append((d["title"], files[name], labels))
        if len(out) == SKIP + CONTRACTS:
            break
    return out[SKIP:]


def locate(label: str, text: str) -> list[tuple[int, int]]:
    """Where a label sits in the PDF's text. The two were extracted by different tools, so when the
    whole label does not match, any run of 40 matching characters counts."""
    exact = verify.find(label, text, 0, len(text))
    if exact:
        return exact
    hay, at = verify.squeeze(text)
    needle, _ = verify.squeeze(label)
    out = []
    for i in range(0, max(1, len(needle) - 40), 20):
        j = hay.find(needle[i:i + 40])
        if j >= 0 and len(needle) >= 20:
            out.append((at[j], at[min(j + 40, len(at)) - 1] + 1))
    return out


def main() -> None:
    db.init()
    rows, times = [], []
    for title, file, labels in choose()[:int(sys.argv[1]) if len(sys.argv) > 1 else None]:
        path = hf_hub_download(REPO, file, repo_type="dataset")
        ws = db.row("insert into workspaces (owner, name) values ('eval', 'answers') returning id")["id"]
        doc_id = ingest.submit(ws, "eval", Path(file).name, Path(path).read_bytes())
        db.run("delete from jobs where document_id = %s", doc_id)     # only reading is needed, not analysis
        ingest.process({"id": doc_id, "filename": Path(file).name})
        doc = db.row("select * from documents where id = %s", doc_id)
        rng = random.Random(title)
        present = rng.sample(sorted(k for k, v in labels.items() if v), EACH)
        absent = rng.sample(sorted(k for k, v in labels.items() if not v), EACH)
        print(f"\n{title[:70]} ({doc['page_count']} pages)", flush=True)
        for kind in present + absent:
            t0 = time.time()
            r = Answerer(doc).run(ASK[kind])
            times.append(time.time() - t0)
            marked = [s for t in labels[kind]
                      if (s := locate(t, doc["text"]))]
            quotes = [q for p in r["points"] for q in p["quotes"]]
            hit = any(q["start"] < b and q["end"] > a for q in quotes for s in marked for a, b in s)
            said_no = bool(r["points"]) and r["points"][0]["text"].lower().startswith("no")
            ok = hit if kind in present else r["status"] == "not_in_contract" or said_no
            got = {"answered": "Quoted the marked clause" if hit else
                   "Answered no, with a quote" if said_no else "Quoted other text",
                   "not_in_contract": "Not in this contract"}.get(r["status"], r["status"])
            rows.append({"contract": " ".join(title.split("_")[0].split())[:40],
                         "question": ASK[kind], "kind": kind, "ok": bool(ok), "got": got,
                         "expected": "Clause present" if kind in present else "No such clause",
                         "answer": " ".join(p["text"] for p in r["points"]),
                         "marked": labels[kind][:3], "located": len(marked),
                         "searches": len(r["searches"]), "removed": r["removed"]})
            print(f"  {'ok  ' if ok else 'MISS'} {kind}: {r['status']} ({times[-1]:.0f}s)",
                  flush=True)
            if len(sys.argv) < 2:
                save(rows, times)
        db.run("delete from workspaces where id = %s", ws)
        ingest.forget(doc_id)


def save(rows: list[dict], times: list[float]) -> None:
    def rate(part: list[dict]) -> str:
        return f"{sum(r['ok'] for r in part)} of {len(part)}"

    there = [r for r in rows if r["expected"] == "Clause present"]
    gone = [r for r in rows if r["expected"] != "Clause present"]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "questions": len(rows), "run_at": time.strftime("%Y-%m-%d"), "model": llm.label("answer"),
        "summary": [
            {"label": "Clause is there", "value": rate(there),
             "note": "answers quoted the text the lawyers marked"},
            {"label": "Clause is missing", "value": rate(gone),
             "note": "answers said so, or answered no with a quote"},
            {"label": "Typical answer time", "value": f"{statistics.median(times):.0f} s",
             "note": "median, on a 4-core server with no GPU"}],
        "rows": rows}, indent=1))


if __name__ == "__main__":
    main()
