import os

import numpy as np
import pytest

os.environ.setdefault("ODDCLAUSE_PROVIDERS", "/nonexistent.json")
URL = os.environ.get("ODDCLAUSE_TEST_DB")


class FakeModel:
    def passages(self, texts, batch=8, on_progress=None):
        return np.ones((len(texts), 384), dtype=np.float32) / 384 ** 0.5

    def query(self, text):
        return self.passages([text])[0]

    def scores(self, query, texts=None, batch=8):
        """Reranker scores (query, texts) or contradiction scores (pairs)."""
        return np.arange(len(query if texts is None else texts), dtype=np.float32)


@pytest.fixture(scope="session")
def app(tmp_path_factory):
    import psycopg
    from fastapi.testclient import TestClient

    from oddclause import api, config, db, models
    values = {"db": URL, "data": tmp_path_factory.mktemp("data"), "visitor_uploads": 3}
    for name, value in values.items():
        object.__setattr__(config.settings, name, value)
    with psycopg.connect(URL, autocommit=True) as c:
        c.execute("create extension if not exists vector")
        # A fresh start, in a database that exists only for tests.
        for (name,) in c.execute("select tablename from pg_tables where schemaname = 'public'").fetchall():
            c.execute(f'drop table "{name}" cascade')
    db.pool.cache_clear()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(models, "embedder", FakeModel)
        patch.setattr(models, "reranker", FakeModel)
        patch.setattr(models, "contradiction", FakeModel)
        with TestClient(api.app):
            yield api.app


@pytest.fixture
def clients(app):
    """Two visitors with separate cookies, and fresh daily limits."""
    from fastapi.testclient import TestClient

    from oddclause import db
    db.run("delete from usage")
    return TestClient(app), TestClient(app)


@pytest.fixture
def files(tmp_path):
    from tests.test_pdf import LINES, make
    return (make(tmp_path / "Agreement.pdf"), make(tmp_path / "Order.pdf", 3, [line.replace("two", "three") for line in LINES]))
