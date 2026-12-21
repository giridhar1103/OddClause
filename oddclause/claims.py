"""Turning documents into statements, without a language model.

Every sentence or table row that commits somebody to something becomes one numbered statement with its
place on the page, its values and the kind of rule it is. This used to take a model call per 13,000
characters and cost three times as many tokens as the documents hold. Nothing about splitting sentences
and reading "45 days" needs one.
"""

from __future__ import annotations

import os
import re
import threading
import time
from datetime import date

from psycopg.types.json import Jsonb

from . import db, models, runs, values
from .chunking import _trim
from .search import load

_naming = threading.Lock()

_END = re.compile(r"(?<=[.;!?])[\"”)]?\s+(?=[A-Z\"“(•\d])|\n\s*\n|\n(?=\s*(?:[•\-–*]|\(?[a-z0-9]{1,3}[.)])\s)")
_ABBREVIATION = re.compile(r"(?:\b(?:Inc|Ltd|Corp|Co|No|Nos|vs|Mr|Ms|Dr|St|Sec|Art|e\.g|i\.e|U\.S|a\.m|p\.m)|^\s*[\dA-Za-z]{1,3}(?:\.\d+)*)\.$",
                           re.M)
_RULES = [
    ("must not", r"\b(?:may|must|shall|will|can)\s*not\b|\bcannot\b|\bnot (?:allowed|permitted)\b|\bprohibited\b|\bno (?:more|fewer|other|later)\b"
                 r"|\bneither\b.{0,40}\b(?:may|shall|will)\b|\bNo [a-z]+ (?:is|are|may)\b"),
    ("must", r"\b(?:must|shall|will|agrees? to|is required|are required|is due|are due|is payable|are payable|needs? to|has to|have to)\b"),
    ("may", r"\b(?:may|can|is allowed|are allowed|is permitted|entitled to|has the right|at its own (?:choice|discretion))\b"),
]
_RULES = [(name, re.compile(p, re.I)) for name, p in _RULES]
_FACT = re.compile(r"\b(?:is|are|was|were|means?|includes?|contains?|covers?|applies|apply|begins?|starts?|ends?|lasts?|continues?|costs?|"
                   r"belongs?|keeps?|owns?|governs?|governed|prevails?|prepared|valid|expires?|needed|provides?|supply|supplies|rated)\b", re.I)
_HEADING = re.compile(r"\s*(?:\d{1,2}(?:\.\d{1,2})*\.?|article [\divx]+\.?|section [\d.]+)?\s*[A-Z][^\n.;:]{1,70}\n(?=\s*[A-Z\"“(\d])", re.I)
_CONDITION = re.compile(r"\b(?:if|unless|except|provided that|subject to|only if|only after|as long as|notwithstanding|until|other than)\b[^.;]*", re.I)
_LABELLED = re.compile(r"^[A-Z][\w /()&-]{2,40}:\s*\S")
_BOILER = re.compile(r"^.{0,90}\bPage \d+\b|^(?:signed|in witness|by:|name:|title:|date:|page \d|exhibit \w+$|[\W\d]+$)", re.I)


def modality(text: str) -> str:
    return next((name for name, p in _RULES if p.search(text)), "is")


def sentences(text: str, start: int, end: int) -> list[tuple[int, int]]:
    """Sentence spans inside a passage. "Inc." and "2.1" don't end one."""
    cuts, at = [], start
    for m in _END.finditer(text, start, end):
        if _ABBREVIATION.search(text[max(at, m.start() - 14):m.start()].rstrip("\"”) ")):
            continue
        cuts.append((at, m.start()))
        at = m.end()
    cuts.append((at, end))
    return [piece for a, b in (_trim(text, *c) for c in cuts) if b > a for piece in (_unrun(text, a, b) if UNRUN else [(a, b)])]


