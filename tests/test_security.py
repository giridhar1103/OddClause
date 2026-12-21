"""Attacks the service must survive: hostile files, floods, cross-site requests and leaks between visitors."""

import io
import os
import random
import shutil
import time

import pypdfium2 as pdfium
import pytest
from PIL import Image

from oddclause import pdf, sandbox, structure
from oddclause.config import settings
from tests.test_api import URL, finding, new_set, wait
from tests.test_pdf import LINES, make

needs_db = pytest.mark.skipif(not URL, reason="needs ODDCLAUSE_TEST_DB")


@pytest.fixture
def setting():
    """Change a setting for one test. Settings are frozen, so this goes around that and puts it back."""
    old = {}

    def change(name, value):
        old.setdefault(name, getattr(settings, name))
        object.__setattr__(settings, name, value)
    yield change
    for name, value in old.items():
        object.__setattr__(settings, name, value)


# -- hostile files ------------------------------------------------------------------------------------

def _abort(_note):
    os.abort()


def _hang(_note):
    time.sleep(60)


def _hoard(_note):
    return bytearray(3 * 1024 ** 3)


def _refuse(note):
    note(1, 2)
    raise pdf.PdfError("not a contract")


def test_a_reader_that_crashes_hangs_or_hoards_memory_fails_alone():
    for target, why in ((_abort, "crashed"), (_hang, "timeout"), (_hoard, "memory")):
        t0 = time.monotonic()
        with pytest.raises(sandbox.Failed) as e:
            sandbox.run(target, seconds=2, memory_mb=400)
        assert e.value.why == why and time.monotonic() - t0 < 10
    seen = []
    with pytest.raises(pdf.PdfError, match="not a contract"):
        sandbox.run(_refuse, seconds=10, memory_mb=400, on_note=lambda *n: seen.append(n))
    assert seen == [(1, 2)]


def test_a_failed_reader_becomes_a_message_for_the_uploader(tmp_path, monkeypatch):
    def crash(*_a, **_k):
        raise sandbox.Failed("crashed")
    monkeypatch.setattr(sandbox, "run", crash)
    with pytest.raises(pdf.PdfError, match="could not be read safely"):
        pdf.read(make(tmp_path / "a.pdf"))


def test_the_isolated_reader_gives_the_same_result_and_draws_thumbnails(tmp_path):
    path = make(tmp_path / "a.pdf")
    got = pdf.read(path, thumbs=tmp_path / "pages")
    assert got.text == pdf.parse(path).text
    assert sorted(p.name for p in (tmp_path / "pages").iterdir()) == ["1-260.webp", "2-260.webp", "3-260.webp", "4-260.webp"]


def test_a_page_of_any_shape_is_drawn_within_the_pixel_budget(tmp_path):
    doc = pdfium.PdfDocument.new()
    doc.new_page(30, 14000)   # a strip 200 inches tall
    doc.new_page(14000, 14000)
    doc.save(tmp_path / "tall.pdf")
    for page in (1, 2):
        w, h = Image.open(io.BytesIO(pdf.render(tmp_path / "tall.pdf", page, 2400))).size
        assert w * h <= pdf.MAX_PIXELS * 1.01
    w, h = Image.open(io.BytesIO(pdf.crop(tmp_path / "tall.pdf", 1, [0, 0, 0.01, 1], 1600))).size
    assert w * h <= pdf.MAX_PIXELS * 1.01


def test_too_much_text_in_one_file_is_refused(tmp_path, setting):
    setting("max_chars", 200)
    with pytest.raises(pdf.PdfError, match="more text"):
        pdf.parse(make(tmp_path / "a.pdf"))


def test_a_page_of_thousands_of_lines_is_not_searched_for_tables(tmp_path):
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(tmp_path / "mesh.pdf"), pagesize=letter)
    for i, line in enumerate(LINES):
        c.drawString(72, 700 - 40 * i, line)
    for i in range(pdf.MAX_LINES + 500):
        x = 72 + (i % 60) * 7
        c.line(x, 100, x, 400)
    c.showPage()
    c.save()
    t0 = time.monotonic()
    got = pdf.parse(tmp_path / "mesh.pdf")
    assert "two years" in got.text and not got.cells and time.monotonic() - t0 < 30


def test_comparing_two_repetitive_files_takes_moments_not_hours():
    many = " ".join(["the"] * 48_000)
    t0 = time.monotonic()
    assert structure.word_changes(many, many[:-3] + "an", 200)
    assert structure.word_changes(" ".join(["a", "b"] * 24_000), " ".join(["b", "a"] * 24_000), 200)
    assert time.monotonic() - t0 < 3


