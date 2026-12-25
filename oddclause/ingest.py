"""Background work: reading files, taking claims from them, and analysing each workspace.

Jobs live in the database, so a restart or a failed model call loses nothing. Work is taken in the order the files
arrived: one thread reads files, a fixed number of sets are compared at a time, and everyone after waits their turn
instead of slowing everyone down. The key terms checklist has its own threads, since it only waits on the model.
"""

from __future__ import annotations

import ctypes
import hashlib
import logging
import shutil
import threading
import time
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

from . import claims, conflicts, db, llm, models, runs, terms
from .chunking import clause, contextual
from .config import settings
from .pdf import PdfError, read, render
from .tracing import step

log = logging.getLogger(__name__)
KINDS = {"read": ["ingest"], "compare": ["analyse"], "terms": ["terms"]}
THREADS = {"read": 1, "compare": settings.analyses_at_once, "terms": 2}
_wake = {lane: threading.Event() for lane in KINDS}
ATTEMPTS = 4


def file_of(document_id) -> Path:
    return settings.data / "uploads" / f"{document_id}.pdf"


def drawn(document_id, page: int, width: int) -> bool:
    return (settings.data / "pages" / str(document_id) / f"{page}-{width}.webp").exists()


def picture_of(document_id, page: int, width: int) -> bytes:
    """A rendered page, kept on disk so each is drawn once."""
    kept = settings.data / "pages" / str(document_id) / f"{page}-{width}.webp"
    if not kept.exists():
        data = render(file_of(document_id), page, width)
        kept.parent.mkdir(parents=True, exist_ok=True)
        kept.write_bytes(data)
        if not file_of(document_id).exists():
            # The document was deleted while its page was being drawn, so nothing of it may stay behind.
            shutil.rmtree(kept.parent, ignore_errors=True)
        return data
    return kept.read_bytes()


_stop = threading.Event()
_threads: list[threading.Thread] = []


def _run_thread(work, name: str) -> None:
    _threads[:] = [t for t in _threads if t.is_alive()]
    t = threading.Thread(target=work, name=name, daemon=True)
    _threads.append(t)
    t.start()


def draw_ahead(document_id, pages: int) -> None:
    """Render pages before anyone scrolls to them, one at a time so reading other files comes first."""
    def work() -> None:
        for width in (260, 1100):
            for n in range(1, pages + 1):
                if _stop.is_set():
                    return
                try:
                    picture_of(document_id, n, width)
                except Exception:  # noqa: BLE001
                    return  # Deleted meanwhile, or unreadable. The page is drawn on request instead.
    _run_thread(work, "draw")


def forget(document_id) -> None:
    """Remove everything kept on disk for a document."""
    file_of(document_id).unlink(missing_ok=True)
    shutil.rmtree(settings.data / "pages" / str(document_id), ignore_errors=True)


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
        # In a child process: a file that crashes or hangs the PDF reader fails alone.
        parsed = read(file_of(doc_id), lambda i, n: i % 5 == 0 and stage(f"Reading page {i} of {n}", 0.05 + 0.25 * i / n),
                      thumbs=settings.data / "pages" / str(doc_id))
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
            cur.execute("delete from cells where document_id = %s", (doc_id,))
            cur.executemany(
                "insert into pages values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                [(doc_id, p.number, p.width, p.height, p.start, p.end, p.ocr,
                  Jsonb([[ln.start, ln.end, ln.runs] for ln in p.lines]), p.rotation, p.error, Jsonb(p.figures))
                 for p in parsed.pages])
            cur.executemany(
                "insert into cells values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                [(doc_id, c.table, c.page, c.row, c.col, list(c.box), c.start, c.end, c.text,
                  c.row_label, c.col_label) for c in parsed.cells])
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
                "timings = %s, facts_status = 'waiting', analyzed = false where id = %s",
                (len(parsed.pages), parsed.ocr_pages, len(chunks), parsed.text, title,
                 Jsonb(timings), doc_id))
        info.update(pages=len(parsed.pages), chunks=len(chunks), ocr_pages=parsed.ocr_pages)
    now = time.perf_counter()
    ws = doc["workspace_id"]
    runs.record(ws, "parse", now - timings["read"] / 1000, n=len(parsed.pages), document_id=doc_id, words=sum(len(ln.runs) for p in
                parsed.pages for ln in p.lines), cells=len(parsed.cells), ocr=parsed.ocr_pages)
    runs.record(ws, "chunk", now - timings["split"] / 1000, n=len(chunks), document_id=doc_id)
    runs.record(ws, "embed", now - timings["embed"] / 1000, n=len(chunks), document_id=doc_id, dimensions=384)


