"""Reading and changing a workspace: findings, reviews, history, copies and entities."""

from __future__ import annotations

import os
import re

from psycopg.types.json import Jsonb

from . import conflicts, db, ingest, structure
from .answer import attach_pages

# What each review decision does to a finding.
REVIEWS = {"confirm": "confirmed", "exception": "exception", "outdated": "outdated", "misread": "extraction error",
           "dismiss": "dismissed", "reopen": "open"}


def findings(workspace_id, finding_id=None) -> list[dict]:
    rows = db.rows("select * from findings where workspace_id = %s and (%s::uuid is null or id = %s) and verification "
                   "<> 'rejected' order by case severity when 'critical' then 0 when 'major' then 1 else 2 end, "
                   "created_at, id", workspace_id, finding_id, finding_id)
    ids = [f["id"] for f in rows]
    sources = db.rows(
        "select s.*, d.title, d.filename, d.kind, d.dated, d.authoritative, d.text, c.statement, c.subject, c.attribute, "
        "c.value_text, c.modality, c.conditions, c.exceptions, c.effective_from, c.effective_until, c.entity_id "
        "from finding_sources s join documents d on d.id = s.document_id left join claims c on c.id = s.claim_id "
        "where finding_id = any(%s) order by finding_id, position", ids)
    quotes, by_finding = [], {}
    for s in sources:
        text = s.pop("text")
        q = {"document": str(s["document_id"]), "start": s["start_char"], "end": s["end_char"],
             "text": " ".join(text[s["start_char"]:s["end_char"]].split()), "side": s["side"], "stance": s["stance"],
             "title": s["title"], "filename": s["filename"], "kind": s["kind"], "dated": s["dated"],
             "authoritative": s["authoritative"], "position": s["position"], **_context(text, s)}
        if s["claim_id"]:
            q["claim"] = {k: s[k] for k in ("subject", "attribute", "value_text", "modality", "conditions", "exceptions",
                                            "effective_from", "effective_until", "statement", "entity_id")}
        quotes.append(q)
        by_finding.setdefault(s["finding_id"], []).append(q)
    attach_pages(quotes)
    for f in rows:
        f["sources"] = by_finding.get(f["id"], [])
        f["documents"] = len({q["document"] for q in f["sources"]})
        f.pop("detected")
    return rows


def _context(text: str, s: dict) -> dict:
    """The sentence around a source, for reading it in place."""
    left = max(text.rfind(". ", 0, s["start_char"]) + 2, text.rfind("\n\n", 0, s["start_char"]) + 2, s["start_char"] - 260, 0)
    stop = [i for i in (text.find(". ", s["end_char"]), text.find("\n\n", s["end_char"])) if i >= 0]
    right = min([*[i + 1 for i in stop], s["end_char"] + 260, len(text)])
    return {"before": " ".join(text[left:s["start_char"]].split()), "after": " ".join(text[s["end_char"]:right].split())}


def finding_detail(f: dict, owner: str) -> dict:
    """What surrounds one finding: history, related findings and the answers it touches. On a shared sample other
    visitors ask questions too, and theirs are not shown."""
    docs = {q["document"] for q in f["sources"]}
    related = [{"id": r["id"], "title": r["title"], "category": r["category"]} for r in db.rows(
        "select distinct f.id, f.title, f.category, f.topic from findings f join finding_sources s on s.finding_id = f.id "
        "where f.workspace_id = %s and f.id <> %s and f.verification <> 'rejected' and (f.topic = %s and f.topic <> '' or "
        "s.start_char in (select start_char from finding_sources where finding_id = %s) and s.document_id = any(%s::uuid[]))",
        f["workspace_id"], f["id"], f["topic"], f["id"], list(docs))]
    answers = []
    for a in db.rows("select id, question, body, impact from answers where workspace_id = %s and status = 'done' and "
                     "owner = any(%s)", f["workspace_id"], [owner, "sample"]):
        known = [c["id"] for c in a["body"].get("conflicts", [])] + [c["id"] for c in a["impact"]]
        if str(f["id"]) in known:
            answers.append({"id": a["id"], "question": a["question"], "after": str(f["id"]) in
                            [c["id"] for c in a["impact"]]})
    history = db.rows("select id, action, detail, undone, created_at from audit where finding_id = %s order by id desc", f["id"])
    return {"related": related, "answers": answers, "history": history}


