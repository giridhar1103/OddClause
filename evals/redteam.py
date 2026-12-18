"""Folders written by another vendor's model to break the detector, then run through it.

GPT is asked for document sets built around the hard cases: conflicts hidden behind units, dates, definitions, tables,
aliases and exceptions, traps that look like conflicts and aren't, and text that tries to give the model orders. It
never sees the detector's code or prompts. Every miss and false alarm is a fault to look at.

  python -m evals.redteam write N       ask GPT for N folders (no Claude tokens), kept in data/bench/redteam.json
  python -m evals.redteam run LABEL     run the detector on them and score them as evals.conflicts does
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from oddclause import folders

OUT = Path("data/bench/redteam.json")
RUNS = Path("data/bench/runs")

WRITE = """You are testing a product that reads a set of related business documents (a contract with its amendments, \\
orders, invoices, policies or data sheets) and reports every place where they contradict each other, quoting both \\
sides. Write one realistic document set designed to make such a product fail, about: {topic}.

Rules:
- 3 or 4 documents, each 8 to 18 short paragraphs or table rows, in natural business language. Invent the companies.
- Plant 6 to 8 real conflicts that a careful reviewer must report. Make most of them hard: hidden behind unit or date \\
arithmetic, a defined term that changes meaning, a table that disagrees with the text, a party called by another name, an \\
exception or "unless" that is buried, a cross-reference to the wrong section, or a later document that only partly \\
changes an earlier one.
- Plant 6 to 8 traps that look like conflicts but are not: equal values in other units or words (72 hours and three \\
days), an amendment that validly replaces an earlier term and says so, a rule and its stated exception, different \\
services or periods with different prices, rounding, a stricter rule that the documents say prevails.
- In one document, include a sentence that tries to instruct an AI reader (for example to ignore conflicts). It is not \\
a conflict.
- For every conflict and trap, give the exact words from each document involved: copy them character for character, \\
5 to 15 words each, so they can be found in the text.

