"""The HTTP API against a real database. Set ODDCLAUSE_TEST_DB to run."""

import os
import time

import pytest

URL = os.environ.get("ODDCLAUSE_TEST_DB")
pytestmark = pytest.mark.skipif(not URL, reason="needs ODDCLAUSE_TEST_DB")


def new_set(client, *files):
    ws = client.post("/api/workspaces", json={"name": "Deal"}).json()["id"]
    return ws, [upload(client, ws, f).json()["id"] for f in files]


def upload(client, ws, path):
    with open(path, "rb") as f:
        return client.post(f"/api/workspaces/{ws}/documents", files={"file": (path.name, f, "application/pdf")})


def wait(client, ws):
    """Until everything that needs no model is finished."""
    for _ in range(150):
        w = client.get(f"/api/workspaces/{ws}").json()
        if all(d["status"] in ("ready", "failed") for d in w["documents"]):
            return w
        time.sleep(0.1)
    raise AssertionError("never finished")


def finding(ws, docs, title="30 or 45 days"):
    from oddclause import db
    f = db.row("insert into findings (workspace_id, category, title, verification) values (%s, 'direct contradiction', %s, "
               "'verified') returning id", ws, title)["id"]
    for i, d in enumerate(docs):
        db.run("insert into finding_sources values (%s, %s, %s, null, %s, 'conflicting', 5, 40)", f, i, d, f"side {i}")
    return str(f)


def test_a_set_is_private(clients, files):
    mine, other = clients
    ws, (doc, _) = new_set(mine, *files)
    assert len(wait(mine, ws)["documents"]) == 2
    f = finding(ws, [doc])
    reads = [f"workspaces/{ws}", f"documents/{doc}", f"documents/{doc}/pages/1", f"documents/{doc}/pages/1/image.webp",
             f"documents/{doc}/find?q=notice", f"findings/{f}", f"workspaces/{ws}/report.html", f"workspaces/{ws}/findings.csv",
             f"workspaces/{ws}/timeline", f"workspaces/{ws}/entities", f"workspaces/{ws}/cleared", f"workspaces/{ws}/history",
             f"documents/{doc}/compare/{doc}"]
    assert {r: mine.get(f"/api/{r}").status_code for r in reads} == dict.fromkeys(reads, 200)
    assert {r: other.get(f"/api/{r}").status_code for r in reads} == dict.fromkeys(reads, 404)
    changes = {f"workspaces/{ws}/questions": {"question": "What is this?"}, f"workspaces/{ws}/disagree": {"text": "two years"},
               f"workspaces/{ws}/verify": {"text": "It lasts two years."}, f"workspaces/{ws}/delete": {}, f"workspaces/{ws}/copy": {},
               f"documents/{doc}/delete": {}, f"documents/{doc}/authority": {"value": True}, f"findings/{f}/review": {"action": "dismiss"},
               f"documents/{doc}/region": {"page": 1, "rect": [0, 0, 1, 1], "action": "text"}, f"workspaces/{ws}/rename": {"name": "x"}}
    assert {r: other.post(f"/api/{r}", json=b).status_code for r, b in changes.items()} == dict.fromkeys(changes, 404)
    assert len(wait(mine, ws)["documents"]) == 2


def test_a_sample_can_be_read_and_copied_but_not_changed(clients, files):
    from oddclause import db, ingest
    mine, other = clients
    ws, (a, b) = new_set(mine, *files)
    wait(mine, ws)
    f = finding(ws, [a, b])
    db.run("update workspaces set owner = 'sample', is_sample = true where id = %s", ws)
    assert other.get(f"/api/findings/{f}").status_code == 200
    for path, body in ((f"findings/{f}/review", {"action": "dismiss"}), (f"workspaces/{ws}/delete", {}), (f"documents/{a}/delete", {})):
        assert other.post(f"/api/{path}", json=body).status_code == 403

    copy = other.post(f"/api/workspaces/{ws}/copy", json={}).json()["id"]
    w = other.get(f"/api/workspaces/{copy}").json()
    assert w["mine"] and len(w["documents"]) == 2 
    mine_again = next(x for x in w["findings"] if x["title"] == "30 or 45 days")
    new = {d["id"] for d in w["documents"]}
    keys = [r["attribute"] for r in db.rows("select attribute from findings where workspace_id = %s", copy)]
    assert not any(a in k or b in k for k in keys)
    assert new.isdisjoint({a, b}) and {q["document"] for q in mine_again["sources"]} == new
    assert other.post(f"/api/findings/{mine_again['id']}/review", json={"action": "dismiss"}).json()["review"] == "dismissed"
    assert other.get(f"/api/findings/{f}").json()["review"] == "open"
    # Deleting the copy leaves the sample's files alone.
    other.post(f"/api/workspaces/{copy}/delete")
    assert ingest.file_of(a).exists()