def test_the_bounded_comparison_still_lines_texts_up_exactly(monkeypatch):
    monkeypatch.setattr(structure, "WORK", 40)   # every comparison takes the long-text route
    random.seed(7)
    words = [f"w{i}" for i in range(50)]
    for _ in range(300):
        xs = random.choices(words, k=random.randint(0, 70))
        ys = list(xs)
        for _ in range(random.randint(0, 6)):
            k = random.randint(0, len(ys))
            ys[k:k + random.randint(0, 2)] = random.choices(words, k=random.randint(0, 2))
        rebuilt, i, j = [], 0, 0
        for tag, i1, i2, j1, j2 in structure.opcodes(xs, ys):
            assert (i1, j1) == (i, j) and (tag != "equal" or xs[i1:i2] == ys[j1:j2])
            rebuilt += ys[j1:j2]
            i, j = i2, j2
        assert rebuilt == ys and i == len(xs)


# -- jobs and budgets -------------------------------------------------------------------------------

@needs_db
def test_a_job_that_keeps_stopping_the_service_is_given_up(clients, files, monkeypatch):
    from oddclause import db, ingest
    mine, _ = clients
    ws, (doc, _) = new_set(mine, *files)
    wait(mine, ws)
    db.run("insert into jobs (kind, workspace_id, document_id, attempts) values ('ingest', %s, %s, %s)", ws, doc, ingest.ATTEMPTS)
    monkeypatch.setitem(ingest._RUN, "ingest", lambda job: pytest.fail("ran a job that keeps crashing the service"))
    ingest.run_next("read")   # the app's own workers may take it first; either way it must not run
    for _ in range(50):
        if db.row("select status from jobs where document_id = %s order by id desc limit 1", doc)["status"] == "failed":
            break
        time.sleep(0.1)
    assert db.row("select status from jobs where document_id = %s order by id desc limit 1", doc)["status"] == "failed"
    assert db.row("select status from documents where id = %s", doc)["status"] == "failed"


@needs_db
def test_model_calls_stop_once_the_day_is_far_over_budget(app, monkeypatch):
    from oddclause import db, llm, runs
    db.run("delete from usage")
    monkeypatch.setattr(llm, "_chain", lambda role: pytest.fail("called the model"))
    mark = runs.visitor.set("greedy")
    try:
        db.run("insert into usage values (current_date, 'greedy', 'tokens', %s)", int(settings.visitor_tokens * 1.5))
        with pytest.raises(llm.OverBudget):
            llm.ask("answer", "", "", {})
    finally:
        runs.visitor.reset(mark)
        db.run("delete from usage")


# -- requests -------------------------------------------------------------------------------------------

