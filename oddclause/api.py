"""HTTP API and the built web app."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import ipaddress
import json
import logging
import queue
import re
import secrets
import threading
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import Depends, FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from . import conflicts, db, ingest, layout, llm, mcp_server, models, pdf, probe, report, runs, sandbox, workspace
from .answer import Answerer
from .config import settings
from .pdf import PdfError

log = logging.getLogger(__name__)
COOKIE = "oddclause"
ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web" / "dist"
RESULTS = ROOT / "evals" / "results"     # published runs, kept in the repository


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.public_url.startswith("https") and (settings.secret == "dev-only" or len(settings.secret) < 32):
        # Sessions, visitor counts and assistant links are all signed with this. A known value lets anyone forge them.
        raise RuntimeError("ODDCLAUSE_SECRET must be set to a long random value on a public server")
    sandbox.no_core_dumps()
    db.init()
    await asyncio.to_thread(lambda: (models.embedder(), models.reranker()))
    ingest.start()
    try:
        async with mcp_server.server.session_manager.run():
            yield
    finally:
        await asyncio.to_thread(ingest.stop)
        models.release()


app = FastAPI(title="OddClause", lifespan=lifespan, docs_url=None, redoc_url=None,
              openapi_url=None)


app.add_middleware(GZipMiddleware, minimum_size=900, compresslevel=5)


SAFE = {"GET", "HEAD", "OPTIONS"}
ORIGIN = "{0.scheme}://{0.netloc}".format(urlsplit(settings.public_url))


def foreign(request: Request) -> bool:
    """A change sent by a page on another site, or on another app of this one. Browsers say where a request comes from;
    the page's own requests are same-origin. Clients that are not browsers send neither header and carry no visitor's
    cookie, so they gain nothing from being let through."""
    where = request.headers.get("sec-fetch-site")
    if where:
        return where not in ("same-origin", "none")
    origin = request.headers.get("origin")
    return bool(origin) and origin != ORIGIN


@app.middleware("http")
async def headers(request: Request, call_next):
    if request.method not in SAFE and request.url.path.startswith("/api/") and foreign(request):
        r = Response('{"detail":"Requests from other sites are not accepted."}', 403, media_type="application/json")
    else:
        r = await call_next(request)
    r.headers.setdefault("X-Content-Type-Options", "nosniff")
    r.headers.setdefault("Referrer-Policy", "no-referrer")
    r.headers.setdefault(
        # Cloudflare adds its analytics beacon to every page on the site; vite inlines small fonts as data URLs.
        "Content-Security-Policy", "default-src 'self'; script-src 'self' https://static.cloudflareinsights.com; "
        "connect-src 'self' https://cloudflareinsights.com; img-src 'self' blob: data:; "
        "style-src 'self' 'unsafe-inline'; font-src 'self' data:; object-src 'none'; base-uri 'none'; "
        "form-action 'self'; frame-ancestors 'none'")
    r.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    r.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
    r.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=(), usb=()")
    if settings.public_url.startswith("https"):
        r.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    if request.url.path.startswith("/api/"):
        r.headers.setdefault("Cache-Control", "private, no-store")
    return r


# -- who is asking -----------------------------------------------------------------------------

def _hash(value: str) -> str:
    return hmac.new(settings.secret.encode(), value.encode(), hashlib.sha256).hexdigest()[:32]


def session(request: Request, response: Response) -> str:
    """An anonymous session. The cookie is random and only its hash is stored."""
    token = request.cookies.get(COOKIE, "")
    if len(token) != 43:
        token = secrets.token_urlsafe(32)
        response.set_cookie(COOKIE, token, max_age=30 * 86400, httponly=True, samesite="lax",
                            secure=settings.public_url.startswith("https"),
                            path=settings.base_path or "/")
    return _hash(token)


def visitor(request: Request) -> str:
    """The address used for daily limits, hashed. nginx sets X-Client-IP itself."""
    return _hash("ip:" + network(request.headers.get("x-client-ip") or (request.client.host if request.client else "?")))


def network(ip: str) -> str:
    """One visitor's address. An IPv6 connection is given a whole /64 to choose from, so it counts as one."""
    try:
        addr = ipaddress.ip_address(ip.strip())
    except ValueError:
        return ip
    if addr.version == 6 and addr.ipv4_mapped:
        return str(addr.ipv4_mapped)
    return str(ipaddress.ip_network(f"{addr}/64", strict=False)) if addr.version == 6 else str(addr)


