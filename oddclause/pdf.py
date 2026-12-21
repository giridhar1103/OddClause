"""Reading a PDF into text that still knows where every character sits on the page.

The text is built character by character from PDFium, so any span of it can be turned back into
highlight boxes. Pages with no text layer go through Tesseract, which also reports word positions.
"""

from __future__ import annotations

import csv
import ctypes
import io
import logging
import re
import subprocess
import threading
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import pdfplumber
import pypdfium2 as pdfium
import pypdfium2.raw as raw
from PIL import Image

from . import layout
from .config import settings

log = logging.getLogger(__name__)
# Load every image format now. Files are read in a child that can no longer open anything from disk, and Pillow
# otherwise loads its formats the first time it saves a picture.
Image.init()
# PDFium must never be entered by two threads at once. Without this, a browser that asks for several
# pages together can hang the server.
_engine = threading.RLock()


class PdfError(Exception):
    """A problem the person uploading can understand and act on."""


@dataclass
class Line:
    start: int          # offsets into the document text
    end: int
    # One box per word: (start, end, x0, y0, x1, y1). Coordinates are fractions of the page as it is
    # displayed, after rotation and cropping, measured from the top left corner.
    runs: list[tuple[int, int, float, float, float, float]]


@dataclass
class Page:
    number: int
    width: float
    height: float
    start: int = 0
    end: int = 0
    ocr: bool = False
    rotation: int = 0
    error: str | None = None
    figures: list[list[float]] = field(default_factory=list)
    lines: list[Line] = field(default_factory=list)


@dataclass
class Cell:
    table: int
    page: int
    row: int
    col: int
    box: tuple[float, float, float, float]
    start: int
    end: int
    text: str
    row_label: str = ""
    col_label: str = ""


@dataclass
class Parsed:
    text: str
    pages: list[Page]
    ocr_pages: int
    cells: list[Cell] = field(default_factory=list)


@dataclass
class _Raw:
    """A line before it is placed in the document text."""
    text: str
    boxes: list[tuple[float, float, float, float] | None]


_LIGATURES = {"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl",
              " ": " ", "­": "-", "\u0002": "-", "￾": "-", "\t": " "}


_GRID = 20_000


def _to_display(page: pdfium.PdfPage):
    """Map PDF user space to fractions of the displayed page. PDFium applies the page's own rotation
    and crop box, the same way it does when it draws the page, so overlays always line up."""
    x, y = ctypes.c_int(), ctypes.c_int()

    def convert(px: float, py: float) -> tuple[float, float]:
        raw.FPDF_PageToDevice(page.raw, 0, 0, _GRID, _GRID, 0, px, py, x, y)
        return x.value / _GRID, y.value / _GRID

    return convert


def _text_layer(page: pdfium.PdfPage) -> list[_Raw]:
    tp = page.get_textpage()
    convert = _to_display(page)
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
            (ax, ay), (bx, by) = convert(x0, y0), convert(x1, y1)
            box = (min(ax, bx), min(ay, by), max(ax, bx), max(ay, by))
        for c in _LIGATURES.get(ch, ch):
            if ord(c) < 32:
                continue
            chars.append(c)
            boxes.append(box)
    flush()
    tp.close()
    return lines


def _ocr(image) -> list[_Raw]:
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
    if len(pages) < 2:
        return set()
    seen: Counter[str] = Counter()
    for lines in pages:
        edge = lines[:2] + lines[-3:]
        seen.update({_shape(x.text) for x in edge})
    if len(pages) == 2:
        # Two pages are little to go on, so a line must repeat and carry a number, as "Page 1 of 2" does.
        return {s for s, n in seen.items() if n == 2 and "#" in s}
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


