"""Reading a PDF into text that still knows where every character sits on the page.

The text is built character by character from PDFium, so any span of it can be turned back into
highlight boxes. Pages with no text layer go through Tesseract, which also reports word positions.
"""

from __future__ import annotations

import csv
import io
import re
import subprocess
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as raw

from .config import settings


class PdfError(Exception):
    """A problem the person uploading can understand and act on."""


@dataclass
class Line:
    start: int          # offsets into the document text
    end: int
    # One box per character run: (start, end, x0, y0, x1, y1), as fractions of the page, top left
    # origin.
    runs: list[tuple[int, int, float, float, float, float]]


@dataclass
class Page:
    number: int
    width: float
    height: float
    start: int = 0
    end: int = 0
    ocr: bool = False
    lines: list[Line] = field(default_factory=list)


@dataclass
class Parsed:
    text: str
    pages: list[Page]
    ocr_pages: int


@dataclass
class _Raw:
    """A line before it is placed in the document text."""
    text: str
    boxes: list[tuple[float, float, float, float] | None]


_LIGATURES = {"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl",
              " ": " ", "­": "-", "\u0002": "-", "￾": "-", "\t": " "}


def _text_layer(page: pdfium.PdfPage, w: float, h: float) -> list[_Raw]:
    tp = page.get_textpage()
    lines: list[_Raw] = []
    chars: list[str] = []
    boxes: list = []

    def flush() -> None:
        if "".join(chars).strip():
            lines.append(_Raw("".join(chars), list(boxes)))
        chars.clear()
        boxes.clear()

    for i in range(tp.count_chars()):
        code = raw.FPDFText_GetUnicode(tp.raw, i)
        if code in (0, 13):
            continue
        ch = chr(code)
        if ch == "\n":
            flush()
            continue
        box = None
        if not ch.isspace():
            x0, y0, x1, y1 = tp.get_charbox(i, loose=True)
            box = (x0 / w, 1 - y1 / h, x1 / w, 1 - y0 / h)
        for c in _LIGATURES.get(ch, ch):
            if ord(c) < 32:
                continue
            chars.append(c)
            boxes.append(box)
    flush()
    tp.close()
    return lines


def _ocr(page: pdfium.PdfPage) -> list[_Raw]:
    image = page.render(scale=200 / 72, grayscale=True).to_pil()
    buf = io.BytesIO()
    image.save(buf, "PNG")
    try:
        out = subprocess.run(["tesseract", "stdin", "stdout", "--psm", "3", "tsv"],
                             input=buf.getvalue(), capture_output=True, timeout=60, check=True,
                             env={"OMP_THREAD_LIMIT": "1", "PATH": "/usr/bin:/usr/local/bin"})
    except (subprocess.SubprocessError, FileNotFoundError) as e:
        raise PdfError("A scanned page in this file could not be read.") from e
    w, h = image.size
    lines: dict[tuple, _Raw] = {}
    rows = csv.DictReader(io.StringIO(out.stdout.decode("utf-8", "replace")), delimiter="\t",
                          quoting=csv.QUOTE_NONE)
    for r in rows:
        word = (r.get("text") or "").strip()
        if not word or float(r["conf"]) < 30:
            continue
        x, y, ww, hh = (int(r[k]) for k in ("left", "top", "width", "height"))
        box = (x / w, y / h, (x + ww) / w, (y + hh) / h)
        line = lines.setdefault((r["block_num"], r["par_num"], r["line_num"]), _Raw("", []))
        if line.text:
            line.text += " "
            line.boxes.append(None)
        line.text += word
        line.boxes.extend([box] * len(word))
    return list(lines.values())


def _furniture(pages: list[list[_Raw]]) -> set[str]:
    """Headers, footers and page numbers: edge lines that repeat with only digits changing."""
    if len(pages) < 3:
        return set()
    seen: Counter[str] = Counter()
    for lines in pages:
        edge = lines[:2] + lines[-3:]
        seen.update({_shape(x.text) for x in edge})
    return {s for s, n in seen.items() if n >= max(3, 0.4 * len(pages))}