# Work that takes a core for a while. One visitor gets two at a time, so a burst of requests from one place can't
# fill every worker thread and stall everyone else.
_busy: dict[str, int] = {}
_busy_lock = threading.Lock()


@contextmanager
def heavy(who: str, most: int = 2):
    with _busy_lock:
        if _busy.get(who, 0) >= most:
            raise HTTPException(429, "Still working on your previous request. Please try again in a moment.")
        _busy[who] = _busy.get(who, 0) + 1
    try:
        yield
    finally:
        with _busy_lock:
            _busy[who] -= 1
            if not _busy[who]:
                del _busy[who]


GONE = f"This is not available. Uploads are deleted after {settings.retention_hours} hours."
DOC_COLUMNS = ("id, workspace_id, filename, title, kind, overview, status, stage, progress, error, page_count, ocr_pages, "
               "chunk_count, timings, terms_status, facts_status, is_sample, expires_at, dated, effective_from, "
               "effective_until, authoritative, profile, created_at")


def opened(ws_id: UUID, owner: str = Depends(session)) -> dict:
    """A workspace this visitor may read."""
    w = db.row("select * from workspaces where id = %s and (owner = %s or is_sample)", ws_id, owner)
    if not w:
        raise HTTPException(404, GONE)
    return {**w, "mine": w["owner"] == owner}


def editable(w: dict = Depends(opened)) -> dict:
    if not w["mine"]:
        raise HTTPException(403, "This is a shared sample. Make your own copy to change it.")
    return w


def document(doc_id: UUID, owner: str = Depends(session)) -> dict:
    d = db.row("select d.*, w.owner = %s as mine from documents d join workspaces w on w.id = d.workspace_id where d.id = %s "
               "and (w.owner = %s or w.is_sample)", owner, doc_id, owner)
    if not d:
        raise HTTPException(404, GONE)
    return d


def finding(finding_id: UUID, owner: str = Depends(session)) -> dict:
    f = db.row("select f.workspace_id, w.owner = %s as mine from findings f join workspaces w on w.id = f.workspace_id where "
               "f.id = %s and (w.owner = %s or w.is_sample)", owner, finding_id, owner)
    got = workspace.findings(f["workspace_id"], finding_id) if f else []
    if not got:
        raise HTTPException(404, GONE)
    return {**got[0], "mine": f["mine"]}


def spend(who: str, kind: str = "question") -> None:
    """Take one action from the daily allowance, or explain why there is none left."""
    have = runs.allowance(who)
    if have["closed"]:
        raise HTTPException(429, "This free demo has used today's model budget. The samples still work in full, and it opens again at "
                                 "midnight UTC.")
    limits = {"question": (settings.visitor_questions, settings.site_questions), "analysis": (settings.visitor_analyses, settings.site_analyses)}
    if have["tokens"]["used"] >= settings.visitor_tokens or not db.spend(who, kind, *limits[kind]):
        what = "comparisons" if kind == "analysis" else "questions and actions"
        raise HTTPException(429, f"You have used today's {what}. Everything already found stays open, and the allowance resets at midnight UTC.")
    runs.visitor.set(who)


def ready(ws_id, scope: list[UUID] | None = None) -> list[dict]:
    docs = conflicts.documents(ws_id)
    if scope:
        docs = [d for d in docs if d["id"] in scope]
    if not docs:
        raise HTTPException(409, "No document here is ready yet.")
    return docs


# -- workspaces --------------------------------------------------------------------------------

@app.get("/api/health")
def health():
    db.row("select 1 as ok")
    return {"ok": True}


@app.get("/api/info")
def info(who: str = Depends(visitor)):
    return {"model": llm.label("answer"), "screen_model": llm.label("screen"), "max_mb": settings.max_upload_mb,
            "max_pages": settings.max_pages, "max_documents": settings.max_documents, "retention_hours": settings.retention_hours,
            "allowance": runs.allowance(who)}