@needs_db
def test_changes_sent_from_other_sites_are_refused(clients):
    mine, _ = clients
    body = {"name": "Deal"}
    refused = [{"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "same-site"}, {"Origin": "https://evil.example"}]
    for h in refused:
        r = mine.post("/api/workspaces", json=body, headers=h)
        assert r.status_code == 403, h
    for h in ({"Sec-Fetch-Site": "same-origin"}, {"Origin": "http://127.0.0.1:8060"}, {}):
        assert mine.post("/api/workspaces", json=body, headers=h).status_code == 201, h
    assert mine.get("/api/workspaces", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 200


@needs_db
def test_responses_carry_protective_headers(clients, setting):
    mine, _ = clients
    h = mine.get("/api/health").headers
    assert {"object-src 'none'", "base-uri 'none'", "frame-ancestors 'none'"} <= {p.strip() for p in h["content-security-policy"].split(";")}
    assert h["cross-origin-opener-policy"] == "same-origin" and h["cache-control"] == "private, no-store"
    assert "strict-transport-security" not in h
    setting("public_url", "https://example.com/oddclause")
    assert mine.get("/api/health").headers["strict-transport-security"].startswith("max-age=")


def test_a_whole_ipv6_network_counts_as_one_visitor():
    from oddclause.api import network
    assert network("2001:db8:1:2:aaaa::1") == network("2001:db8:1:2:ffff::9") != network("2001:db8:1:3::1")
    assert network("::ffff:203.0.113.9") == network("203.0.113.9") == "203.0.113.9"
    assert network("not an address") == "not an address"


def test_one_visitor_holds_at_most_a_few_heavy_requests():
    from fastapi import HTTPException

    from oddclause.api import _busy, heavy
    with heavy("v"), heavy("v"):
        with pytest.raises(HTTPException) as e, heavy("v"):
            pass
        assert e.value.status_code == 429
        with heavy("someone else"):
            pass
    assert "v" not in _busy


@needs_db
def test_new_sets_and_copies_are_limited_per_address(clients, setting):
    from oddclause import db
    mine, other = clients
    setting("visitor_sets", 2)
    ws = mine.post("/api/workspaces", json={"name": "a"}).json()["id"]
    db.run("update workspaces set is_sample = true where id = %s", ws)
    assert other.post(f"/api/workspaces/{ws}/copy").status_code == 201
    # A fresh cookie is a new session, but the same address.
    assert other.post("/api/workspaces", json={"name": "b"}).status_code == 429
    assert other.post(f"/api/workspaces/{ws}/copy").status_code == 429


@needs_db
def test_reading_boxes_from_pictures_is_limited(clients, files, setting):
    mine, _ = clients
    ws, (doc, _) = new_set(mine, *files)
    wait(mine, ws)
    setting("visitor_ocr", 1)
    blank = {"page": 1, "rect": [0.6, 0.3, 0.9, 0.45], "action": "text", "snap": False}
    assert mine.post(f"/api/documents/{doc}/region", json=blank).status_code == 200
    assert mine.post(f"/api/documents/{doc}/region", json=blank).status_code == 429
    words = {"page": 1, "rect": [0, 0, 1, 1], "action": "text"}
    assert mine.post(f"/api/documents/{doc}/region", json=words).status_code == 200


# -- privacy between visitors -----------------------------------------------------------------------------

@needs_db
def test_questions_others_asked_about_a_sample_stay_private(clients, files):
    from psycopg.types.json import Jsonb

    from oddclause import api, db, ingest
    mine, other = clients
    ws, (a, b) = new_set(mine, *files)
    wait(mine, ws)
    f = finding(ws, [a, b])
    db.run("update workspaces set owner = 'sample', is_sample = true where id = %s", ws)
    me = api._hash(mine.cookies["oddclause"])
    point = {"text": "x", "quotes": [{"document": a, "start": 5, "end": 40}]}
    for owner, question in ((me, "my private question"), ("sample", "the sample's question")):
        db.run("insert into answers (workspace_id, owner, question, status, body, created_at) values (%s, %s, %s, 'done', %s, "
               "now() - interval '2 days')", ws, owner, question, Jsonb({"conflicts": [{"id": f}], "points": [point]}))
    seen = {x["question"] for x in other.get(f"/api/findings/{f}").json()["answers"]}
    assert seen == {"the sample's question"}
    assert {x["question"] for x in mine.get(f"/api/findings/{f}").json()["answers"]} == {"my private question", "the sample's question"}
    gone = other.post(f"/api/workspaces/{ws}/without", json={"exclude": [a]}).json()["answers"]
    assert {x["question"] for x in gone} == {"the sample's question"}
    ingest.purge()
    assert [r["question"] for r in db.rows("select question from answers where workspace_id = %s", ws)] == ["the sample's question"]


def _whoami(_note):
    import socket
    try:
        socket.create_connection(("127.0.0.1", 5432), timeout=2).close()
        online = True
    except OSError:
        online = False
    try:
        open("/root/.bashrc").close()
        private = True
    except OSError:
        private = False
    return os.getuid(), online, private


@pytest.mark.skipif(os.getuid() != 0, reason="dropping to another user needs root")
def test_the_child_reading_a_file_can_reach_nothing():
    uid, online, private = sandbox.run(_whoami, seconds=10, memory_mb=400)
    assert (uid, online, private) == (sandbox.NOBODY, False, False)


@pytest.mark.skipif(not shutil.which("tesseract"), reason="needs tesseract")
def test_scanned_and_real_pages_are_read_in_the_confined_child(tmp_path):
    doc = pdfium.PdfDocument(make(tmp_path / "a.pdf", 1))
    doc[0].render(scale=200 / 72).to_pil().convert("RGB").save(tmp_path / "scan.pdf", resolution=200)
    got = pdf.read(tmp_path / "scan.pdf", thumbs=tmp_path / "small")
    assert got.ocr_pages == 1 and "sixty" in got.text and (tmp_path / "small" / "1-260.webp").exists()
    assert pdf.crop(tmp_path / "scan.pdf", 1, [0.1, 0.1, 0.5, 0.3]).startswith(b"\x89PNG")


def test_a_public_server_will_not_start_with_the_default_secret(setting):
    from fastapi.testclient import TestClient

    from oddclause import api
    setting("public_url", "https://example.com/oddclause")
    setting("secret", "dev-only")
    with pytest.raises(RuntimeError, match="ODDCLAUSE_SECRET"), TestClient(api.app):
        pass


def test_settings_never_show_the_database_password():
    assert "secret=" not in repr(settings) and "db=" not in repr(settings)