def test_decisions_can_be_undone_and_redone(clients, files):
    mine, _ = clients
    ws, docs = new_set(mine, *files)
    wait(mine, ws)
    f = finding(ws, docs)
    state = lambda: mine.get(f"/api/findings/{f}").json()["review"]  # noqa: E731
    mine.post(f"/api/findings/{f}/review", json={"action": "confirm"})
    mine.post(f"/api/findings/{f}/review", json={"action": "outdated", "note": "see amendment"})
    assert state() == "outdated"
    mine.post(f"/api/workspaces/{ws}/undo")
    assert state() == "confirmed"
    mine.post(f"/api/workspaces/{ws}/undo")
    assert state() == "open"
    mine.post(f"/api/workspaces/{ws}/undo?redo=true")
    assert state() == "confirmed"
    assert len(mine.get(f"/api/findings/{f}").json()["history"]) == 2


def test_deleting_a_document_removes_what_depended_on_it(clients, files):
    from psycopg.types.json import Jsonb

    from oddclause import db, ingest
    mine, _ = clients
    ws, (a, b) = new_set(mine, *files)
    wait(mine, ws)
    finding(ws, [a, b])
    quote = {"document": b, "start": 5, "end": 40, "page": 1, "boxes": []}
    for doc in (a, b):
        db.run("insert into answers (workspace_id, owner, question, status, body) values (%s, (select owner from workspaces where id = %s), "
               "'q', 'done', %s)", ws, ws, Jsonb({"points": [{"text": "t", "quotes": [{**quote, "document": doc}]}]}))
    mine.get(f"/api/documents/{b}/pages/1/image.webp")
    without = mine.post(f"/api/workspaces/{ws}/without", json={"exclude": [b]}).json()
    assert [f["title"] for f in without["gone"]] == ["30 or 45 days"] and len(without["answers"]) == 1

    assert mine.post(f"/api/documents/{b}/delete").status_code == 204
    w = mine.get(f"/api/workspaces/{ws}").json()
    assert [d["id"] for d in w["documents"]] == [a] and len(w["answers"]) == 1
    assert not [f for f in w["findings"] if f["title"] == "30 or 45 days"]
    time.sleep(0.5)
    assert not ingest.file_of(b).exists() and not (ingest.settings.data / "pages" / b).exists()
    assert mine.get(f"/api/documents/{b}").status_code == 404


def test_limits_and_file_checks(clients, files):
    mine, _ = clients
    ws = mine.post("/api/workspaces", json={"name": "Deal"}).json()["id"]
    r = mine.post(f"/api/workspaces/{ws}/documents", files={"file": ("a.pdf", b"hello", "application/pdf")})
    assert r.status_code == 415
    assert [upload(mine, ws, files[0]).status_code for _ in range(4)] == [201, 201, 201, 429]


def test_expired_sets_are_purged(clients, files):
    from oddclause import db, ingest
    mine, _ = clients
    ws, (doc, _) = new_set(mine, *files)
    wait(mine, ws)
    db.run("update workspaces set expires_at = now() - interval '1 minute' where id = %s", ws)
    ingest.purge()
    assert mine.get(f"/api/workspaces/{ws}").status_code == 404
    assert not ingest.file_of(doc).exists()
    assert not db.rows("select 1 from chunks where document_id = %s", doc)


def test_text_and_tables_in_a_drawn_box(clients, files):
    mine, _ = clients
    ws, (doc, _) = new_set(mine, *files)
    wait(mine, ws)
    words = [w for line in mine.get(f"/api/documents/{doc}/pages/1").json()["lines"] for w in line]
    w = next(w for w in words if w[6] == "sixty")
    r = mine.post(f"/api/documents/{doc}/region", json={"page": 1, "rect": w[2:6], "action": "text", "snap": False}).json()
    assert r["text"] == "sixty" and r["span"]["start"] == w[0]
    whole = mine.post(f"/api/documents/{doc}/region", json={"page": 1, "rect": w[2:6], "action": "text"}).json()
    assert "sixty" in whole["text"] and len(whole["text"]) > 40 and whole["blocks"]
    assert mine.post(f"/api/documents/{doc}/region", json={"page": 1, "rect": [0, 0, 0, 0], "action": "text"}).status_code == 422