@app.get("/api/workspaces")
def workspaces(owner: str = Depends(session)):
    rows = db.rows(
        "select w.id, w.name, w.note, w.is_sample, w.analysis, w.expires_at, w.owner = %s as mine, (select count(*) from documents d "
        "where d.workspace_id = w.id) as documents, (select coalesce(sum(page_count), 0) from documents d where d.workspace_id = w.id) "
        "as pages, (select count(*) from findings f where f.workspace_id = w.id and f.verification <> 'rejected' and f.review = 'open') "
        "as open, (select id from documents d where d.workspace_id = w.id order by created_at, id limit 1) as cover from workspaces w "
        "where w.owner = %s or w.is_sample order by w.is_sample, w.created_at desc", owner, owner)
    return {"mine": [w for w in rows if w["mine"] and not w["is_sample"]],
            "samples": sorted((w for w in rows if w["is_sample"]), key=lambda w: -w["documents"])}


class Named(BaseModel):
    name: str = Field(min_length=1, max_length=90)


def new_set(owner: str, who: str) -> None:
    """Sets are free to make, but each copy of a sample duplicates all of its rows. A fresh cookie is free too, so the
    daily count is kept by address."""
    if db.row("select count(*) as n from workspaces where owner = %s", owner)["n"] >= 20:
        raise HTTPException(409, "You have 20 sets open. Delete one to start another.")
    if not db.spend(who, "set", settings.visitor_sets, settings.site_sets):
        raise HTTPException(429, "You have started today's number of new sets. Please come back tomorrow.")


@app.post("/api/workspaces", status_code=201)
def create(body: Named, owner: str = Depends(session), who: str = Depends(visitor)):
    new_set(owner, who)
    return db.row("insert into workspaces (owner, name, expires_at) values (%s, %s, now() + make_interval(hours => %s)) "
                  "returning id", owner, " ".join(body.name.split()), settings.retention_hours)


@app.get("/api/workspaces/{ws_id}")
def show(w: dict = Depends(opened), owner: str = Depends(session)):
    docs = db.rows(f"select {DOC_COLUMNS}, (select count(*) from claims c where c.document_id = documents.id) as claims from documents "
                   "where workspace_id = %s order by created_at, filename", w["id"])
    for d in docs:
        d["asks"] = d["profile"].get("asks") or []
        d["profile"] = {k: d["profile"].get(k) for k in ("state", "changes", "precedence", "unplaced_claims")}
    answers = db.rows("select id, question, body, pinned, impact, created_at from answers where workspace_id = %s and status = 'done' and "
                      "owner = any(%s) order by created_at", w["id"], [owner, "sample"])
    newest = max((d["created_at"] for d in docs), default=None)
    return {**{k: w[k] for k in ("id", "name", "note", "is_sample", "mine", "analysis", "analysis_note", "expires_at")},
            "documents": docs, "findings": workspace.findings(w["id"]),
            "answers": [{"id": a["id"], "question": a["question"], "pinned": a["pinned"], "impact": a["impact"],
                         "older": bool(newest and a["created_at"] < newest), **a["body"]} for a in answers],
            "pipeline": runs.summary(w["id"]),
            "busy": working(w["id"]), "queue": ingest.place(w["id"]),
            "can_undo": bool(db.row("select 1 from audit where workspace_id = %s and not undone and detail ? 'before' limit 1", w["id"])),
            "can_redo": bool(db.row("select 1 from audit where workspace_id = %s and undone and detail ? 'before' limit 1", w["id"]))}


@app.get("/api/workspaces/{ws_id}/progress")
def progress(w: dict = Depends(opened), who: str = Depends(visitor)):
    """The moving parts of a set that is being read. Small, because the page asks for it every second."""
    docs = db.rows("select id, filename, status, stage, progress, error, page_count, chunk_count, ocr_pages, facts_status, title, kind, "
                   "coalesce(profile -> 'asks', '[]') as asks, "
                   "(select count(*) from claims c where c.document_id = documents.id) as claims from documents where workspace_id = %s "
                   "order by created_at, filename", w["id"])
    return {"analysis": w["analysis"], "analysis_note": w["analysis_note"], "documents": docs, "pipeline": runs.summary(w["id"]),
            "findings": db.row("select count(*) as n from findings where workspace_id = %s", w["id"])["n"], "busy": working(w["id"]),
            "queue": ingest.place(w["id"]), "allowance": runs.allowance(who)}