def submit(workspace_id, owner: str, filename: str, data: bytes, sample: bool = False):
    doc = db.row(
        "insert into documents (workspace_id, owner, filename, is_sample, title, sha256, expires_at) "
        "select id, %s, %s, %s, %s, %s, expires_at from workspaces where id = %s returning id",
        owner, filename[:200], sample, Path(filename).stem[:90], hashlib.sha256(data).hexdigest(),
        workspace_id)
    path = file_of(doc["id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    db.enqueue("ingest", workspace_id, doc["id"])
    _wake["read"].set()
    return doc["id"]


# -- jobs -------------------------------------------------------------------------------------

def _ingest(job: dict) -> None:
    doc = db.row("update documents set status = 'working' where id = %s returning *", job["document_id"])
    try:
        process(doc)
    except PdfError as e:
        # Trying again won't help, so the reader is told why instead.
        db.run("update documents set status = 'failed', error = %s where id = %s", str(e), doc["id"])
    else:
        doc = db.row("select * from documents where id = %s", doc["id"])
        claims.extract(doc)
        draw_ahead(doc["id"], doc["page_count"])
    if not _reading(job):
        db.enqueue("analyse", job["workspace_id"])
        _wake["compare"].set()


def _reading(job: dict) -> int:
    """How many other files in this set are still being read. The last one to finish starts the comparison."""
    return db.row("select count(*) as n from jobs where workspace_id = %s and id <> %s and kind = 'ingest' and status in "
                  "('queued', 'working')", job["workspace_id"], job["id"])["n"]


def _expecting(ws) -> bool:
    """Whether the browser is still sending files. It gets a minute per file, in case the tab was closed."""
    return bool(db.row("select 1 from workspaces w where id = %s and awaiting > 0 and exists (select 1 from documents where workspace_id "
                       "= w.id and created_at > now() - interval '1 minute')", ws))


def _terms(job: dict) -> None:
    runs.visitor.set(db.row("select visitor from workspaces where id = %s", job["workspace_id"])["visitor"])
    doc = db.row("update documents set terms_status = 'working' where id = %s returning id, title, text",
                 job["document_id"])
    terms.extract(doc)


def _analyse(job: dict) -> None:
    ws = job["workspace_id"]
    running = db.row("select 1 from jobs where workspace_id = %s and id <> %s and kind = 'analyse' and status = 'working'", ws, job["id"])
    if _reading(job) or running or _expecting(ws):
        db.enqueue("analyse", ws, delay=3)
        return
    runs.visitor.set(db.row("select visitor from workspaces where id = %s", ws)["visitor"])
    fresh = {d["id"] for d in conflicts.documents(ws) if not d["analyzed"]}

    def note(text: str) -> None:
        db.run("update workspaces set analysis = 'working', analysis_note = %s where id = %s", text, ws)

    if fresh:
        result = conflicts.run(ws, fresh, note)
        db.run("update documents set analyzed = true where id = any(%s)", list(fresh))
        note(f"Compared {result['claims']} statements")
    db.run("update workspaces set analysis = 'ready' where id = %s", ws)


_RUN = {"ingest": _ingest, "terms": _terms, "analyse": _analyse}


def _give_back() -> None:
    """Hand freed memory back to the system. Many threads each keep their own heap, and a long job leaves them large."""
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except OSError:
        pass


def run_next(lane: str) -> bool:
    """Take one job. A model or database outage is worth another try later. A bug is not: it would fail the
    same way and spend model calls doing it."""
    job = db.row("update jobs set status = 'working', attempts = attempts + 1 where id = (select id from jobs "
                 "where status = 'queued' and kind = any(%s) and run_after <= now() order by ticket, id "
                 "for update skip locked limit 1) returning *", KINDS[lane])
    if not job:
        return False
    if job["attempts"] > ATTEMPTS:
        # Taken this many times without an outcome: the service stopped while running it, again and again. Running it
        # once more would most likely stop it once more.
        log.warning("%s job %s given up after %s starts", job["kind"], job["id"], job["attempts"] - 1)
        db.run("update jobs set status = 'failed', error = 'stopped the service' where id = %s", job["id"])
        _give_up(job)
        return True
    try:
        _RUN[job["kind"]](job)
        db.run("update jobs set status = 'done' where id = %s", job["id"])
    except Exception as e:  # noqa: BLE001
        why = str(e)[:200] if isinstance(e, llm.LLMError) else type(e).__name__
        log.warning("%s job %s failed (%s of %s): %s", job["kind"], job["id"], job["attempts"], ATTEMPTS, why,
                    exc_info=not isinstance(e, llm.LLMError))
        if job["attempts"] < ATTEMPTS and isinstance(e, (llm.LLMError, psycopg.OperationalError)) \
                and not isinstance(e, llm.OverBudget):
            db.run("update jobs set status = 'queued', error = %s, run_after = now() + make_interval(secs => %s) "
                   "where id = %s", why, 8 * 3 ** job["attempts"], job["id"])
            if job["kind"] == "analyse":
                db.run("update workspaces set analysis_note = 'The model did not answer. Trying again shortly' where id = %s", job["workspace_id"])
            return True
        db.run("update jobs set status = 'failed', error = %s where id = %s", why, job["id"])
        _give_up(job, "Stopped because today's model budget is used up. It resets at midnight UTC."
                 if isinstance(e, llm.OverBudget) else "The comparison could not be finished.")
    finally:
        _give_back()
    return True


def _give_up(job: dict, why: str = "The comparison could not be finished.") -> None:
    doc, ws = job["document_id"], job["workspace_id"]
    if job["kind"] == "ingest":
        db.run("update documents set status = 'failed', error = 'Something went wrong while reading this file. "
               "Please try again.' where id = %s", doc)
    elif job["kind"] == "terms":
        db.run("update documents set terms_status = 'failed' where id = %s", doc)
    else:
        db.run("update workspaces set analysis = 'failed', analysis_note = %s where id = %s", why, ws)


_typical = (0.0, 60.0)


def typical_set_seconds() -> float:
    """How long a set took from its first file to its last check, middle of the last 20. Looked up once a minute."""
    global _typical
    if time.time() - _typical[0] > 60:
        r = db.row("select percentile_cont(0.5) within group (order by s) as s from (select extract(epoch from max(created_at) - "
                   "min(created_at - make_interval(secs => ms / 1000.0))) as s from runs where created_at > now() - interval '7 days' "
                   "group by workspace_id having bool_or(stage = 'check') order by max(created_at) desc limit 20) x")
        _typical = (time.time(), float(r["s"] or 60) if r else 60.0)
    return _typical[1]


def place(ws_id) -> dict | None:
    """Where a set stands in line: how many sets that arrived before it are still being worked on, a rough wait, and
    whether its own files are being read meanwhile. None once its comparison has started, or when nothing is ahead."""
    r = db.row("""select min(ticket) as ticket, bool_or(status = 'working' and kind = 'analyse') as comparing,
                         bool_or(status = 'working' and kind = 'ingest') as reading
                  from jobs where workspace_id = %s and kind in ('ingest', 'analyse') and status in ('queued', 'working')""", ws_id)
    if not r or r["ticket"] is None or r["comparing"]:
        return None
    ahead = db.row("select count(distinct workspace_id) as n from jobs where kind in ('ingest', 'analyse') and status in "
                   "('queued', 'working') and workspace_id <> %s and ticket < %s", ws_id, r["ticket"])["n"]
    if not ahead:
        return None
    turn = typical_set_seconds()
    return {"ahead": ahead, "estimate": round(-(-ahead // max(1, settings.analyses_at_once)) * turn), "turn": round(turn),
            "reading": bool(r["reading"])}


def want_terms(doc: dict) -> None:
    """The checklist is filled in the first time somebody opens it."""
    if doc["status"] == "ready" and doc["terms_status"] == "waiting":
        db.run("update documents set terms_status = 'working' where id = %s", doc["id"])
        db.enqueue("terms", doc["workspace_id"], doc["id"])
        _wake["terms"].set()


def purge() -> None:
    """Delete expired workspaces: files, text, vectors, claims, findings and answers."""
    files = db.rows("select d.id from documents d join workspaces w on w.id = d.workspace_id where "
                    "w.expires_at < now()")
    db.run("delete from workspaces where expires_at < now()")
    for r in files:
        forget(r["id"])
    # Questions visitors asked about a shared sample are theirs, and are kept no longer than their own files.
    db.run("delete from answers a using workspaces w where w.id = a.workspace_id and w.is_sample and a.owner <> 'sample' and "
           "a.created_at < now() - make_interval(hours => %s)", settings.retention_hours)
    db.run("delete from usage where day < current_date - 7")
    db.run("delete from jobs where status in ('done', 'failed') and created_at < now() - interval '3 days'")


def recover() -> None:
    """Put back whatever a restart interrupted."""
    db.run("update jobs set status = 'queued' where status = 'working'")


def worker(lane: str) -> None:
    last = 0.0
    while not _stop.is_set():
        try:
            if lane == "read" and time.time() - last > 600:
                purge()
                last = time.time()
            if not run_next(lane):
                _wake[lane].wait(2)
                _wake[lane].clear()
        except Exception:
            log.exception("worker error")
            _stop.wait(5)


def start() -> None:
    _stop.clear()
    recover()
    for lane, count in THREADS.items():
        for n in range(count):
            _run_thread(lambda lane=lane: worker(lane), f"{lane}-{n}")


def stop(wait: float = 8) -> None:
    """Let the workers finish what they are in the middle of. A thread still inside PDFium or ONNX Runtime when Python
    exits takes the whole process down. A job that needs longer is picked up again at the next start."""
    _stop.set()
    for event in _wake.values():
        event.set()
    until = time.monotonic() + wait
    for t in _threads:
        t.join(max(0.0, until - time.monotonic()))


def drain() -> None:
    """Run every waiting job now. Used by the sample loader, evals and tests."""
    while True:
        if any(run_next(lane) for lane in KINDS):
            continue
        if not db.row("select 1 from jobs where status = 'queued' limit 1"):
            return
        db.run("update jobs set run_after = now() where status = 'queued'")
