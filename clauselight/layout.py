"""What is on a page: headings, paragraphs, lists, tables and figures, each with its exact edges.

Works from the word boxes the parser already has, so it costs a few milliseconds and no model. Tables
without ruled lines are found by the way their columns line up.
"""

from __future__ import annotations

import re
from statistics import median

from . import values

_LIST = re.compile(r"^\s*(?:[•●▪◦‣\-–*]|\(?(?:[a-z]|[ivx]{1,4}|\d{1,2})[.)])\s+\S")
_NUMBERED = re.compile(r"^\s*(?:(?:article|section|exhibit|schedule|appendix|annex)\s+[\dA-Z.]+|\d{1,2}(?:\.\d{1,2})*\.?)\s*[A-Z]?", re.I)


def _box(runs) -> list[float]:
    return [min(r[2] for r in runs), min(r[3] for r in runs), max(r[4] for r in runs), max(r[5] for r in runs)]


def _segments(runs, gap: float) -> list[list]:
    """Pieces of a line separated by clearly more than a space."""
    out: list[list] = []
    for r in sorted(runs, key=lambda r: r[2]):
        if out and r[2] - out[-1][-1][4] < gap:
            out[-1].append(r)
        else:
            out.append([r])
    return out


def _rows(lines: list) -> list[list]:
    """Put pieces that sit side by side on one row, whatever order the PDF stored them in."""
    rows: list[list] = []
    for runs in sorted((ln[2] for ln in lines if ln[2]), key=lambda r: (min(x[3] for x in r) + max(x[5] for x in r)) / 2):
        top, bottom = min(r[3] for r in runs), max(r[5] for r in runs)
        if rows:
            t, b = min(r[3] for r in rows[-1]), max(r[5] for r in rows[-1])
            if min(b, bottom) - max(t, top) > 0.55 * min(b - t, bottom - top):
                rows[-1].extend(runs)
                continue
        rows.append(list(runs))
    return rows


def _aligned_tables(rows: list[list], text: str, height: float) -> list[dict]:
    """Runs of rows whose pieces keep starting (or ending) at the same places."""
    cut = [_segments(r, 1.5 * height) for r in rows]
    found, i = [], 0
    while i < len(rows):
        if len(cut[i]) < 2:
            i += 1
            continue
        j, misses = i, 0
        while j + 1 < len(rows):
            near = min(r[3] for r in rows[j + 1]) - max(r[5] for r in rows[j]) < 1.9 * height
            if not near or (len(cut[j + 1]) < 2 and misses):
                break
            misses = 0 if len(cut[j + 1]) >= 2 else misses + 1
            j += 1
        while len(cut[j]) < 2:
            j -= 1
        block = cut[i:j + 1]
        columns = _columns(block)
        wide = sum(len(b) >= 2 for b in block)
        fits = sum(_place(s, columns) is not None for b in block for s in b) / max(1, sum(map(len, block)))
        prose = sum(len(s) > 9 for b in block for s in b) / max(1, sum(map(len, block)))
        if wide >= 3 and 2 <= len(columns) <= 12 and fits > 0.85 and prose < 0.3:
            grid = []
            for b in block:
                row: list[dict | None] = [None] * len(columns)
                for s in b:
                    c = _place(s, columns)
                    c = c if c is not None else 0
                    if row[c]:
                        s = row[c]["runs"] + s
                    row[c] = {"runs": s}
                grid.append(row)
            found.append({"rows": (i, j), "grid": _cells(grid, text), "box": _box([r for b in block for s in b for r in s])})
        i = j + 1
    return found


def _columns(block: list[list[list]]) -> list[tuple[float, float]]:
    """Column extents, from pieces that overlap each other left to right."""
    spans = sorted((s[0][2], s[-1][4]) for b in block if len(b) >= 2 for s in b)
    out: list[list[float]] = []
    for a, b in spans:
        if out and a < out[-1][1] - 0.002:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [(a, b) for a, b in out]


def _place(seg: list, columns: list[tuple[float, float]]) -> int | None:
    a, b = seg[0][2], seg[-1][4]
    best = max(range(len(columns)), key=lambda i: min(b, columns[i][1]) - max(a, columns[i][0]), default=None)
    return best if best is not None and min(b, columns[best][1]) - max(a, columns[best][0]) > 0 else None


def _cells(grid: list[list[dict | None]], text: str) -> list[list[dict]]:
    return [[{"text": " ".join(text[r[0]:r[1]] for r in c["runs"]), "box": _box(c["runs"]), "start": min(r[0] for r in c["runs"]),
              "end": max(r[1] for r in c["runs"])} if c else {"text": "", "box": None} for c in row] for row in grid]