# Break runs of unpunctuated lines (table notes, headings) so the sentence after them stands alone.
UNRUN = os.environ.get("ODDCLAUSE_UNRUN", "1") == "1"
_LINE_START = re.compile(r"\n(?=[A-Z(\"“])")
_OPEN_END = re.compile(r"(?:[,;:(\-–]|\b(?:and|or|of|the|a|an|to|in|on|by|for|with|that|which|its|their|any|all|each|per|under|than|as))\s*$", re.I)


def _unrun(text: str, a: int, b: int, longest: int = 450) -> list[tuple[int, int]]:
    """Break a run of unpunctuated lines (table notes, headings) at line starts, so the sentence after it stands alone.

    A line that ends mid-phrase ("... the Initial", "... and") continues on the next line and is not broken.
    """
    if b - a <= longest:
        return [(a, b)]
    out, at = [], a
    for m in _LINE_START.finditer(text, a, b):
        if m.start() - at > 40 and not _OPEN_END.search(text[max(at, m.start() - 30):m.start()]):
            out.append((at, m.start()))
            at = m.start() + 1
    out.append((at, b))
    return [(x, y) for x, y in (_trim(text, *c) for c in out) if y > x]


def statements(text: str, passages: list, cells: list[dict]) -> list[dict]:
    """Everything in a document that another document could contradict."""
    tables: dict[int, list[dict]] = {}
    for c in cells:
        tables.setdefault(c["table_no"], []).append(c)
    spans = [(min(c["start_char"] for c in t if c["content"]), max(c["end_char"] for c in t)) for t in tables.values()
             if any(c["content"] for c in t)]
    out = []
    for p in passages:
        for a, b in sentences(text, p.start, p.end):
            head = _HEADING.match(text, a, b) if a == p.start else None
            if head and modality(head.group()) == "is" and len(head.group().split()) <= 9 and head.end() < b:
                a, b = _trim(text, head.end(), b)
            if any(a < y and b > x for x, y in spans):
                # Keep the words of a sentence that runs into a table, and leave the table to its rows.
                first = min((x for x, y in spans if a < y and b > x), default=a)
                a, b = _trim(text, a, max(a, first))
            words = " ".join(text[a:b].split())
            if len(words.split()) < (3 if _LABELLED.match(words) else 4) or _BOILER.match(words):
                continue
            rule = modality(words)
            found = [q for q in values.read(words) if q.kind != "number"]
            if rule == "is" and not (found or re.search(r"\d", words) or _LABELLED.match(words) or _FACT.search(words)) and len(words.split()) < 8:
                continue
            cond = _CONDITION.search(words)
            out.append({"ord": p.ord, "start": a, "end": b, "text": words, "modality": rule, "quantities": found,
                        "heading": p.path[-1] if p.path else "", "conditions": cond.group()[:200] if cond else "", "page": None})
    for t in tables.values():
        for r in sorted({c["row_no"] for c in t} - {0}):
            row = sorted((c for c in t if c["row_no"] == r and c["content"]), key=lambda c: c["col_no"])
            if len(row) < 2:
                continue
            words = f"{row[0]['content']}: " + ", ".join(f"{c['col_label']} {c['content']}".strip() for c in row[1:])
            near = min(passages, key=lambda p: abs(p.start - row[0]["start_char"]))
            out.append({"ord": near.ord, "start": row[0]["start_char"], "end": row[-1]["end_char"], "text": words, "modality": "is",
                        "quantities": [q for q in values.read(words) if q.kind != "number"], "heading": "Table", "conditions": "",
                        "page": row[0]["page"]})
    return sorted(out, key=lambda s: s["start"])


MAX_STATEMENTS = 1500


