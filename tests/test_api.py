"""The HTTP API against a real database. Set CLAUSELIGHT_TEST_DB to run."""

import os
import time

import numpy as np
import pytest

URL = os.environ.get("CLAUSELIGHT_TEST_DB")
pytestmark = pytest.mark.skipif(not URL, reason="needs CLAUSELIGHT_TEST_DB")


class FakeModel:
    def passages(self, texts, batch=8, on_progress=None):
        return np.ones((len(texts), 384), dtype=np.float32) / 384 ** 0.5

    def query(self, text):
        return self.passages([text])[0]

    def scores(self, query, texts, batch=8):
        return np.arange(len(texts), dtype=np.float32)


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    import psycopg
    from fastapi.testclient import TestClient

    from clauselight import api, config, db, models
    values = {"db": URL, "data": tmp_path_factory.mktemp("data"), "visitor_uploads": 3}
    for name, value in values.items():
        object.__setattr__(config.settings, name, value)
    with psycopg.connect(URL, autocommit=True) as c:
        c.execute("create extension if not exists vector")
        c.execute("drop table if exists documents, pages, chunks, terms, answers, library, usage "
                  "cascade")
    db.pool.cache_clear()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(models, "embedder", FakeModel)
        patch.setattr(models, "reranker", FakeModel)
        with TestClient(api.app):
            yield api.app


@pytest.fixture
def clients(app):
    """Two visitors with separate cookies, and fresh daily limits."""
    from fastapi.testclient import TestClient

    from clauselight import db
    db.run("delete from usage")
    return TestClient(app), TestClient(app)


def upload(client, path):
    with open(path, "rb") as f:
        return client.post("/api/documents", files={"file": ("a.pdf", f, "application/pdf")})


def wait(client, doc_id):
    for _ in range(100):
        d = client.get(f"/api/documents/{doc_id}").json()
        if d["status"] in ("ready", "failed"):
            return d
        time.sleep(0.1)
    raise AssertionError("never finished")


def test_upload_is_private_limited_and_deletable(clients, tmp_path):
    from tests.test_pdf import make
    mine, other = clients
    pdf = make(tmp_path / "a.pdf")
    doc_id = upload(mine, pdf).json()["id"]
    assert wait(mine, doc_id)["status"] == "ready"
    assert mine.get(f"/api/documents/{doc_id}/pages/1.webp").status_code == 200

    # Another visitor can neither see, search, nor delete it.
    assert other.get(f"/api/documents/{doc_id}").status_code == 404
    assert other.get(f"/api/documents/{doc_id}/pages/1.webp").status_code == 404
    assert other.post(f"/api/documents/{doc_id}/questions",
                      json={"question": "What is this?"}).status_code == 404
    other.post(f"/api/documents/{doc_id}/delete")
    assert mine.get(f"/api/documents/{doc_id}").status_code == 200

    assert mine.post(f"/api/documents/{doc_id}/delete").status_code == 204
    assert mine.get(f"/api/documents/{doc_id}").status_code == 404

    assert [upload(mine, pdf).status_code for _ in range(3)] == [201, 201, 429]


def test_rejects_files_that_are_not_pdfs(clients):
    r = clients[0].post("/api/documents", files={"file": ("a.pdf", b"hello", "application/pdf")})
    assert r.status_code == 415


def test_expired_contracts_are_purged(clients, tmp_path):
    from clauselight import db, ingest
    from tests.test_pdf import make
    mine, _ = clients
    doc_id = upload(mine, make(tmp_path / "a.pdf")).json()["id"]
    wait(mine, doc_id)
    db.run("update documents set expires_at = now() - interval '1 minute' where id = %s", doc_id)
    ingest.purge()
    assert mine.get(f"/api/documents/{doc_id}").status_code == 404
    assert not ingest.file_of(doc_id).exists()
    assert not db.rows("select 1 from chunks where document_id = %s", doc_id)


def test_mcp_needs_a_valid_link(clients):
    mine, _ = clients
    call = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    head = {"Accept": "application/json, text/event-stream"}
    assert mine.post("/mcp/wrong.token/", json=call, headers=head).status_code == 404
    path = "/mcp/" + mine.post("/api/mcp-link").json()["url"].split("/mcp/")[1]
    r = mine.post(path, json=call, headers=head)
    assert r.status_code == 200
    assert {t["name"] for t in r.json()["result"]["tools"]} >= {"search_contract", "key_terms"}