def parse(path: Path | bytes, on_page=None) -> Parsed:
    """`path` may be the file's bytes, which is how the child process gets it."""
    try:
        with _engine:
            doc = pdfium.PdfDocument(path)
            count = len(doc)
    except pdfium.PdfiumError as e:
        if "password" in str(e).lower():
            raise PdfError("This PDF is password protected. Upload an unlocked copy.") from e
        raise PdfError("This file could not be opened as a PDF.") from e
    try:
        if count == 0:
            raise PdfError("This PDF has no pages.")
        if count > settings.max_pages:
            raise PdfError(f"This PDF has {count} pages. The limit is {settings.max_pages}.")
        pages, content, scanned = [], [], 0
        for i in range(count):
            # One damaged page is recorded and skipped. The rest of the document still counts.
            lines, figures, used_ocr, problem, w, h, turn = [], [], False, None, 612.0, 792.0, 0
            try:
                # The lock is taken page by page, so people can keep reading while a file is processed.
                with _engine:
                    page = doc[i]
                    w, h, turn = *page.get_size(), page.get_rotation()
                    lines = _text_layer(page)
                    figures = _figures(page)
                    needs_ocr = sum(len(x.text.strip()) for x in lines) < 40 and _has_image(page)
                    image = page.render(scale=_scale(page, 200 / 72), grayscale=True).to_pil().copy() if needs_ocr else None
                    page.close()
                if needs_ocr:
                    scanned += 1
                    if scanned > settings.max_ocr_pages:
                        raise PdfError("This PDF has more than "
                                       f"{settings.max_ocr_pages} scanned pages, which is over "
                                       "the limit for scanned files.")
                    lines, used_ocr = _ocr(image), True
            except PdfError as e:
                if "limit" in str(e):
                    raise
                problem = str(e)
            except (pdfium.PdfiumError, ValueError) as e:
                log.warning("page %s failed: %s", i + 1, type(e).__name__)
                problem = "This page could not be read."
            pages.append(Page(i + 1, w, h, ocr=used_ocr, rotation=turn, error=problem,
                              figures=[] if used_ocr else figures))
            content.append(lines)
            if on_page:
                on_page(i + 1, count)
    finally:
        with _engine:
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
    if len(re.sub(r"\W", "", text)) < 30:
        raise PdfError("No readable text was found in this PDF.")
    if len(text) > settings.max_chars:
        # Every character is indexed and its statements may reach the model, so a page of tiny print repeated
        # many times would cost as much as hundreds of real contracts.
        raise PdfError("This PDF has more text than the app can read in one file.")
    return Parsed(text, pages, sum(p.ocr for p in pages), _tables(path, pages, text))


# The largest picture drawn of one page. A page can claim any size and any shape, and a narrow page 200 inches
# tall drawn 2,400 pixels wide would need gigabytes.
MAX_PIXELS = 12_000_000
MAX_LINES = 3000


def _scale(page: pdfium.PdfPage, wanted: float) -> float:
    w, h = max(1.0, page.get_size()[0]), max(1.0, page.get_size()[1])
    # WebP, the format pages are sent in, holds at most 16,383 pixels a side.
    return min(wanted, (MAX_PIXELS / (w * h)) ** 0.5, 16000 / max(w, h))


_LIMITS = ("max_pages", "max_ocr_pages", "max_chars")


def _read_task(data: bytes, small: bool, limits: dict, note) -> tuple[Parsed, list[bytes]]:
    """Runs in a child process: read the file, then draw each page small, so a file that PDFium can't draw fails
    here and not in the service."""
    for name, value in limits.items():
        object.__setattr__(settings, name, value)
    parsed = parse(data, lambda i, n: note(i, n))
    return parsed, [_render_local(data, p.number, 260) for p in parsed.pages] if small else []


def read(path: Path, on_page=None, thumbs: Path | None = None) -> Parsed:
    """`parse`, in a child process with a time and memory limit."""
    from . import sandbox
    try:
        parsed, small = sandbox.run(_read_task, path.read_bytes(), bool(thumbs), {k: getattr(settings, k) for k in _LIMITS},
                                    seconds=settings.parse_seconds, memory_mb=settings.parse_memory_mb, on_note=on_page)
    except sandbox.Failed as e:
        log.warning("reading %s stopped: %s", path.name, e.why)
        raise PdfError({"timeout": "This file took too long to read.",
                        "memory": "This file needs more memory to read than the app allows."}.get(
                           e.why, "This file could not be read safely.")) from None
    if thumbs and path.exists():   # not if the file was deleted while it was being read
        thumbs.mkdir(parents=True, exist_ok=True)
        for p, image in zip(parsed.pages, small):
            (thumbs / f"{p.number}-260.webp").write_bytes(image)
    return parsed


def _tables(path: Path | bytes, pages: list[Page], text: str) -> list[Cell]:
    """Ruled tables, cell by cell, tied to the same character offsets as the rest of the text."""
    out: list[Cell] = []
    count = 0
    try:
        with pdfplumber.open(io.BytesIO(path) if isinstance(path, bytes) else path) as doc:
            for page in pages:
                src = doc.pages[page.number - 1]
                drawn = len(src.rects) + len(src.lines)
                # Finding a grid compares every line with every other, so a page of thousands is not a table worth it.
                if page.ocr or page.error or page.rotation or not 4 <= drawn <= MAX_LINES:
                    continue
                x0, top, x1, bottom = src.bbox
                for table in src.find_tables():
                    if len(table.rows) < 2 or len(table.rows[0].cells) < 2:
                        continue
                    cells = []
                    for r, row in enumerate(table.rows):
                        for c, box in enumerate(row.cells):
                            if box:
                                frac = ((box[0] - x0) / (x1 - x0), (box[1] - top) / (bottom - top),
                                        (box[2] - x0) / (x1 - x0), (box[3] - top) / (bottom - top))
                                cells.append(_cell(count, page, r, c, frac, text))
                    if sum(bool(c.text) for c in cells) >= 4:
                        out += _labelled(cells)
                        count += 1
    except Exception as e:  # noqa: BLE001
        # The text is already safe, so a table that can't be read is not worth failing the file.
        log.warning("tables skipped: %s", type(e).__name__)
    for page in pages:
        # Tables without ruled lines, found by how their columns line up.
        known = [{"table_no": c.table, "row_no": c.row, "col_no": c.col, "box": c.box, "content": c.text} for c in out
                 if c.page == page.number]
        for b in layout.blocks([(ln.start, ln.end, ln.runs) for ln in page.lines], text, known):
            if b["type"] == "table" and not any(tuple(b["box"]) == tuple(k) for k in (t["box"] for t in layout.ruled(known))):
                out += _labelled([Cell(count, page.number, r, c, tuple(round(v, 4) for v in x["box"]), x["start"], x["end"], x["text"])
                                  for r, row in enumerate(b["grid"]) for c, x in enumerate(row) if x["box"]])
                count += 1
    return out