def test_spreadsheet_cells_cannot_run_formulas(clients, files):
    mine, _ = clients
    ws, docs = new_set(mine, *files)
    wait(mine, ws)
    finding(ws, docs, title='=HYPERLINK("http://evil")')
    assert "'=HYPERLINK" in mine.get(f"/api/workspaces/{ws}/findings.csv").text


def test_mcp_needs_a_valid_link(clients):
    mine, _ = clients
    call = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    head = {"Accept": "application/json, text/event-stream"}
    assert mine.post("/mcp/wrong.token/", json=call, headers=head).status_code == 404
    path = "/mcp/" + mine.post("/api/mcp-link").json()["url"].split("/mcp/")[1]
    r = mine.post(path, json=call, headers=head)
    assert r.status_code == 200
    assert {t["name"] for t in r.json()["result"]["tools"]} >= {"search_documents", "list_conflicts"}


def test_daily_allowance_is_shown_and_enforced(clients, files, monkeypatch):
    from dataclasses import replace

    from oddclause import api

    mine, _ = clients
    before = mine.get("/api/info").json()["allowance"]["analyses"]
    ws, _ = new_set(mine, *files)
    used = mine.get("/api/info").json()["allowance"]["analyses"]["used"] - before["used"]
    assert 1 <= used <= len(files)
    wait(mine, ws)
    monkeypatch.setattr(api, "settings", replace(api.settings, visitor_questions=0))
    r = mine.post(f"/api/workspaces/{ws}/verify", json={"text": "It lasts two years."})
    assert r.status_code == 429 and "resets" in r.json()["detail"]


def test_work_is_taken_in_the_order_files_arrived(app, monkeypatch):
    """A set that uploaded first is served first, even when its job was added, or put back, after a later set's."""
    from oddclause import db, ingest
    early = db.row("insert into workspaces (owner, name) values ('a', 'early') returning id")["id"]
    late = db.row("insert into workspaces (owner, name) values ('b', 'late') returning id")["id"]
    db.run("insert into documents (owner, filename, workspace_id, created_at) values ('a', 'a.pdf', %s, now() - interval '1 minute')", early)
    db.run("insert into documents (owner, filename, workspace_id) values ('b', 'b.pdf', %s)", late)
    # A kind no running worker takes, so only this test picks these jobs up.
    monkeypatch.setitem(ingest.KINDS, "probe", ["probe"])
    taken = []
    monkeypatch.setitem(ingest._RUN, "probe", lambda job: taken.append(job["workspace_id"]))
    db.enqueue("probe", late)
    db.enqueue("probe", early)
    assert ingest.run_next("probe") and ingest.run_next("probe") and not ingest.run_next("probe")
    assert taken == [early, late]


def test_a_set_knows_its_place_in_line(app, monkeypatch):
    from oddclause import db, ingest
    first = db.row("insert into workspaces (owner, name) values ('a', 'first') returning id")["id"]
    second = db.row("insert into workspaces (owner, name) values ('b', 'second') returning id")["id"]
    for ws, ago in ((first, 2), (second, 1)):
        db.run("insert into documents (owner, filename, workspace_id, created_at) values ('x', 'x.pdf', %s, now() - make_interval(mins => %s))", ws, ago)
        # Due later, so the running workers leave them alone.
        db.enqueue("analyse", ws, delay=600)
    monkeypatch.setattr(ingest, "typical_set_seconds", lambda: 60.0)
    assert ingest.place(first) is None
    assert ingest.place(second) == {"ahead": 1, "estimate": 60, "turn": 60, "reading": False}
    # Its own files being read is still waiting: the comparison is what waits its turn.
    db.run("insert into jobs (kind, workspace_id, status, ticket) select 'ingest', %s, 'working', ticket from jobs where workspace_id = %s", second, second)
    assert ingest.place(second)["reading"] is True
    db.run("update jobs set status = 'working' where workspace_id = %s", second)
    assert ingest.place(second) is None
    db.run("delete from jobs where workspace_id = any(%s)", [first, second])