def ruled(cells: list[dict]) -> list[dict]:
    """Ruled tables from the parser, as grids."""
    out = []
    for t in sorted({c["table_no"] for c in cells}):
        mine = [c for c in cells if c["table_no"] == t]
        rows, cols = max(c["row_no"] for c in mine) + 1, max(c["col_no"] for c in mine) + 1
        grid = [[{"text": "", "box": None} for _ in range(cols)] for _ in range(rows)]
        for c in mine:
            grid[c["row_no"]][c["col_no"]] = {"text": c["content"], "box": list(c["box"])}
        b = [c["box"] for c in mine]
        out.append({"grid": grid, "box": [min(x[0] for x in b), min(x[1] for x in b), max(x[2] for x in b), max(x[3] for x in b)]})
    return out


def blocks(lines: list, text: str, cells: list[dict], figures: list[list[float]] = ()) -> list[dict]:
    """Every block on one page, in reading order."""
    rows = _rows(lines)
    if not rows and not figures:
        return []
    height = median([r[5] - r[3] for row in rows for r in row]) if rows else 0.012
    out = [{"type": "figure", "box": list(f)} for f in figures]
    tables = ruled(cells)
    inside = [t["box"] for t in tables]

    def covered(row: list) -> bool:
        x0, y0, x1, y1 = _box(row)
        return any(b[0] - .01 <= (x0 + x1) / 2 <= b[2] + .01 and b[1] - .004 <= (y0 + y1) / 2 <= b[3] + .004 for b in inside)

    free = [r for r in rows if not covered(r)]
    aligned = _aligned_tables(free, text, height)
    used = {i for t in aligned for i in range(t["rows"][0], t["rows"][1] + 1)}
    for t in [*tables, *aligned]:
        out.append({"type": "table", "box": t["box"], "grid": t["grid"], "rows": len(t["grid"]), "cols": len(t["grid"][0])})

    group: list[list] = []

    def words(row: list) -> str:
        return " ".join(text[r[0]:r[1]] for r in sorted(row, key=lambda r: r[2]))

    def heading(row: list) -> bool:
        s = words(row)
        tall = median([r[5] - r[3] for r in row]) > 1.18 * height
        short = len(s) < 90 and not re.search(r"[.;,]$", s)
        return short and len(s) > 2 and (tall or bool(_NUMBERED.match(s)) and len(s.split()) <= 10 or s.isupper() and len(s.split()) <= 10)

    def flush() -> None:
        if group:
            runs = [r for g in group for r in g]
            kind = "list" if _LIST.match(words(group[0])) else "paragraph"
            out.append({"type": kind, "box": _box(runs), "start": min(r[0] for r in runs), "end": max(r[1] for r in runs)})
            group.clear()

    for i, row in enumerate(free):
        if i in used:
            flush()
            continue
        if heading(row):
            flush()
            out.append({"type": "heading", "box": _box(row), "start": min(r[0] for r in row), "end": max(r[1] for r in row)})
            continue
        if group:
            last = _box(group[-1])
            box = _box(row)
            new_item = bool(_LIST.match(words(row)) or re.match(r"^\s*\d{1,2}\.\d", words(row)))
            if box[1] - last[3] > 0.75 * height or new_item:
                flush()
        group.append(row)
    flush()
    return sorted(out, key=lambda b: (round(b["box"][1], 2), b["box"][0]))


def texts(grid: list[list[dict]]) -> list[list[str]]:
    rows = [[" ".join(c["text"].split()) for c in r] for r in grid]
    keep = [i for i in range(len(rows[0]) if rows else 0) if any(r[i] for r in rows)]
    return [[r[i] for i in keep] for r in rows if any(r)]


def numeric_columns(rows: list[list[str]]) -> list[bool]:
    """Columns that hold amounts, so they can be lined up on the right."""
    body = rows[1:] or rows
    def amount(cell: str) -> bool:
        return len(cell.split()) <= 3 and any(q.kind != "date" for q in values.read(cell))

    return [sum(amount(r[c]) for r in body) > len(body) / 2 for c in range(len(rows[0]))] if rows else []


def pick(found: list[dict], rect: list[float]) -> list[dict]:
    """The blocks a drawn rectangle means: those mostly inside it, or the one it sits within."""
    def share(b: list[float]) -> float:
        w = max(0, min(b[2], rect[2]) - max(b[0], rect[0]))
        h = max(0, min(b[3], rect[3]) - max(b[1], rect[1]))
        return w * h / max(1e-9, (b[2] - b[0]) * (b[3] - b[1]))

    hit = [b for b in found if share(b["box"]) > 0.45]
    if hit:
        return hit
    cx, cy = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2
    return [b for b in found if b["box"][0] <= cx <= b["box"][2] and b["box"][1] <= cy <= b["box"][3]][:1]