def working(ws_id) -> int:
    return db.row("select count(*) as n from jobs where workspace_id = %s and status in ('queued', 'working') and kind <> 'terms'", ws_id)["n"]


@app.post("/api/workspaces/{ws_id}/delete", status_code=204)
def delete_workspace(w: dict = Depends(editable)):
    files = db.rows("select id from documents where workspace_id = %s", w["id"])
    db.run("delete from workspaces where id = %s", w["id"])
    for d in files:
        ingest.forget(d["id"])


@app.post("/api/workspaces/{ws_id}/rename", status_code=204)
def rename(body: Named, w: dict = Depends(editable)):
    db.run("update workspaces set name = %s where id = %s", " ".join(body.name.split()), w["id"])


@app.post("/api/workspaces/{ws_id}/copy", status_code=201)
def copy(w: dict = Depends(opened), owner: str = Depends(session), who: str = Depends(visitor)):
    new_set(owner, who)
    return {"id": workspace.copy(w["id"], owner, settings.retention_hours)}


@app.post("/api/workspaces/{ws_id}/documents", status_code=201)
async def upload(file: UploadFile = File(...), w: dict = Depends(editable), owner: str = Depends(session),
                 who: str = Depends(visitor), more: bool = False, left: int = 0):
    """`more` marks files that belong to a batch already being uploaded, which counts as one comparison. `left` says how
    many are still to come, so the set is compared once and not after every file."""
    limit = settings.max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"This file is over the {settings.max_upload_mb} MB limit.")
    if b"%PDF-" not in data[:1024]:
        raise HTTPException(415, "This file is not a PDF.")

    def save():
        if db.row("select count(*) as n from documents where workspace_id = %s", w["id"])["n"] >= settings.max_documents:
            raise HTTPException(409, f"A set can hold {settings.max_documents} documents.")
        if not db.spend(who, "upload", settings.visitor_uploads, settings.site_uploads):
            raise HTTPException(429, "The daily upload limit has been reached. Please come back tomorrow, or open a sample.")
        recent = db.row("select 1 from documents where workspace_id = %s and created_at > now() - interval '3 minutes'", w["id"])
        if not (more and recent):
            spend(who, "analysis")
        db.run("update workspaces set visitor = %s, awaiting = %s where id = %s", who, min(max(left, 0), settings.max_documents), w["id"])
        return ingest.submit(w["id"], owner, Path(file.filename or "document.pdf").name, data)

    return {"id": await asyncio.to_thread(save)}


# -- documents ----------------------------------------------------------------------------------

@app.get("/api/documents/{doc_id}")
def show_document(d: dict = Depends(document)):
    pages = db.rows("select number, width, height, ocr, rotation, error from pages where document_id = %s order by number", d["id"])
    terms = [r["body"] for r in db.rows("select body from terms where document_id = %s order by position", d["id"])]
    for t in terms:
        for q in t.get("quotes", []):
            q["text"] = d["text"][q["start"]:q["end"]]
            q["document"] = str(d["id"])
    outline = db.rows("select path[1] as title, min(start_char) as start, min(page) as page from chunks where document_id = %s and "
                      "path <> '{}' group by 1 order by 2", d["id"])
    status = db.row("select terms_status from documents where id = %s", d["id"])["terms_status"]
    return {**{k: d[k] for k in DOC_COLUMNS.replace(" ", "").split(",") if k != "profile"}, "terms_status": status, "pages": pages,
            "terms": terms, "outline": outline}


@app.post("/api/documents/{doc_id}/terms", status_code=202)
def key_terms(d: dict = Depends(document), who: str = Depends(visitor)):
    """Fill in the key terms checklist. It uses the model, so it runs only when somebody asks."""
    if d["terms_status"] in ("waiting", "failed") and d["mine"]:
        spend(who)
        db.run("update documents set terms_status = 'waiting' where id = %s", d["id"])
        ingest.want_terms({**d, "terms_status": "waiting"})