def review(f: dict, action: str, note: str, assignee: str) -> None:
    """Record a person's decision. The previous state is kept so it can be undone."""
    before = {k: f[k] for k in ("review", "note", "assignee", "reopened")}
    after = {"review": REVIEWS.get(action, f["review"]), "note": note or f["note"],
             "assignee": assignee if action == "assign" else f["assignee"], "reopened": ""}
    with db.pool().connection() as c, c.transaction():
        c.execute("update findings set review = %s, note = %s, assignee = %s, reopened = %s, updated_at = now() where id = %s",
                  (after["review"], after["note"][:1000], after["assignee"][:80], after["reopened"], f["id"]))
        c.execute("insert into audit (workspace_id, finding_id, action, detail) values (%s, %s, %s, %s)",
                  (f["workspace_id"], f["id"], action, Jsonb({"before": before, "after": after})))
    conflicts.mark_answers(f["workspace_id"])


def step_history(workspace_id, redo: bool) -> dict | None:
    """Undo the last review decision, or redo the last one undone."""
    row = db.row("select * from audit where workspace_id = %s and undone = %s and detail ? 'before' order by "
                 + ("id limit 1" if redo else "id desc limit 1"), workspace_id, redo)
    if not row:
        return None
    to = row["detail"]["after" if redo else "before"]
    db.run("update findings set review = %s, note = %s, assignee = %s, reopened = %s, updated_at = now() where id = %s",
           to["review"], to["note"], to["assignee"], to["reopened"], row["finding_id"])
    db.run("update audit set undone = %s where id = %s", not redo, row["id"])
    conflicts.mark_answers(workspace_id)
    return {"finding": str(row["finding_id"]), "action": row["action"]}


def remove_document(doc: dict) -> None:
    """Delete a document and everything that depended on it."""
    did, ws = str(doc["id"]), doc["workspace_id"]
    touched = [r["finding_id"] for r in db.rows("select distinct finding_id from finding_sources where document_id = %s", did)]
    db.run("delete from documents where id = %s", did)
    ingest.forget(doc["id"])
    for f in touched:
        left = db.rows("select side, stance from finding_sources where finding_id = %s", f)
        sides = {s["side"].lower() for s in left if s["stance"] != "context"}
        kept = db.row("select category, verification from findings where id = %s", f)
        if not left or (kept["verification"] != "computed" and len(sides) < 2) or kept["category"] == "duplicate document":
            db.run("delete from findings where id = %s", f)
    # An answer that quoted the deleted text can't be shown any more.
    for a in db.rows("select id, body from answers where workspace_id = %s", ws):
        if any(q.get("document") == did for p in a["body"].get("points", []) for q in p["quotes"]) \
                or any(p.get("document") == did for p in a["body"].get("passages", [])):
            db.run("delete from answers where id = %s", a["id"])
    # An attachment may be missing now that its document is gone.
    conflicts.computed(ws, conflicts.documents(ws))


def copy(workspace_id, owner: str, hours: int):
    """A private copy of a sample, with its findings, so it can be changed freely."""
    with db.pool().connection() as c, c.transaction():
        new = c.execute("insert into workspaces (owner, name, note, analysis, analysis_note, expires_at) select %s, name, note, "
                        "analysis, analysis_note, now() + make_interval(hours => %s) from workspaces where id = %s "
                        "returning id, expires_at", (owner, hours, workspace_id)).fetchone()

        def clone(table: str, where: str, args: tuple, change: dict, key: str | None = "id") -> dict:
            cols = [r["column_name"] for r in c.execute(
                "select column_name from information_schema.columns where table_schema = 'public' and table_name = %s and "
                "column_name <> %s order by ordinal_position", (table, key or "")).fetchall()]
            ids = {}
            for r in c.execute(f"select * from {table} where {where}", args).fetchall():
                vals = [Jsonb(v) if isinstance(v, dict) or (isinstance(v, list) and n in JSON) else v
                        for n, v in ((n, change[n](r[n]) if n in change else r[n]) for n in cols)]
                got = c.execute(f"insert into {table} ({', '.join(cols)}) values ({', '.join(['%s'] * len(cols))})"
                                + (f" returning {key}" if key else ""), vals)
                if key:
                    ids[r[key]] = got.fetchone()[key]
            return ids

        ws = {"workspace_id": lambda _: new["id"]}
        docs = clone("documents", "workspace_id = %s", (workspace_id,), {
            **ws, "owner": lambda _: owner, "is_sample": lambda _: False, "expires_at": lambda _: new["expires_at"]})
        doc = {"document_id": lambda v: docs.get(v)}
        clone("runs", "workspace_id = %s", (workspace_id,), {**ws, **doc})
        for t in ("pages", "cells", "chunks", "terms"):
            clone(t, "document_id = any(%s)", (list(docs),), doc, key=None)
        ents = clone("entities", "workspace_id = %s", (workspace_id,), ws)
        claims = clone("claims", "workspace_id = %s", (workspace_id,), {**ws, **doc, "entity_id": lambda v: ents.get(v)})
        clone("compared", "a = any(%s)", (list(claims),), {"a": claims.get, "b": claims.get}, key=None)
        def rename(key: str) -> str:
            # Findings made by code are recognised by the documents in their key.
            for old, fresh in docs.items():
                key = key.replace(str(old), str(fresh))
            return key

        found = clone("findings", "workspace_id = %s", (workspace_id,), {
            **ws, "attribute": rename, "verified": lambda v: {**v, "controls": str(next((n for o, n in docs.items() if str(o) == v.get("controls")), ""))}})
        clone("finding_sources", "finding_id = any(%s)", (list(found),), {
            **doc, "finding_id": found.get, "claim_id": lambda v: claims.get(v)}, key=None)
        for old, fresh in docs.items():
            ingest.file_of(fresh).parent.mkdir(parents=True, exist_ok=True)
            os.link(ingest.file_of(old), ingest.file_of(fresh))
    return new["id"]


