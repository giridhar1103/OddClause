"""Turning an uploaded PDF into a searchable contract. One file is processed at a time."""

from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

from psycopg.types.json import Jsonb

from . import db, models, terms
from .chunking import clause, contextual
from .config import settings
from .pdf import PdfError, parse
from .tracing import step

log = logging.getLogger(__name__)
_wake = threading.Event()


def file_of(document_id) -> Path:
    return settings.data / "uploads" / f"{document_id}.pdf"


def _guess_title(text: str, filename: str) -> str:
    for line in text[:1500].splitlines():
        line = " ".join(line.split())
        if 8 <= len(line) <= 90 and "agreement" in line.lower():
            return line.title() if line.isupper() else line
    return Path(filename).stem.replace("_", " ")[:90]


def process(doc: dict) -> None:
    doc_id = doc["id"]
    timings: dict[str, int] = {}

    def stage(name: str, progress: float) -> None:
        db.run("update documents set stage = %s, progress = %s where id = %s",
               name, progress, doc_id)

    t0 = time.perf_counter()

    def lap(name: str) -> None:
        nonlocal t0
        timings[name] = round((time.perf_counter() - t0) * 1000)
        t0 = time.perf_counter()

    with step("ingest", "CHAIN") as info:
        stage("Reading the pages", 0.05)
        parsed = parse(file_of(doc_id), lambda i, n: i % 5 == 0 and
                       stage(f"Reading page {i} of {n}", 0.05 + 0.25 * i / n))
        lap("read")
        stage("Splitting into clauses", 0.32)
        title = _guess_title(parsed.text, doc["filename"])
        chunks = clause(parsed.text)
        content = [contextual(parsed.text, c, title) for c in chunks]
        lap("split")
        vecs = models.embedder().passages(
            content, on_progress=lambda i, n: stage(f"Indexing clause {i} of {n}",
                                                    0.35 + 0.6 * i / n))
        lap("embed")
        with db.pool().connection() as c, c.transaction(), c.cursor() as cur:
            cur.execute("delete from pages where document_id = %s", (doc_id,))
            cur.execute("delete from chunks where document_id = %s", (doc_id,))
            cur.executemany(
                "insert into pages values (%s, %s, %s, %s, %s, %s, %s, %s)",
                [(doc_id, p.number, p.width, p.height, p.start, p.end, p.ocr,
                  Jsonb([[ln.start, ln.end, ln.runs] for ln in p.lines])) for p in parsed.pages])
            page_at = [(p.start, p.number) for p in parsed.pages]
            cur.executemany(
                "insert into chunks values (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                [(doc_id, i, ch.section, list(ch.path), ch.start, ch.end,
                  max(n for s, n in page_at if s <= ch.start), body, v)
                 for i, (ch, body, v) in enumerate(zip(chunks, content, vecs))])
            lap("store")
            cur.execute(
                "update documents set status = 'ready', stage = 'Ready', progress = 1, "
                "page_count = %s, ocr_pages = %s, chunk_count = %s, text = %s, title = %s, "
                "timings = %s, terms_status = 'working' where id = %s",
                (len(parsed.pages), parsed.ocr_pages, len(chunks), parsed.text, title,
                 Jsonb(timings), doc_id))
        info.update(pages=len(parsed.pages), chunks=len(chunks), ocr_pages=parsed.ocr_pages)


def _terms(doc_id) -> None:
    doc = db.row("select id, title, text from documents where id = %s", doc_id)
    if not doc:
        return
    try:
        terms.extract(doc)
    except Exception as e:  # noqa: BLE001
        log.warning("key terms failed for %s: %s", doc_id, type(e).__name__)
        db.run("update documents set terms_status = 'failed' where id = %s", doc_id)


def submit(owner: str, filename: str, data: bytes, sample: bool = False):
    doc = db.row(
        "insert into documents (owner, filename, is_sample, title, expires_at) values "
        "(%s, %s, %s, %s, case when %s then null else now() + make_interval(hours => %s) end) "
        "returning id", owner, filename[:200], sample, Path(filename).stem[:90], sample,
        settings.retention_hours)
    path = file_of(doc["id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    _wake.set()
    return doc["id"]


def run_next() -> bool:
    doc = db.row("update documents set status = 'working' where id = (select id from documents "
                 "where status = 'queued' order by created_at for update skip locked limit 1) "
                 "returning id, filename")
    if not doc:
        return False
    try:
        process(doc)
    except PdfError as e:
        db.run("update documents set status = 'failed', error = %s where id = %s", str(e),
               doc["id"])
    except Exception:
        log.exception("could not process %s", doc["id"])
        db.run("update documents set status = 'failed', error = %s where id = %s",
               "Something went wrong while reading this file. Please try again.", doc["id"])
    else:
        # Questions can be asked already; the checklist fills in behind them.
        threading.Thread(target=_terms, args=(doc["id"],), daemon=True).start()
    return True


def purge() -> None:
    """Delete expired contracts: file, text, vectors and answers."""
    for r in db.rows("delete from documents where expires_at < now() returning id"):
        file_of(r["id"]).unlink(missing_ok=True)
    db.run("delete from usage where day < current_date - 7")


def worker() -> None:
    # A restart puts interrupted files back in the queue.
    db.run("update documents set status = 'queued' where status = 'working'")
    db.run("update documents set terms_status = 'failed' where terms_status = 'working'")
    last = 0.0
    while True:
        try:
            if time.time() - last > 600:
                purge()
                last = time.time()
            if not run_next():
                _wake.wait(5)
                _wake.clear()
        except Exception:
            log.exception("worker error")
            time.sleep(5)


def start() -> None:
    threading.Thread(target=worker, name="ingest", daemon=True).start()