@app.get("/api/documents/{doc_id}/pages/{number}")
def page_words(number: int, d: dict = Depends(document)):
    """Every word on a page with its place, for selecting text and drawing highlights."""
    p = page_of(d, number)
    if not p:
        raise HTTPException(404, "No such page.")
    return {"lines": [[[r[0], r[1], *r[2:], d["text"][r[0]:r[1]]] for r in runs] for _, _, runs in p["lines"]],
            "blocks": [{k: b[k] for k in ("type", "box", "rows", "cols") if k in b} for b in p["blocks"]]}


def page_of(d: dict, number: int) -> dict | None:
    """A page with its words and its layout."""
    p = db.row("select number, start_char, end_char, lines, figures from pages where document_id = %s and number = %s", d["id"], number)
    if p:
        cells = db.rows("select * from cells where document_id = %s and page = %s", d["id"], number)
        p["blocks"] = layout.blocks(p["lines"], d["text"], cells, p["figures"])
    return p


@app.get("/api/documents/{doc_id}/pages/{number}/image.webp")
def page_image(number: int, w: int = 1100, d: dict = Depends(document), who: str = Depends(visitor)):
    if not 1 <= number <= d["page_count"]:
        raise HTTPException(404, "No such page.")
    width = next((x for x in (260, 800, 1100, 1600, 2400) if x >= w), 2400)
    try:
        if ingest.drawn(d["id"], number, width):
            data = ingest.picture_of(d["id"], number, width)
        else:
            # Drawing is two at a time for the whole server; this only keeps one visitor from queueing dozens.
            with heavy(who, 8):
                data = ingest.picture_of(d["id"], number, width)
    except PdfError as e:
        raise HTTPException(422, str(e)) from e
    return Response(data, media_type="image/webp", headers={"Cache-Control": "private, max-age=86400, immutable"})


@app.get("/api/documents/{doc_id}/find")
def find(q: str, d: dict = Depends(document)):
    return workspace.find(d, q[:200])


@app.get("/api/documents/{doc_id}/compare/{other_id}")
def compare(doc_id: UUID, other_id: UUID, owner: str = Depends(session), who: str = Depends(visitor)):
    a, b = document(doc_id, owner), document(other_id, owner)
    with heavy(who):
        return workspace.compare(a, b)


@app.post("/api/documents/{doc_id}/delete", status_code=204)
def delete(d: dict = Depends(document)):
    if not d["mine"]:
        raise HTTPException(403, "This is a shared sample. Make your own copy to change it.")
    workspace.remove_document(d)


class Flag(BaseModel):
    value: bool


@app.post("/api/documents/{doc_id}/authority", status_code=204)
def authority(body: Flag, d: dict = Depends(document)):
    if not d["mine"]:
        raise HTTPException(403, "This is a shared sample. Make your own copy to change it.")
    db.run("update documents set authoritative = %s where id = %s", body.value, d["id"])
    conflicts.log_action(d["workspace_id"], None, "marked as authoritative" if body.value else "no longer authoritative",
                         {"document": d["title"]})


class Region(BaseModel):
    page: int = Field(ge=1)
    rect: list[float] = Field(min_length=4, max_length=4)
    action: str = Field(pattern="^(text|explain|summarise|translate|similar|excel)$")
    language: str = Field(default="English", max_length=30)
    snap: bool = True


@app.post("/api/documents/{doc_id}/region")
def region(body: Region, d: dict = Depends(document), who: str = Depends(visitor)):
    with heavy(who):
        return _region(body, d, who)


