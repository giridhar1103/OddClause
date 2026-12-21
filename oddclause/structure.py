"""Problems that can be found without a language model: copies, missing attachments, bad totals."""

from __future__ import annotations

import bisect
import difflib
import re
from collections import Counter

from . import db, values

_REF = re.compile(r"\b(Exhibit|Schedule|Appendix|Annex|Attachment|Addendum)\s+"
                  r"([A-Z](?:-?\d{1,2})?|\d{1,2}(?:\.\d{1,2})?)\b(?!\s*\(?[a-z]?\)?\s*of\s+the\s+[A-Z]\w+\s+Act)")


def shingles(text: str, n: int = 6) -> set[int]:
    words = re.findall(r"[a-z0-9$%.]+", text.lower())
    return {hash(tuple(words[i:i + n])) for i in range(max(1, len(words) - n + 1))}


def overlap(a: set[int], b: set[int]) -> float:
    return len(a & b) / max(1, len(a | b))


def copies(docs: list[dict]) -> list[dict]:
    """Pairs of documents that are the same, or versions of the same thing."""
    marks = {d["id"]: shingles(d["text"]) for d in docs}
    out = []
    for i, a in enumerate(docs):
        for b in docs[i + 1:]:
            same_file = a["sha256"] and a["sha256"] == b["sha256"]
            x, y = marks[a["id"]], marks[b["id"]]
            like = 1.0 if same_file else overlap(x, y)
            small, big = (a, b) if len(x) <= len(y) else (b, a)
            within = len(x & y) / max(1, min(len(x), len(y)))
            inside = (small, big) if within > 0.96 and like < 0.9 else None
            if like < 0.5 and not inside:
                continue
            changes = word_changes(a["text"], b["text"]) if like < 1 else []
            out.append({"a": a, "b": b, "same_file": bool(same_file), "likeness": like,
                        "changes": changes, "exact": not changes, "inside": inside})
    return out


def word_changes(a: str, b: str, limit: int = 40) -> list[dict]:
    """Changed words between two texts, ignoring white space, case and quote style."""
    def split(t: str) -> list[tuple[str, int, int]]:
        return [(m.group().lower().strip("\"'“”‘’.,;:()"), m.start(), m.end())
                for m in re.finditer(r"\S+", t)]

    x, y = split(a), split(b)
    out = []
    for tag, i1, i2, j1, j2 in opcodes([w[0] for w in x], [w[0] for w in y]):
        if tag == "equal" or not any(w[0] for w in x[i1:i2] + y[j1:j2]):
            continue
        out.append({"a": _span(x, i1, i2, a), "b": _span(y, j1, j2, b)})
        if len(out) >= limit:
            break
    return out


# How many word pairs one pass of an exact comparison may look at. Real contracts of a dozen pages need under half a
# million; a file of one word repeated needs billions, and the comparison holds the interpreter the whole time.
WORK = 8_000_000


def opcodes(xs: list[str], ys: list[str]) -> list[tuple[str, int, int, int, int]]:
    """Like difflib's opcodes, with bounded work. Long or repetitive texts are first lined up on words that each
    side uses once, and only the gaps between those are compared word by word."""
    if _work(xs, ys) <= WORK:
        return difflib.SequenceMatcher(None, xs, ys, autojunk=False).get_opcodes()
    n, m = len(xs), len(ys)
    p = 0
    while p < min(n, m) and xs[p] == ys[p]:
        p += 1
    s = 0
    while s < min(n, m) - p and xs[n - 1 - s] == ys[m - 1 - s]:
        s += 1
    ops = [("equal", 0, p, 0, p)] + _gap(xs, ys, p, n - s, p, m - s, 0) + [("equal", n - s, n, m - s, m)]
    merged: list[list] = []
    for tag, i1, i2, j1, j2 in ops:
        if i1 == i2 and j1 == j2:
            continue
        tag = "equal" if tag == "equal" else "replace"
        if merged and merged[-1][0] == tag:
            merged[-1][2], merged[-1][4] = i2, j2
        else:
            merged.append([tag, i1, i2, j1, j2])
    return [(("delete" if j1 == j2 else "insert" if i1 == i2 else t), i1, i2, j1, j2) if t != "equal" else (t, i1, i2, j1, j2)
            for t, i1, i2, j1, j2 in merged]


def _work(xs: list[str], ys: list[str]) -> int:
    cy = Counter(ys)
    return sum(c * cy[w] for w, c in Counter(xs).items())


def _gap(xs, ys, i1: int, i2: int, j1: int, j2: int, depth: int) -> list[tuple]:
    if i1 == i2 or j1 == j2:
        return [("replace", i1, i2, j1, j2)]
    a, b = xs[i1:i2], ys[j1:j2]
    if _work(a, b) <= WORK:
        return [(t, i1 + p, i1 + q, j1 + r, j1 + u) for t, p, q, r, u in
                difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()]
    ca, cb = Counter(a), Counter(b)
    at = {w: j for j, w in enumerate(b) if cb[w] == 1}
    anchors = _rising([(i, at[w]) for i, w in enumerate(a) if ca[w] == 1 and w in at])
    if not anchors or depth > 40:
        return [("replace", i1, i2, j1, j2)]
    out, pi, pj = [], 0, 0
    for i, j in anchors:
        out += _gap(xs, ys, i1 + pi, i1 + i, j1 + pj, j1 + j, depth + 1)
        out.append(("equal", i1 + i, i1 + i + 1, j1 + j, j1 + j + 1))
        pi, pj = i + 1, j + 1
    return out + _gap(xs, ys, i1 + pi, i2, j1 + pj, j2, depth + 1)


