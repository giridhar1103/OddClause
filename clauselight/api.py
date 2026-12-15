"""HTTP API and the built web app."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import queue
import secrets
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID

from fastapi import Depends, FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from . import db, ingest, llm, mcp_server, models
from .answer import Answerer
from .config import settings
from .pdf import render

log = logging.getLogger(__name__)
COOKIE = "clauselight"
ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web" / "dist"
RESULTS = ROOT / "evals" / "results"     # published runs, kept in the repository


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init()
    await asyncio.to_thread(lambda: (models.embedder(), models.reranker()))
    ingest.start()
    async with mcp_server.server.session_manager.run():
        yield


app = FastAPI(title="ClauseLight", lifespan=lifespan, docs_url=None, redoc_url=None,
              openapi_url=None)


@app.middleware("http")
async def headers(request: Request, call_next):
    r = await call_next(request)
    r.headers.setdefault("X-Content-Type-Options", "nosniff")
    r.headers.setdefault("Referrer-Policy", "no-referrer")
    r.headers.setdefault(
        "Content-Security-Policy", "default-src 'self'; img-src 'self' blob: data:; "
        "style-src 'self' 'unsafe-inline'; font-src 'self'; frame-ancestors 'none'")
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
    ip = request.headers.get("x-client-ip") or (request.client.host if request.client else "?")
    return _hash("ip:" + ip)


def document(doc_id: UUID, owner: str = Depends(session)) -> dict:
    d = db.row("select * from documents where id = %s and (owner = %s or is_sample)", doc_id, owner)
    if not d:
        raise HTTPException(404, "This contract is not available. Uploads are deleted after "
                                 f"{settings.retention_hours} hours.")
    return d


def _card(d: dict) -> dict:
    keys = ("id", "filename", "title", "kind", "overview", "status", "stage", "progress", "error",
            "page_count", "ocr_pages", "chunk_count", "timings", "terms_status", "is_sample",
            "expires_at")
    return {k: d[k] for k in keys}


# -- routes ------------------------------------------------------------------------------------

@app.get("/api/health")
def health():
    db.row("select 1 as ok")
    return {"ok": True}


@app.get("/api/info")
def info(who: str = Depends(visitor)):
    used = db.row("select coalesce(sum(count) filter (where visitor = %s), 0) as mine, "
                  "coalesce(sum(count), 0) as site from usage where day = current_date "
                  "and kind = 'question'", who)
    left = min(settings.visitor_questions - used["mine"], settings.site_questions - used["site"])
    return {"model": llm.label("answer"), "max_mb": settings.max_upload_mb,
            "max_pages": settings.max_pages, "retention_hours": settings.retention_hours,
            "questions_left": max(0, left)}


@app.get("/api/documents")
def documents(owner: str = Depends(session)):
    cols = ("id, filename, title, kind, overview, status, stage, progress, error, page_count, "
            "ocr_pages, chunk_count, timings, terms_status, is_sample, expires_at")
    return {"mine": db.rows(f"select {cols} from documents where owner = %s and not is_sample "
                            "order by created_at desc", owner),
            "samples": db.rows(f"select {cols} from documents where is_sample and status = 'ready' "
                               "order by created_at")}


@app.post("/api/documents", status_code=201)
async def upload(file: UploadFile = File(...), owner: str = Depends(session),
                 who: str = Depends(visitor)):
    limit = settings.max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"This file is over the {settings.max_upload_mb} MB limit.")
    if b"%PDF-" not in data[:1024]:
        raise HTTPException(415, "This file is not a PDF.")

    def save():
        if not db.spend(who, "upload", settings.visitor_uploads, settings.site_uploads):
            raise HTTPException(429, "The daily upload limit has been reached. Please come back "
                                     "tomorrow, or open one of the sample contracts.")
        return ingest.submit(owner, Path(file.filename or "contract.pdf").name, data)

    return {"id": await asyncio.to_thread(save)}


@app.get("/api/documents/{doc_id}")
def show(d: dict = Depends(document)):
    pages = db.rows("select number, width, height, ocr from pages where document_id = %s "
                    "order by number", d["id"])
    terms = [r["body"] for r in db.rows("select body from terms where document_id = %s "
                                        "order by position", d["id"])]
    for t in terms:
        for q in t.get("quotes", []):
            q["text"] = d["text"][q["start"]:q["end"]]
    answers = [] if d["is_sample"] else [
        {"id": a["id"], "question": a["question"], **a["body"]} for a in db.rows(
            "select id, question, body from answers where document_id = %s and status = 'done' "
            "order by created_at", d["id"])]
    return {**_card(d), "pages": pages, "terms": terms, "answers": answers}


@app.post("/api/documents/{doc_id}/delete", status_code=204)
def delete(doc_id: UUID, owner: str = Depends(session)):
    if db.run("delete from documents where id = %s and owner = %s and not is_sample", doc_id,
              owner):
        ingest.file_of(doc_id).unlink(missing_ok=True)


@app.get("/api/documents/{doc_id}/pages/{number}.webp")
def page_image(number: int, w: int = 1100, d: dict = Depends(document)):
    if not 1 <= number <= d["page_count"]:
        raise HTTPException(404, "No such page.")
    width = 1600 if w > 1100 else 1100 if w > 400 else 260
    return Response(render(ingest.file_of(d["id"]), number, width), media_type="image/webp",
                    headers={"Cache-Control": "private, max-age=3600"})


class Ask(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    previous: list[UUID] = Field(default=[], max_length=3)


@app.post("/api/documents/{doc_id}/questions")
def question(body: Ask, d: dict = Depends(document), who: str = Depends(visitor)):
    if d["status"] != "ready":
        raise HTTPException(409, "This contract is still being read.")
    q = " ".join(body.question.split())
    history = []
    for a in body.previous:
        r = db.row("select question, body from answers where id = %s and document_id = %s", a,
                   d["id"])
        if r:
            history.append({"question": r["question"], "answer": " ".join(
                p["text"] for p in r["body"].get("points", []))})
    # The same first question about the same contract has the same answer.
    cached = None if history else db.row(
        "select id, body from answers where document_id = %s and lower(question) = lower(%s) and "
        "status = 'done' and not (body ? 'follow_up') order by created_at desc limit 1", d["id"], q)
    if cached:
        return StreamingResponse(iter([_sse("done", {"id": str(cached["id"]), "question": q,
                                                     "cached": True, **cached["body"]})]),
                                 media_type="text/event-stream")
    if not db.spend(who, "question", settings.visitor_questions, settings.site_questions):
        raise HTTPException(429, "The daily question limit has been reached. The key terms and "
                                 "sample answers still work, and the limit resets at midnight UTC.")
    events: queue.Queue = queue.Queue()

    def work() -> None:
        row = db.row("insert into answers (document_id, question) values (%s, %s) returning id",
                     d["id"], q)
        try:
            out = Answerer(d, lambda kind, data: events.put((kind, data))).run(q, history)
            if history:
                out["follow_up"] = True
            db.run("update answers set status = 'done', body = %s where id = %s", Jsonb(out),
                   row["id"])
            events.put(("done", {"id": str(row["id"]), "question": q, **out}))
        except Exception as e:  # noqa: BLE001
            log.warning("question failed: %s: %s", type(e).__name__,
                        e if isinstance(e, llm.LLMError) else "")
            db.run("update answers set status = 'failed' where id = %s", row["id"])
            events.put(("failed", {"message": "The answer could not be completed. "
                                              "Please try again in a minute."}))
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

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"X-Accel-Buffering": "no"})


def _sse(kind: str, data: dict) -> str:
    return f"event: {kind}\ndata: {json.dumps(data, default=str)}\n\n"


@app.get("/api/evals")
def evals():
    out = {}
    for name in ("retrieval", "answers", "adapter"):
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


@app.get("/{path:path}", include_in_schema=False)
def web(path: str):
    if path.startswith("api/"):
        raise HTTPException(404)
    f = (WEB / path).resolve()
    if path and f.is_file() and f.is_relative_to(WEB):
        cache = "public, max-age=31536000, immutable" if path.startswith("assets/") else "no-cache"
        return FileResponse(f, headers={"Cache-Control": cache})
    return FileResponse(WEB / "index.html", headers={"Cache-Control": "no-cache"})