def extract(doc: dict) -> int:
    """Store a document's statements. Runs on the CPU in well under a second."""
    t0 = time.perf_counter()
    text, passages = doc["text"], load(doc["id"])
    cells = db.rows("select * from cells where document_id = %s order by table_no, row_no, col_no", doc["id"])
    # Real contracts give a few hundred. Each statement can reach the model, so a file can't bring thousands.
    found = statements(text, passages, cells)[:MAX_STATEMENTS]
    vecs = models.embedder().passages([f"{s['heading']}. {s['text']}" for s in found])
    pages = db.rows("select number, start_char from pages where document_id = %s order by number", doc["id"])
    with db.pool().connection() as conn, conn.transaction(), conn.cursor() as cur:
        cur.execute("delete from claims where document_id = %s", (doc["id"],))
        cur.executemany(
            "insert into claims (workspace_id, document_id, ord, topic, subject, attribute, statement, value_text, quantities, modality, "
            "conditions, exceptions, quote, start_char, end_char, page, embedding) values "
            "(%s,%s,%s,'',%s,%s,%s,%s,%s,%s,%s,'',%s,%s,%s,%s,%s)",
            [(doc["workspace_id"], doc["id"], s["ord"], "", s["heading"][:80], s["text"][:1200], ", ".join(q.raw for q in s["quantities"])[:200],
              Jsonb([q.to_json() for q in s["quantities"]]), s["modality"], s["conditions"],
              " ".join(text[s["start"]:s["end"]].split()), s["start"], s["end"],
              s["page"] or max((g["number"] for g in pages if g["start_char"] <= s["start"]), default=1), v)
             for s, v in zip(found, vecs)])
        cur.execute("update documents set facts_status = 'ready' where id = %s", (doc["id"],))
    runs.record(doc["workspace_id"], "extract", t0, n=len(found), document_id=doc["id"])
    return len(found)


def as_date(text: str) -> date | None:
    try:
        return date.fromisoformat((text or "")[:10])
    except ValueError:
        return None


# -- entities ---------------------------------------------------------------------------------

_SUFFIX = re.compile(r"\b(inc|llc|ltd|limited|corp|corporation|company|co|plc|gmbh|lp|llp|the|of)\b")


def _key(name: str) -> str:
    """'The Acme Company, Inc.' and 'ACME' share a key."""
    low = re.sub(r"[^a-z0-9 ]", " ", name.lower())
    return " ".join(_SUFFIX.sub(" ", low).split()) or " ".join(low.split())


_ROLE = re.compile(r"^(the )?(client|customer|supplier|vendor|company|contractor|consultant|provider|"
                   r"buyer|seller|licensor|licensee|landlord|tenant|distributor|employer|employee|"
                   r"party|parties|designer|agency|owner|we|us|you|recipient|discloser)s?$", re.I)


def resolve_entities(workspace_id, named: list[dict]) -> dict[str, int]:
    """Match the names in one document to the workspace's entities.

    Returns this document's own names, including roles such as "the Client", mapped to entity ids.
    Roles are never stored as aliases: "the Client" is someone else in the next document.
    """
    rows = db.rows("select id, name, aliases from entities where workspace_id = %s", workspace_id)
    known = {_key(n): r["id"] for r in rows for n in [r["name"], *r["aliases"]]}
    local: dict[str, int] = {}
    for e in named:
        name = " ".join(e["name"].split())[:120]
        if not name or _ROLE.match(name):
            continue
        proper = [a[:120] for a in e["aliases"] if a.strip() and not _ROLE.match(a.strip(" \"“”"))]
        hit = next((known[k] for k in map(_key, [name, *proper]) if k in known), None)
        if hit is None:
            hit = db.row("insert into entities (workspace_id, name, aliases) values (%s, %s, %s) "
                         "returning id", workspace_id, name, proper)["id"]
        else:
            db.run("update entities set aliases = (select coalesce(array_agg(distinct x), '{}') from unnest(aliases "
                   "|| %s::text[]) x where x <> name) where id = %s and not locked",
                   [name, *proper], hit)
        for n in [name, *e["aliases"]]:
            known.setdefault(_key(n), hit) if not _ROLE.match(n.strip(" \"“”")) else None
            local[_key(n)] = hit
    return local