JSON = {"lines", "quantities", "impact"}


def cleared(workspace_id) -> list[dict]:
    """Differences that were looked at and turned out to be fine, with the reason."""
    return db.rows(
        "select c.outcome, c.why, x.statement as a, y.statement as b, dx.title as a_title, dy.title as b_title from compared c "
        "join claims x on x.id = c.a join claims y on y.id = c.b join documents dx on dx.id = x.document_id join documents dy "
        "on dy.id = y.document_id where x.workspace_id = %s and c.outcome in ('different scope', 'exception', 'valid exception', "
        "'insufficient evidence') and x.document_id <> y.document_id order by c.checked desc, c.a limit 40", workspace_id)


def timeline(workspace_id) -> dict:
    """Documents in date order, and how each disputed value moved from one to the next."""
    docs = db.rows("select id, title, filename, kind, dated, effective_from, effective_until, profile->>'state' as state, "
                   "profile->>'changes' as changes, authoritative from documents where workspace_id = %s and status = 'ready' "
                   "order by coalesce(effective_from, dated) nulls last, created_at", workspace_id)
    tracks = []
    for f in findings(workspace_id):
        if f["verification"] == "computed" or len(f["sources"]) < 2:
            continue
        steps = sorted(f["sources"], key=lambda q: str(_starts(q)))
        tracks.append({"id": f["id"], "title": f["title"], "attribute": f["attribute"], "category": f["category"],
                       "steps": [{"document": q["document"], "title": q["title"], "side": q["side"], "stance": q["stance"],
                                  "from": _starts(q), "until": (q.get("claim") or {}).get("effective_until")} for q in steps]})
    return {"documents": docs, "tracks": tracks}


def _starts(q: dict):
    return (q.get("claim") or {}).get("effective_from") or q["dated"]


def compare(a: dict, b: dict) -> dict:
    """Word-level differences between two documents, with places on both pages."""
    changes = structure.word_changes(a["text"], b["text"], limit=200)
    spots = []
    for c in changes:
        for side, doc in (("a", a), ("b", b)):
            c[side]["document"] = str(doc["id"])
            spots.append(c[side])
    attach_pages(spots)
    like = structure.overlap(structure.shingles(a["text"]), structure.shingles(b["text"]))
    return {"likeness": round(like, 3), "changes": changes}


def find(doc: dict, query: str, limit: int = 60) -> list[dict]:
    words = [re.escape(w) for w in query.split()]
    if not words:
        return []
    hits = [{"document": str(doc["id"]), "start": m.start(), "end": m.end()}
            for m in re.finditer(r"\s+".join(words), doc["text"], re.I)][:limit]
    attach_pages(hits)
    return hits


def merge_entities(workspace_id, keep: int, drop: int) -> None:
    with db.pool().connection() as c, c.transaction():
        other = c.execute("select name, aliases from entities where id = %s and workspace_id = %s", (drop, workspace_id)).fetchone()
        c.execute("update entities set locked = true, aliases = (select array_agg(distinct x) from unnest(aliases || %s::text[]) x) "
                  "where id = %s and workspace_id = %s", ([other["name"], *other["aliases"]], keep, workspace_id))
        c.execute("update claims set entity_id = %s where entity_id = %s", (keep, drop))
        c.execute("delete from entities where id = %s and workspace_id = %s", (drop, workspace_id))


def split_entity(workspace_id, entity: int, alias: str) -> None:
    """Make one of an entity's names into an entity of its own."""
    with db.pool().connection() as c, c.transaction():
        c.execute("update entities set locked = true, aliases = array_remove(aliases, %s) where id = %s and workspace_id = %s",
                  (alias, entity, workspace_id))
        new = c.execute("insert into entities (workspace_id, name, locked) values (%s, %s, true) returning id",
                        (workspace_id, alias)).fetchone()["id"]
        c.execute("update claims set entity_id = %s where entity_id = %s and lower(subject) = lower(%s)", (new, entity, alias))