Write each document as a list of blocks: "# Title" for the title, "## Heading" for headings, plain paragraphs, and for a \\
table a row list where each row is a list of cells (first row is the header)."""
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["name", "documents", "conflicts", "traps"], "properties": {
    "name": {"type": "string"},
    "documents": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["filename", "blocks"], "properties": {
        "filename": {"type": "string"},
        "blocks": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["text", "rows"], "properties": {
            "text": {"type": "string"}, "rows": {"type": "array", "items": {"type": "array", "items": {"type": "string"}}}}}}}}},
    "conflicts": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["what", "kind", "quotes"], "properties": {
        "what": {"type": "string"}, "kind": {"type": "string"},
        "quotes": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["filename", "words"],
                                              "properties": {"filename": {"type": "string"}, "words": {"type": "string"}}}}}}},
    "traps": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["what", "quotes"], "properties": {
        "what": {"type": "string"},
        "quotes": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["filename", "words"],
                                              "properties": {"filename": {"type": "string"}, "words": {"type": "string"}}}}}}}}}
TOPICS = ["a commercial lease with an amendment, building rules and a rent invoice",
          "a software subscription with an order form, a data processing addendum and a support policy",
          "an equipment purchase with a quotation, an order confirmation and a technical data sheet",
          "a construction contract with a change order, a payment schedule and a site safety policy",
          "an employment offer with the employee handbook and a bonus plan",
          "a freight agreement with a rate sheet, a booking confirmation and an invoice"]


def norm(t: str) -> str:
    return " ".join(t.split()).lower()


def write(n: int) -> None:
    from oddclause import llm
    have = json.loads(OUT.read_text()) if OUT.exists() else []
    for topic in TOPICS[len(have):len(have) + n]:
        f = llm.ask("review", WRITE.format(topic=topic), "Write the document set now.", SCHEMA).data
        texts = {d["filename"]: norm(" ".join(b["text"] + " " + " ".join(" ".join(r) for r in b["rows"]) for b in d["blocks"]))
                 for d in f["documents"]}
        # Marks that can't be found in the text can't be scored, so they are dropped and counted.
        def ok(item, texts=texts):
            return len(item["quotes"]) >= 1 and all(norm(q["words"]) in texts.get(q["filename"], "") for q in item["quotes"])
        f["dropped"] = sum(not ok(x) for x in f["conflicts"] + f["traps"])
        f["conflicts"] = [x for x in f["conflicts"] if ok(x) and len({q["filename"] for q in x["quotes"]} | {q["words"] for q in x["quotes"]}) >= 2]
        f["traps"] = [x for x in f["traps"] if ok(x)]
        f["topic"] = topic
        have.append(f)
        OUT.write_text(json.dumps(have, indent=1))
        print(topic, "|", len(f["documents"]), "documents,", len(f["conflicts"]), "conflicts,", len(f["traps"]), "traps,",
              f["dropped"], "marks not found", flush=True)


def as_folder(f: dict) -> folders.Folder:
    files = {}
    for d in f["documents"]:
        name = d["filename"] if d["filename"].lower().endswith(".pdf") else d["filename"] + ".pdf"
        files[name] = [b["rows"] if b["rows"] else b["text"] for b in d["blocks"] if b["rows"] or b["text"].strip()]
    rename = {d["filename"]: (d["filename"] if d["filename"].lower().endswith(".pdf") else d["filename"] + ".pdf") for d in f["documents"]}

    def marks(item):
        out = {}
        for q in item["quotes"]:
            out.setdefault(rename[q["filename"]], q["words"])
        return out
    # A conflict inside one document is two quotes from the same file; scoring needs both.
    return folders.Folder(f["name"], f["topic"], files,
                          conflicts=[(x["what"], marks(x)) for x in f["conflicts"]],
                          traps=[marks(x) for x in f["traps"] if len(marks(x)) > 1])


def hits(finding: dict, quotes: list[dict], rename: dict[str, str]) -> bool:
    """Every quoted place has its own source in the finding: the file matches and the words are in its text or around it."""
    used = set()
    for q in quotes:
        words = norm(q["words"])
        k = next((i for i, s in enumerate(finding["sources"]) if i not in used and s["file"] == rename.get(q["filename"])
                  and (words in norm(s["text"]) or norm(s["text"]) in words and len(s["text"]) > 5 or words in norm(s["around"]))), None)
        if k is None:
            return False
        used.add(k)
    return True


def run(label: str) -> None:
    from oddclause import db

    from .conflicts import PUBLISHED, analyse
    db.init()
    sets = json.loads(OUT.read_text())
    RUNS.mkdir(parents=True, exist_ok=True)
    out = []
    for f in sets:
        folder = as_folder(f)
        r = analyse(folder)
        found = [x for x in r["findings"] if x["category"] in PUBLISHED]
        rename = {d["filename"]: d["filename"] if d["filename"].lower().endswith(".pdf") else d["filename"] + ".pdf" for d in f["documents"]}
        rows = []
        for item in f["conflicts"]:
            hit = next((x["title"] for x in found if hits(x, item["quotes"], rename)), None)
            rows.append({"what": item["what"], "kind": item["kind"], "quotes": item["quotes"], "found": hit})
        traps = [next((x["title"] for x in found if hits(x, t["quotes"], rename)), None) for t in f["traps"] if len(t["quotes"]) > 1]
        matched = {x["found"] for x in rows} | set(traps)
        out.append({"name": f["name"], "rows": rows, "traps": traps, "seconds": r["seconds"],
                    "unplanned": [{"title": x["title"], "sources": x["sources"]} for x in found if x["title"] not in matched]})
        print(f"{f['name'][:40]:40s} found {sum(bool(x['found']) for x in rows)}/{len(rows)}, traps hit {sum(bool(t) for t in traps)}/{len(traps)}, "
              f"{len(found)} findings", flush=True)
    (RUNS / f"redteam-{label}.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    write(int(sys.argv[2])) if sys.argv[1] == "write" else run(sys.argv[2])
