"""Splitting contract text into passages.

Every strategy returns character spans into the original text. Nothing is rewritten, so a passage
can always be traced back to its place on the page. Four strategies are kept because the benchmark
compares them; the app uses `clause`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Chunk:
    start: int
    end: int
    path: tuple[str, ...] = ()   # headings above this passage, outermost first
    section: int = 0             # passages with the same number share a parent section


def _trim(text: str, start: int, end: int) -> tuple[int, int]:
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return start, end


# -- baselines ------------------------------------------------------------------------------

def fixed(text: str, size: int = 500) -> list[Chunk]:
    return [Chunk(i, min(i + size, len(text))) for i in range(0, len(text), size)]


def recursive(text: str, size: int = 500) -> list[Chunk]:
    """Split on the strongest separator present, then pack the pieces back up to `size`."""
    seps = ["\n\n", "\n", ". ", "; ", ", ", " "]

    def split(a: int, b: int, level: int) -> list[tuple[int, int]]:
        if b - a <= size:
            return [(a, b)]
        if level == len(seps):
            return [(i, min(i + size, b)) for i in range(a, b, size)]
        sep, parts, at = seps[level], [], a
        while at < b:
            cut = text.find(sep, at, b)
            nxt = b if cut < 0 else cut + len(sep)
            parts.append((at, nxt))
            at = nxt
        out: list[tuple[int, int]] = []
        for s, e in parts:
            if e - s > size:
                out.extend(split(s, e, level + 1))
            elif out and e - out[-1][0] <= size:
                out[-1] = (out[-1][0], e)
            else:
                out.append((s, e))
        return out

    spans = (_trim(text, s, e) for s, e in split(0, len(text), 0))
    return [Chunk(s, e) for s, e in spans if e > s]


def paragraph(text: str, size: int = 1200) -> list[Chunk]:
    """Whole paragraphs grouped up to `size`; only an oversized paragraph is cut."""
    out: list[Chunk] = []
    start = None
    last = 0
    for m in re.finditer(r"[^\n](?:.|\n(?!\s*\n))*", text):
        s, e = m.span()
        if start is not None and e - start > size:
            out.extend(_cut(text, start, last, size))
            start = None
        if start is None:
            start = s
        last = e
    if start is not None:
        out.extend(_cut(text, start, last, size))
    return out


# -- clause-aware ---------------------------------------------------------------------------

_TITLE = r"[A-Z][A-Za-z0-9 ,'’&/\-]{2,70}"
_HEAD = re.compile(
    r"(?:(?<=\n)|(?<=[.;:)\]] )|(?<=[.;:)\]]  )|(?<=[A-Z]{3} )|\A)[ \t]*(?:"
    r"(?P<art>(?:ARTICLE|Article|SECTION|Section|EXHIBIT|Exhibit|SCHEDULE|Schedule|ANNEX|APPENDIX)"
    r"\s+(?:[IVXLC]+|\d+(?:\.\d+)*|[A-Z])\b)[ \t.:\-–—]*(?P<art_t>" + _TITLE + r")?"
    r"|(?P<num>\d{1,2}(?:\.\d{1,2}){0,3})[.)]?[ \t]+(?=[A-Z\"“(])(?P<num_t>" + _TITLE + r")?"
    r")")
_CAPS = re.compile(r"(?<=\n)[ \t]*(?P<t>[A-Z][A-Z0-9 ,'&/\-]{4,70})[ \t]*:?[ \t]*(?=\n)")
_SENT = re.compile(r"(?<=[.;:])\s+(?=[A-Z(\"“\d])|\n\s*\n")


def _cut(text: str, a: int, b: int, size: int) -> list[Chunk]:
    """Cut an oversized span at sentence ends, or at a space when a sentence is too long."""
    out = []
    a, b = _trim(text, a, b)
    while b - a > size:
        cuts = [m.start() for m in _SENT.finditer(text, a + size // 3, a + size)]
        cut = cuts[-1] if cuts else text.rfind(" ", a + size // 2, a + size)
        if cut <= a:
            cut = a + size
        out.append(Chunk(*_trim(text, a, cut)))
        a, _ = _trim(text, cut, b)
    if b > a:
        out.append(Chunk(a, b))
    return out


def _clean_title(title: str | None) -> str:
    title = re.sub(r"\s+", " ", title or "").strip(" .,:-")
    words = title.split()
    # "Payment for Services" is a heading; "The Company shall pay" is the start of a sentence.
    if not words or len(words) > 9:
        return ""
    if re.search(r"\b(shall|will|may|must|is|are|has|agrees?|means)\b", title):
        return ""
    return title


def headings(text: str) -> list[tuple[int, int, str]]:
    """(offset, depth, label) for every clause heading found."""
    found: list[tuple[int, int, str]] = []
    for m in _HEAD.finditer(text):
        at = m.start() + len(m.group()) - len(m.group().lstrip())
        if m["art"]:
            kind = m["art"].split()[0].lower()
            dotted = m["art"].count(".")
            depth = 1 if kind != "section" else min(1 + dotted, 3)
            label = re.sub(r"\s+", " ", m["art"])
            title = _clean_title(m["art_t"])
            # "Section 4.2 of this Agreement" mid-sentence is a cross reference.
            if at > 0 and text[at - 1] != "\n" and not title:
                continue
        else:
            depth = 1 + m["num"].count(".")
            label, title = m["num"], _clean_title(m["num_t"])
            if at > 0 and text[at - 1] not in "\n" and depth == 1 and not title:
                continue
        found.append((at, depth, f"{label} {title}".strip()))
    taken = {f[0] for f in found}
    for m in _CAPS.finditer(text):
        at = m.start("t")
        if at not in taken and len(m["t"].split()) <= 9 and not m["t"].strip().isdigit():
            found.append((at, 1, m["t"].strip().title()))
    found.sort()
    out: list[tuple[int, int, str]] = []
    for at, depth, label in found:
        # "ARTICLE 3" on one line and "CONFIDENTIALITY" on the next are one heading.
        if (out and depth == 1 and len(out[-1][2].split()) <= 2
                and re.fullmatch(r"[\s.:\-–—]*", text[out[-1][0] + len(out[-1][2]):at])):
            out[-1] = (out[-1][0], 1, f"{out[-1][2]} {label}")
        else:
            out.append((at, depth, label))
    return out


def clause(text: str, target: int = 700, limit: int = 1200) -> list[Chunk]:
    """Follow the contract's own numbering.

    Text is cut at each heading, long clauses are cut at sentence ends, and short neighbours inside
    the same top-level section are joined until they reach `target`.
    """
    marks = headings(text)
    edges = [(0, 0, "")] + marks if not marks or marks[0][0] > 0 else marks
    out: list[Chunk] = []
    stack: list[tuple[int, str]] = []
    section = 0
    carry = None
    for i, (at, depth, label) in enumerate(edges):
        end = edges[i + 1][0] if i + 1 < len(edges) else len(text)
        if depth:
            while stack and stack[-1][0] >= depth:
                stack.pop()
            stack.append((depth, label))
            if depth == 1:
                section += 1
        path = tuple(lbl for _, lbl in stack)
        s, e = _trim(text, at, end)
        if e <= s:
            continue
        if carry is not None:
            s, carry = carry, None
        # A heading with nothing under it belongs to the clause that follows.
        if e - s < 80 and i + 1 < len(edges):
            carry = s
            continue
        prev = out[-1] if out else None
        if (prev and prev.section == section and prev.end - prev.start < target
                and e - prev.start <= limit):
            out[-1] = Chunk(prev.start, e, prev.path, section)
            continue
        for piece in (_cut(text, s, e, limit) if e - s > limit else [Chunk(s, e)]):
            out.append(Chunk(piece.start, piece.end, path, section))
    return out


STRATEGIES = {"fixed": fixed, "recursive": recursive, "paragraph": paragraph, "clause": clause}


def contextual(text: str, chunk: Chunk, title: str = "") -> str:
    """The passage as the embedder and keyword index see it: contract, section, then the text."""
    head = " > ".join(p for p in (title, *chunk.path) if p)
    body = re.sub(r"\s+", " ", text[chunk.start:chunk.end])
    return f"{head}\n{body}" if head else body