def _shape(text: str) -> str:
    return re.sub(r"\d+", "#", re.sub(r"\s+", " ", text)).strip().lower()


def _runs(raw_line: _Raw, at: int) -> list[tuple[int, int, float, float, float, float]]:
    """One box per word, so a highlight can start and stop mid-line."""
    out = []
    for m in re.finditer(r"\S+", raw_line.text):
        bs = [b for b in raw_line.boxes[m.start():m.end()] if b]
        if bs:
            out.append((at + m.start(), at + m.end(),
                        round(min(b[0] for b in bs), 4), round(min(b[1] for b in bs), 4),
                        round(max(b[2] for b in bs), 4), round(max(b[3] for b in bs), 4)))
    return out


def parse(path: Path, on_page=None) -> Parsed:
    try:
        doc = pdfium.PdfDocument(path)
    except pdfium.PdfiumError as e:
        if "password" in str(e).lower():
            raise PdfError("This PDF is password protected. Upload an unlocked copy.") from e
        raise PdfError("This file could not be opened as a PDF.") from e
    try:
        if len(doc) == 0:
            raise PdfError("This PDF has no pages.")
        if len(doc) > settings.max_pages:
            raise PdfError(f"This PDF has {len(doc)} pages. The limit is {settings.max_pages}.")
        pages, content, scanned = [], [], 0
        for i in range(len(doc)):
            page = doc[i]
            w, h = page.get_size()
            lines = _text_layer(page, w, h)
            used_ocr = False
            if sum(len(x.text.strip()) for x in lines) < 40 and _has_image(page):
                scanned += 1
                if scanned > settings.max_ocr_pages:
                    raise PdfError("This PDF has more than "
                                   f"{settings.max_ocr_pages} scanned pages, which is over the "
                                   "limit for scanned files.")
                lines, used_ocr = _ocr(page), True
            pages.append(Page(i + 1, w, h, ocr=used_ocr))
            content.append(lines)
            page.close()
            if on_page:
                on_page(i + 1, len(doc))
    finally:
        doc.close()

    drop = _furniture(content)
    parts: list[str] = []
    at = 0
    for page, lines in zip(pages, content):
        page.start = at
        bottom = None
        for j, line in enumerate(lines):
            at_edge = j < 2 or j >= len(lines) - 3
            if at_edge and (_shape(line.text) in drop or re.fullmatch(r"[\s\-–]*\d{1,3}[\s\-–]*",
                                                                     line.text)):
                continue
            tops = [b[1] for b in line.boxes if b]
            bottoms = [b[3] for b in line.boxes if b]
            # A visible gap between lines is a paragraph break.
            if bottom is not None and tops:
                height = max(bottoms) - min(tops)
                if min(tops) - bottom > 0.6 * height:
                    parts.append("\n")
                    at += 1
            page.lines.append(Line(at, at + len(line.text), _runs(line, at)))
            parts.append(line.text + "\n")
            at += len(line.text) + 1
            if bottoms:
                bottom = max(bottoms)
        page.end = at
    text = "".join(parts)
    if len(re.sub(r"\W", "", text)) < 200:
        raise PdfError("No readable text was found in this PDF.")
    return Parsed(text, pages, sum(p.ocr for p in pages))


def _has_image(page: pdfium.PdfPage) -> bool:
    return any(True for _ in page.get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE], max_depth=3))


def boxes_for(page_lines: list, start: int, end: int) -> list[list[float]]:
    """Highlight boxes on one page for a span of document text, one box per line."""
    out = []
    for ls, le, runs in page_lines:
        if le <= start or ls >= end:
            continue
        hit = [r for r in runs if r[1] > start and r[0] < end]
        if hit:
            out.append([min(r[2] for r in hit), min(r[3] for r in hit),
                        max(r[4] for r in hit), max(r[5] for r in hit)])
    return out


def render(path: Path, number: int, width: int) -> bytes:
    doc = pdfium.PdfDocument(path)
    try:
        page = doc[number - 1]
        image = page.render(scale=width / page.get_width()).to_pil().convert("RGB")
        buf = io.BytesIO()
        image.save(buf, "WEBP", quality=82)
        return buf.getvalue()
    finally:
        doc.close()