def _region(body: Region, d: dict, who: str):
    x0, y0, x1, y1 = (min(1.0, max(0.0, v)) for v in body.rect)
    rect = [min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)]
    page = page_of(d, body.page)
    if not page or rect[2] - rect[0] < 0.005 or rect[3] - rect[1] < 0.003:
        raise HTTPException(422, "Draw a larger box.")
    path = ingest.file_of(d["id"])
    if body.snap:
        picked = layout.pick(page["blocks"], rect)
    else:
        # The exact box: only the words inside it, laid out as if they were a page of their own.
        inside = [(a, b, [r for r in runs if rect[0] <= (r[2] + r[4]) / 2 <= rect[2] and rect[1] <= (r[3] + r[5]) / 2 <= rect[3]])
                  for a, b, runs in page["lines"]]
        picked = [] if body.action == "similar" else layout.blocks([x for x in inside if x[2]], d["text"], [])
    table = next((b for b in picked if b["type"] == "table"), None)
    if picked and body.snap:
        # The box the reader drew is tidied to the blocks it means, so nothing is cut in half.
        rect = [min(b["box"][0] for b in picked), min(b["box"][1] for b in picked), max(b["box"][2] for b in picked),
                max(b["box"][3] for b in picked)]
    if body.action == "excel":
        rows = layout.texts(table["grid"]) if table else probe.region_table(path, body.page, rect)
        if not rows:
            raise HTTPException(422, "There is no table in this area.")
        return Response(probe.spreadsheet(rows), headers={"Content-Disposition": 'attachment; filename="table.xlsx"'},
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    if not pdf.words_in(page["lines"], rect) and not db.spend(who, "ocr", settings.visitor_ocr, settings.site_ocr):
        # A box with no text layer is read from its picture, which keeps a core busy for up to 40 seconds.
        raise HTTPException(429, "You have read today's number of scanned areas. Please come back tomorrow.")
    text, span, from_picture = probe.region_text(d, path, page, rect)
    rows = layout.texts(table["grid"]) if table else None
    out = {"text": text, "span": span, "from_picture": from_picture, "rect": rect, "blocks": [b["type"] for b in picked], "rows": rows,
           "numeric": layout.numeric_columns(rows) if rows else None, "markdown": probe.markdown(rows) if rows else None,
           "sums": probe.check_numbers(rows) if rows else None,
           "has_total": bool(rows) and any(re.match(r"\s*(grand\s+)?total\b", " ".join(r[:2]), re.I) for r in rows)}
    if not text or body.action == "text":
        return out
    if body.action == "similar":
        return {**out, "items": probe.similar(ready(d["workspace_id"]), text, span)}
    spend(who)
    around = d["text"][max(page["start_char"], (span or {"start": page["start_char"]})["start"] - 1200):
                       (span or {"end": page["start_char"]})["end"] + 1200]
    try:
        return {**out, "reply": probe.explain(body.action, text, around, d["title"], body.language)}
    except llm.LLMError as e:
        raise HTTPException(503, "The answer could not be completed. Please try again in a minute.") from e


# -- findings -------------------------------------------------------------------------------------

@app.get("/api/findings/{finding_id}")
def show_finding(f: dict = Depends(finding), owner: str = Depends(session)):
    return {**f, **workspace.finding_detail(f, owner)}


class Review(BaseModel):
    action: str = Field(pattern="^(confirm|exception|outdated|misread|dismiss|reopen|note|assign)$")
    note: str = Field(default="", max_length=1000)
    assignee: str = Field(default="", max_length=80)


@app.post("/api/findings/{finding_id}/review")
def review(body: Review, f: dict = Depends(finding), owner: str = Depends(session)):
    if not f["mine"]:
        raise HTTPException(403, "This is a shared sample. Make your own copy to review its findings.")
    workspace.review(f, body.action, body.note.strip(), body.assignee.strip())
    return show_finding(workspace.findings(f["workspace_id"], f["id"])[0], owner)


@app.post("/api/workspaces/{ws_id}/undo")
def undo(w: dict = Depends(editable), redo: bool = False):
    return workspace.step_history(w["id"], redo) or {}


@app.get("/api/workspaces/{ws_id}/cleared")
def cleared(w: dict = Depends(opened)):
    return workspace.cleared(w["id"])


@app.get("/api/workspaces/{ws_id}/timeline")
def timeline(w: dict = Depends(opened)):
    return workspace.timeline(w["id"])


class Without(BaseModel):
    exclude: list[UUID] = Field(max_length=100)


@app.post("/api/workspaces/{ws_id}/without")
def without(body: Without, w: dict = Depends(opened), owner: str = Depends(session)):
    return conflicts.without(w["id"], {str(d) for d in body.exclude}, owner)


@app.get("/api/workspaces/{ws_id}/history")
def history(w: dict = Depends(opened)):
    return db.rows("select a.id, a.action, a.detail, a.undone, a.created_at, f.title from audit a left join findings f on f.id = "
                   "a.finding_id where a.workspace_id = %s order by a.id desc limit 100", w["id"])


@app.get("/api/workspaces/{ws_id}/report.html")
def report_html(w: dict = Depends(opened)):
    r = HTMLResponse(report.html(w, conflicts.documents(w["id"])))
    r.headers["Content-Security-Policy"] = "default-src 'none'; img-src data:; style-src 'unsafe-inline'; frame-ancestors 'none'"
    return r


@app.get("/api/workspaces/{ws_id}/findings.csv")
def report_csv(w: dict = Depends(opened)):
    return Response(report.table(w), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="findings.csv"'})


@app.get("/api/workspaces/{ws_id}/entities")
def entities(w: dict = Depends(opened)):
    return db.rows("select e.id, e.name, e.aliases, count(c.id) as claims, count(distinct c.document_id) as documents from entities e "
                   "left join claims c on c.entity_id = e.id where e.workspace_id = %s group by e.id order by claims desc, e.name", w["id"])


class Merge(BaseModel):
    keep: int
    drop: int


@app.post("/api/workspaces/{ws_id}/entities/merge")
def merge(body: Merge, w: dict = Depends(editable)):
    if body.keep == body.drop or len(db.rows("select 1 from entities where workspace_id = %s and id = any(%s)", w["id"],
                                             [body.keep, body.drop])) != 2:
        raise HTTPException(422, "Choose two different names.")
    workspace.merge_entities(w["id"], body.keep, body.drop)
    return entities(w)


class Split(BaseModel):
    entity: int
    alias: str = Field(max_length=120)


@app.post("/api/workspaces/{ws_id}/entities/split")
def split(body: Split, w: dict = Depends(editable)):
    if not db.row("select 1 from entities where workspace_id = %s and id = %s and %s = any(aliases)", w["id"], body.entity, body.alias):
        raise HTTPException(422, "That name is not part of this entry.")
    workspace.split_entity(w["id"], body.entity, body.alias)
    return entities(w)


# -- questions --------------------------------------------------------------------------------------

class Selected(BaseModel):
    text: str = Field(min_length=3, max_length=1500)
    origin: dict | None = None


@app.post("/api/workspaces/{ws_id}/disagree")
def disagree(body: Selected, w: dict = Depends(opened), who: str = Depends(visitor)):
    origin = None
    if body.origin:
        try:
            origin = {"document": str(UUID(str(body.origin["document"]))), "start": int(body.origin["start"]), "end": int(body.origin["end"])}
        except (KeyError, ValueError, TypeError) as e:
            raise HTTPException(422, "The selection could not be read.") from e
    docs = ready(w["id"])
    spend(who)
    try:
        return probe.disagree(docs, " ".join(body.text.split()), origin)
    except llm.LLMError as e:
        raise HTTPException(503, "The comparison could not be completed. Please try again in a minute.") from e


class Pasted(BaseModel):
    text: str = Field(min_length=8, max_length=4000)


@app.post("/api/workspaces/{ws_id}/verify")
def verify_text(body: Pasted, w: dict = Depends(opened), who: str = Depends(visitor)):
    docs = ready(w["id"])
    spend(who)
    try:
        return probe.check_text(docs, body.text)
    except llm.LLMError as e:
        raise HTTPException(503, "The check could not be completed. Please try again in a minute.") from e


class Pin(BaseModel):
    value: bool


@app.post("/api/answers/{answer_id}/pin", status_code=204)
def pin(answer_id: UUID, body: Pin, owner: str = Depends(session)):
    db.run("update answers set pinned = %s where id = %s and owner = %s", body.value, answer_id, owner)


class Ask(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    previous: list[UUID] = Field(default=[], max_length=3)
    scope: list[UUID] = Field(default=[], max_length=100)


@app.post("/api/workspaces/{ws_id}/questions")
def question(body: Ask, w: dict = Depends(opened), who: str = Depends(visitor), owner: str = Depends(session)):
    docs = ready(w["id"], body.scope)
    q = " ".join(body.question.split())
    history = []
    for a in body.previous:
        r = db.row("select question, body from answers where id = %s and workspace_id = %s and owner = any(%s)", a, w["id"],
                   [owner, "sample"])
        if r:
            history.append({"question": r["question"], "answer": " ".join(p["text"] for p in r["body"].get("points", []))})
    scope = sorted(body.scope) if body.scope and len(docs) < len(conflicts.documents(w["id"])) else []
    if not history or not q.lower().startswith(("what about", "and ", "why", "how about", "is that", "does that")):
        # The same question about the same documents has the same answer, so it isn't paid for twice.
        same = db.row("select id, body, pinned from answers where workspace_id = %s and owner = any(%s) and lower(question) = lower(%s) and "
                      "status = 'done' and scope = %s and created_at > (select max(created_at) from documents where workspace_id = %s) "
                      "order by created_at desc limit 1", w["id"], [owner, "sample"], q, scope, w["id"])
        if same:
            ready_made = {"id": str(same["id"]), "question": q, "pinned": same["pinned"], "impact": [], "older": False, "cached": True, **same["body"]}
            return StreamingResponse(iter([_sse("done", ready_made)]), media_type="text/event-stream")
    spend(who)
    events: queue.Queue = queue.Queue()

    def work() -> None:
        runs.visitor.set(who)
        row = db.row("insert into answers (workspace_id, owner, scope, question) values (%s, %s, %s, %s) returning id",
                     w["id"], owner, scope, q)
        try:
            out = Answerer(docs, lambda kind, data: events.put((kind, data))).run(q, history)
            db.run("update answers set status = 'done', body = %s where id = %s", Jsonb(out), row["id"])
            events.put(("done", {"id": str(row["id"]), "question": q, "pinned": False, "impact": [], "older": False, **out}))
        except Exception as e:  # noqa: BLE001
            log.warning("question failed: %s: %s", type(e).__name__, e if isinstance(e, llm.LLMError) else "")
            db.run("update answers set status = 'failed' where id = %s", row["id"])
            events.put(("failed", {"message": "The answer could not be completed. Please try again in a minute."}))
        finally:
            events.put(None)

    def stream():
        threading.Thread(target=work, daemon=True).start()
        while True:
            try:
                item = events.get(timeout=10)
            except queue.Empty:
                yield ": waiting\n\n"
                continue
            if item is None:
                return
            yield _sse(*item)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})


def _sse(kind: str, data: dict) -> str:
    return f"event: {kind}\ndata: {json.dumps(data, default=str)}\n\n"


@app.get("/api/evals")
def evals():
    out = {}
    for name in ("retrieval", "answers", "adapter", "conflicts", "realsets"):
        p = RESULTS / f"{name}.json"
        out[name] = json.loads(p.read_text()) if p.exists() else None
    return out


# -- MCP ---------------------------------------------------------------------------------------

@app.post("/api/mcp-link")
def mcp_link(owner: str = Depends(session)):
    """A private address for connecting an assistant to this session's contracts."""
    return {"url": f"{settings.public_url}/mcp/{owner}.{_hash('mcp:' + owner)}/"}


class McpGate:
    """Checks the token in /mcp/<token>/ and hands the request to the MCP app."""

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return
        token = scope["path"].removeprefix(scope.get("root_path", "")).strip("/").split("/")[0]
        owner, _, sig = token.partition(".")
        if not owner or not hmac.compare_digest(sig, _hash("mcp:" + owner)):
            await Response("Unknown connection link", 404)(scope, receive, send)
            return
        who = visitor(Request(scope))
        if not await asyncio.to_thread(db.spend, who, "mcp", 300, 3000):
            await Response("Daily limit reached", 429)(scope, receive, send)
            return
        mark = mcp_server.owner.set(owner)
        try:
            await mcp_server.app({**scope, "path": "/", "raw_path": b"/", "root_path": ""},
                                 receive, send)
        finally:
            mcp_server.owner.reset(mark)


app.mount("/mcp", McpGate())


@app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
def web(path: str):
    if path.startswith("api/"):
        raise HTTPException(404)
    f = (WEB / path).resolve()
    if path and f.is_file() and f.is_relative_to(WEB):
        cache = "public, max-age=31536000, immutable" if path.startswith("assets/") else "no-cache"
        return FileResponse(f, headers={"Cache-Control": cache})
    return FileResponse(WEB / "index.html", headers={"Cache-Control": "no-cache"})
