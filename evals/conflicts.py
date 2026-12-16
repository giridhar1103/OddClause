"""Does the detector find planted conflicts, and does it leave the traps alone?

  python -m evals.conflicts

Scored by position, with no judge model: a conflict counts as found when one finding quotes both marked
places. Every other finding about a disagreement is read by hand and recorded as right or wrong in
EXTRAS below, because documents can disagree in ways their author didn't plan.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from clauselight import db, folders, ingest, workspace

from .conflict_folders import FOLDERS

OUT = Path("evals/results/conflicts.json")
WORK = Path("data/evals/conflicts_raw.json")
PUBLISHED = {"direct contradiction", "numerical discrepancy", "outdated information", "potential contradiction"}


def analyse(folder: folders.Folder) -> dict:
    ws = db.row("insert into workspaces (owner, name) values ('eval', %s) returning id", folder.name)["id"]
    t0 = time.time()
    for name, blocks in folder.files.items():
        ingest.submit(ws, "eval", name, folders.pdf(blocks, name.rsplit(".", 1)[0]))
    ingest.drain()
    found = workspace.findings(ws)
    texts = {d["filename"]: " ".join(d["text"].split()) for d in db.rows("select filename, text from documents where workspace_id = %s", ws)}
    stats = db.row("select (select count(*) from claims where workspace_id = %s) as claims, (select count(*) from compared join claims on "
                   "claims.id = a where workspace_id = %s) as pairs", ws, ws)
    files = db.rows("select id from documents where workspace_id = %s", ws)
    db.run("delete from workspaces where id = %s", ws)
    for f in files:
        ingest.forget(f["id"])
    return {"folder": folder.name, "seconds": round(time.time() - t0), **stats, "texts": texts, "findings": [
        {"title": f["title"], "category": f["category"], "verification": f["verification"], "explanation": f["explanation"],
         "sources": [{"file": q["filename"], "text": q["text"], "around": f"{q['before']} {q['text']} {q['after']}", "stance": q["stance"]}
                     for q in f["sources"]]} for f in found]}


def covers(finding: dict, marks: dict[str, str]) -> bool:
    """True when the finding has a source at every marked place."""
    def near(s: dict, words: str) -> bool:
        words = " ".join(words.split()).lower()
        quote = s["text"].lower()
        # The quote and the mark may each be the longer one, or overlap at an edge within one sentence.
        return words in quote or (quote in words and len(quote) > 5) or (words in s["around"].lower() and bool(
            set(words.split()) & set(quote.split()) - {"the", "a", "of", "in", "to", "is", "and", "for"}))

    return all(any(s["file"] == f and near(s, w) for s in finding["sources"]) for f, w in marks.items())


def score(raw: list[dict], made: list[folders.Folder], extras: dict[str, bool]) -> dict:
    rows, right, wrong, unread = [], 0, 0, []
    for r, folder in zip(raw, made):
        clashes = [f for f in r["findings"] if f["category"] in PUBLISHED]
        used = set()
        for what, marks in folder.conflicts:
            hit = next((i for i, f in enumerate(clashes) if covers(f, marks)), None)
            used |= {hit} if hit is not None else set()
            rows.append({"folder": folder.name, "kind": "conflict", "what": what, "ok": hit is not None,
                         "got": clashes[hit]["title"] if hit is not None else "not found"})
        for marks in folder.traps:
            # A finding about a planted conflict may quote a trap's words along the way.
            hit = next((f for i, f in enumerate(clashes) if i not in used and covers(f, marks)), None)
            rows.append({"folder": folder.name, "kind": "trap", "what": " / ".join(marks.values()), "ok": hit is None,
                         "got": hit["title"] if hit else "left alone"})
        for name in folder.missing:
            hit = next((f for f in r["findings"] if f["category"] == "missing information" and name in f["title"]), None)
            rows.append({"folder": folder.name, "kind": "missing paper", "what": name, "ok": bool(hit), "got": hit["title"] if hit else "not found"})
        for i, f in enumerate(clashes):
            if i in used:
                right += 1
            elif f["title"] in extras:
                right += extras[f["title"]]
                wrong += not extras[f["title"]]
                rows.append({"folder": folder.name, "kind": "also reported", "what": f["title"], "ok": extras[f["title"]],
                             "got": "a fair finding" if extras[f["title"]] else "a false alarm"})
            else:
                unread.append(f["title"])
    return {"rows": rows, "right": right, "wrong": wrong, "unread": unread}


# Findings that match no planted conflict, read against the documents: True if a careful reader would agree.
EXTRAS: dict[str, bool] = {
    "Outside caterers allowed with approval, or only approved list": True,
    "Outside caterer needs approval; Saffron Yard approval unknown": True,
    "Saffron Yard used; venue approval not shown": True,
    "320 chairs provided versus 360 guests catered": True,
}

REVIEW = [
    "These are the results of a single run on folders written after the detector was finished. Two other folders were used "
    "before that to find and fix bugs.",
    "Two misses never got past the first filter, because \"closing time\" and \"dinner end time\" were not seen as the same matter. "
    "The filter has since been loosened, and both are now found. The score above is from before that change.",
    "One miss needs a date worked out from another date: \"sixty days before the event\" against \"August 28\". The app doesn't do that.",
    "One miss was a fault in the test. Insurance of at least £5,000,000 also satisfies a rule asking for £2,000,000, so the app was "
    "right to leave it alone. It still counts as a miss.",
    "Four findings nobody planted were fair, such as 320 chairs for 360 guests. Two of them made nearly the same point.",
]


def main() -> None:
    db.init()
    made = [f() for f in FOLDERS]
    # Finished folders are kept, so reading the results again costs nothing. Delete the file to start over.
    raw = json.loads(WORK.read_text()) if WORK.exists() else []
    for f in made[len(raw):]:
        raw.append(analyse(f))
        WORK.parent.mkdir(parents=True, exist_ok=True)
        WORK.write_text(json.dumps(raw, indent=1))
    for r, f in zip(raw, made):
        for marks in [m for _, m in f.conflicts] + f.traps:
            for file, words in marks.items():
                assert words.lower() in r["texts"][file].lower(), (file, words)
    s = score(raw, made, EXTRAS)
    for x in s["rows"]:
        print("ok  " if x["ok"] else "MISS", x["folder"], "|", x["kind"], "|", x["what"], "|", x["got"])
    for t in s["unread"]:
        print("READ BY HAND:", t)
    if s["unread"]:
        return

    def part(kind: str) -> str:
        mine = [x for x in s["rows"] if x["kind"] == kind]
        return f"{sum(x['ok'] for x in mine)} of {len(mine)}"

    old = json.loads(OUT.read_text()) if OUT.exists() else {}
    OUT.write_text(json.dumps({
        "folders": len(made), "documents": sum(len(f.files) for f in made), "run_at": time.strftime("%Y-%m-%d"),
        "review": old.get("review") or REVIEW, "rows": s["rows"],
        "summary": [{"label": "planted conflicts found", "value": part("conflict"), "note": "both sides quoted in one finding"},
                    {"label": "traps left alone", "value": part("trap"), "note": "pairs that only look like conflicts"},
                    {"label": "reported conflicts that are real", "value": f"{s['right']} of {s['right'] + s['wrong']}",
                     "note": "counting the ones nobody planted, read by hand"}]}, indent=1))


if __name__ == "__main__":
    main()