def _rising(pairs: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """The longest run of pairs whose second item keeps rising (the first already does)."""
    tails: list[int] = []
    ends: list[int] = []
    back = [-1] * len(pairs)
    for k, (_, j) in enumerate(pairs):
        n = bisect.bisect_left(tails, j)
        if n == len(tails):
            tails.append(j)
            ends.append(k)
        else:
            tails[n], ends[n] = j, k
        back[k] = ends[n - 1] if n else -1
    out, k = [], ends[-1] if ends else -1
    while k >= 0:
        out.append(pairs[k])
        k = back[k]
    return out[::-1]


def _span(words, i: int, j: int, text: str) -> dict:
    if i == j:
        at = words[i][1] if i < len(words) else len(text)
        return {"start": at, "end": at, "text": ""}
    return {"start": words[i][1], "end": words[j - 1][2], "text": text[words[i][1]:words[j - 1][2]]}


def missing_attachments(docs: list[dict]) -> list[dict]:
    """Exhibits and schedules that a document relies on and nobody supplied."""
    out = []
    for d in docs:
        refs: dict[str, list[tuple[int, int]]] = {}
        for m in _REF.finditer(d["text"]):
            refs.setdefault(f"{m[1].title()} {m[2].upper()}", []).append(m.span())
        for name, spans in refs.items():
            if any(_supplies(o, name, own=o is d) for o in docs):
                continue
            out.append({"document": d, "name": name, "spans": spans[:4], "count": len(spans)})
    return out


def _supplies(doc: dict, name: str, own: bool) -> bool:
    """True when the document contains the attachment itself, not just a mention of it."""
    label = re.escape(name).replace(r"\ ", r"\s+")
    for m in re.finditer(rf"(?:^|\n)[ \t]*[\"“]?{label}\b[\"”]?[ \t]*(?P<rest>[^\n]*)", doc["text"], re.I):
        # A heading stands on its own line and has something after it. A wrapped sentence that
        # happens to start a line with "Exhibit B, the Supplier shall" doesn't count.
        rest = m["rest"].strip()
        if len(doc["text"]) - m.end() > 120 and (not rest or rest[:1] in ":-–—" or rest.istitle()
                                                 or rest.isupper() or len(rest) < 45
                                                 and not re.search(r"[,;.]$|\b(shall|and|or|is|are)\b", rest)):
            return True
    if own:
        return False
    head = f"{doc['filename']} {doc['title']} {doc['text'][:300]}"
    return bool(re.search(rf"\b{label}\b", head, re.I))


def wrong_totals(docs: list[dict]) -> list[dict]:
    out = []
    for d in docs:
        cells = db.rows("select * from cells where document_id = %s order by table_no, row_no, col_no",
                        d["id"])
        for t in sorted({c["table_no"] for c in cells}):
            mine = [c for c in cells if c["table_no"] == t]
            width = max(c["col_no"] for c in mine) + 1
            grid = [["" for _ in range(width)] for _ in range(max(c["row_no"] for c in mine) + 1)]
            at = {(c["row_no"], c["col_no"]): c for c in mine}
            for (r, c), cell in at.items():
                grid[r][c] = cell["content"]
            for p in values.check_sums(grid):
                out.append({"document": d, **p, "total": at[p["total_row"], p["col"]],
                            "inputs_cells": [at[r, p["col"]] for r in p["rows"]],
                            "column": grid[0][p["col"]]})
    return out


def missing_parents(docs: list[dict]) -> list[dict]:
    """Amendments whose original agreement isn't in the set."""
    out = []
    for d in docs:
        target = (d["profile"] or {}).get("changes", "")
        want = _words(target)
        if not want:
            continue
        others = [o for o in docs if o["id"] != d["id"]]
        # An agreement between the same two parties is the original, whatever it calls itself.
        mine = _parties(d)
        if any(len(mine & _parties(o)) >= 2 and not (o["profile"] or {}).get("changes") for o in others):
            continue
        # The original may be titled differently, so its opening lines are searched as well.
        if any(len(want & _words(f"{o['title']} {o['kind']} {o['text'][:600]}")) >= 0.6 * len(want)
               for o in others):
            continue
        out.append({"document": d, "name": target})
    return out


def _parties(doc: dict) -> set[str]:
    return {" ".join(sorted(_words(e["name"]))) for e in (doc["profile"] or {}).get("entities", []) if _words(e["name"])}


_DULL = frozenset("the a an of and between dated by to for as amended inc llc ltd co corp".split())


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]{3,}", text.lower()) if w not in _DULL}