def _cell(table: int, page: Page, r: int, c: int, box, text: str) -> Cell:
    inside = [w for line in page.lines for w in line.runs
              if box[0] <= (w[2] + w[4]) / 2 <= box[2] and box[1] <= (w[3] + w[5]) / 2 <= box[3]]
    start = min((w[0] for w in inside), default=0)
    return Cell(table, page.number, r, c, tuple(round(v, 4) for v in box), start,
                max((w[1] for w in inside), default=0), " ".join(text[w[0]:w[1]] for w in inside))


def _labelled(cells: list[Cell]) -> list[Cell]:
    head = {c.col: c.text for c in cells if c.row == 0}
    side = {c.row: c.text for c in cells if c.col == 0}
    for c in cells:
        c.col_label = head.get(c.col, "") if c.row else ""
        c.row_label = side.get(c.row, "") if c.col else ""
    return cells


def _figures(page: pdfium.PdfPage) -> list[list[float]]:
    """Pictures on a page large enough to matter, as fractions of it."""
    convert, out = _to_display(page), []
    for obj in page.get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE], max_depth=3):
        x0, y0, x1, y1 = obj.get_bounds()
        (ax, ay), (bx, by) = convert(x0, y0), convert(x1, y1)
        box = [max(0.0, min(ax, bx)), max(0.0, min(ay, by)), min(1.0, max(ax, bx)), min(1.0, max(ay, by))]
        if (box[2] - box[0]) * (box[3] - box[1]) > 0.008:
            out.append([round(v, 4) for v in box])
    return out[:12]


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


def _picture(path: Path | bytes, number: int, scale_for):
    with _engine:
        doc = pdfium.PdfDocument(path)
        try:
            page = doc[number - 1]
            return page.render(scale=_scale(page, scale_for(page))).to_pil().convert("RGB").copy()
        finally:
            doc.close()


def _render_local(path: Path | bytes, number: int, width: int) -> bytes:
    image = _picture(path, number, lambda page: width / max(1.0, page.get_width()))
    buf = io.BytesIO()
    image.save(buf, "WEBP", quality=82)
    return buf.getvalue()


# Pictures are drawn in child processes too. Two at a time, so readers scrolling quickly can't take every core.
_drawing = threading.BoundedSemaphore(2)


def _isolated(task, *args) -> bytes:
    from . import sandbox
    with _drawing:
        try:
            return sandbox.run(task, *args, seconds=30, memory_mb=900)
        except (sandbox.Failed, pdfium.PdfiumError, OSError, ValueError) as e:
            raise PdfError("This page could not be drawn.") from e


def _render_task(data: bytes, number: int, width: int, _note) -> bytes:
    return _render_local(data, number, width)


def render(path: Path, number: int, width: int) -> bytes:
    return _isolated(_render_task, path.read_bytes(), number, width)


def words_in(page_lines: list, rect: list[float]) -> tuple[int, int] | None:
    """The span of document text covered by a rectangle drawn on a page."""
    x0, y0, x1, y1 = rect
    hit = [r for _, _, runs in page_lines for r in runs
           if x0 <= (r[2] + r[4]) / 2 <= x1 and y0 <= (r[3] + r[5]) / 2 <= y1]
    return (min(r[0] for r in hit), max(r[1] for r in hit)) if hit else None


def crop(path: Path, number: int, rect: list[float], width: int = 900) -> bytes:
    """Part of a page as a PNG, for reports and for reading a drawn region."""
    return _isolated(_crop_task, path.read_bytes(), number, list(rect), width)


def _crop_task(path: bytes, number: int, rect: list[float], width: int, _note) -> bytes:
    x0, y0, x1, y1 = rect
    image = _picture(path, number, lambda page: min(5.0, width / max(1.0, page.get_width() * (x1 - x0))))
    w, h = image.size
    buf = io.BytesIO()
    image.crop((int(x0 * w), int(y0 * h), max(int(x1 * w), int(x0 * w) + 2),
                max(int(y1 * h), int(y0 * h) + 2))).save(buf, "PNG")
    return buf.getvalue()
