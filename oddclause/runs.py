"""What each step of the pipeline did: how long it took, what went in, what came out, what it cost.

The same record feeds the live view on the page, the daily limits and the cost figures.
"""

from __future__ import annotations

import time
from contextvars import ContextVar

from psycopg.types.json import Jsonb

from . import db
from .config import settings

# The visitor a piece of work is done for, so its tokens count towards their daily allowance.
visitor: ContextVar[str] = ContextVar("visitor", default="")


def record(workspace_id, stage: str, t0: float, n: int = 0, kept: int | None = None, tokens_in: int = 0, tokens_out: int = 0,
           document_id=None, **detail) -> None:
    """`t0` is a time.perf_counter() reading taken when the step began."""
    db.run("insert into runs (workspace_id, document_id, stage, ms, n, kept, tokens_in, tokens_out, detail) values "
           "(%s, %s, %s, %s, %s, %s, %s, %s, %s)", workspace_id, document_id, stage, round((time.perf_counter() - t0) * 1000), n,
           kept, tokens_in, tokens_out, Jsonb(detail))


def spent(tokens: int) -> None:
    """Add tokens to today's total for the site and for the visitor, if there is one."""
    for who in {"site", visitor.get()} - {""}:
        db.run("insert into usage values (current_date, %s, 'tokens', %s) on conflict (day, visitor, kind) do update set count = "
               "usage.count + excluded.count", who, tokens)


def over_budget() -> str:
    """Why no further model call may start now: "site" or "visitor", or "" when one may. Limits are checked before
    an analysis or a question begins; this stops one that would run far past them, such as a huge upload."""
    who = visitor.get()
    have = {r["visitor"]: r["count"] for r in db.rows("select visitor, count from usage where day = current_date and kind = 'tokens' "
                                                     "and visitor = any(%s)", ["site", who])}
    if have.get("site", 0) >= settings.site_tokens * 1.1:
        return "site"
    if who and have.get(who, 0) >= settings.visitor_tokens * 1.5:
        return "visitor"
    return ""


def summary(workspace_id) -> dict:
    """The latest pass of every stage, added up over documents."""
    rows = db.rows("select stage, sum(ms)::int as ms, sum(n)::int as n, sum(kept)::int as kept, sum(tokens_in)::int as tokens_in, "
                   "sum(tokens_out)::int as tokens_out, jsonb_agg(detail) as detail from runs where workspace_id = %s group by stage",
                   workspace_id)
    return {r.pop("stage"): r for r in rows}


def used(who: str) -> dict[str, int]:
    """What a visitor has used today, and what the site has."""
    rows = db.rows("select kind, sum(count) filter (where visitor = %s)::int as mine, sum(count) filter (where visitor <> 'site' or kind = "
                   "'tokens' and visitor = 'site')::int as site from usage where day = current_date group by kind", who)
    out = {r["kind"]: r["mine"] or 0 for r in rows}
    out["site_tokens"] = (db.row("select count from usage where day = current_date and visitor = 'site' and kind = 'tokens'") or {"count": 0})["count"]
    return out


def allowance(who: str) -> dict:
    """The daily allowance as shown to the visitor."""
    u = used(who)

    def left(kind: str, limit: int) -> dict:
        return {"used": min(u.get(kind, 0), limit), "limit": limit}

    return {"analyses": left("analysis", settings.visitor_analyses), "questions": left("question", settings.visitor_questions),
            "tokens": left("tokens", settings.visitor_tokens),
            "closed": u["site_tokens"] >= settings.site_tokens}
