"""PostgreSQL access. Vectors live next to the rows they describe, through pgvector."""

from __future__ import annotations

from functools import lru_cache

from pgvector.psycopg import register_vector
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .config import settings

SCHEMA = """
create table if not exists documents (
  id uuid primary key default gen_random_uuid(),
  owner text not null,
  is_sample boolean not null default false,
  filename text not null,
  title text not null default '',
  kind text not null default '',
  overview text not null default '',
  status text not null default 'queued',       -- queued, working, ready, failed
  stage text not null default 'Waiting to start',
  progress real not null default 0,
  error text,
  page_count int not null default 0,
  ocr_pages int not null default 0,
  chunk_count int not null default 0,
  timings jsonb not null default '{}',
  terms_status text not null default 'waiting', -- waiting, working, ready, failed
  text text not null default '',
  created_at timestamptz not null default now(),
  expires_at timestamptz
);
create index if not exists documents_owner on documents(owner, created_at desc);
create index if not exists documents_expiry on documents(expires_at);

create table if not exists pages (
  document_id uuid not null references documents on delete cascade,
  number int not null,
  width real not null,
  height real not null,
  start_char int not null,
  end_char int not null,
  ocr boolean not null default false,
  lines jsonb not null,
  primary key (document_id, number)
);

create table if not exists chunks (
  document_id uuid not null references documents on delete cascade,
  ord int not null,
  section int not null,
  path text[] not null,
  start_char int not null,
  end_char int not null,
  page int not null,
  content text not null,
  embedding vector(384) not null,
  primary key (document_id, ord)
);

create table if not exists terms (
  document_id uuid not null references documents on delete cascade,
  key text not null,
  position int not null,
  body jsonb not null,
  primary key (document_id, key)
);

create table if not exists answers (
  id uuid primary key default gen_random_uuid(),
  document_id uuid not null references documents on delete cascade,
  question text not null,
  status text not null default 'working',
  body jsonb not null default '{}',
  created_at timestamptz not null default now()
);
create index if not exists answers_document on answers(document_id, created_at);

-- Clauses from 510 public contracts, labelled by lawyers (CUAD). Used for comparison.
create table if not exists library (
  id bigint generated always as identity primary key,
  label text not null,
  contract text not null,
  content text not null,
  typical real,                                -- similarity to its nearest neighbours
  embedding vector(384) not null
);
create index if not exists library_label on library(label);

create table if not exists usage (
  day date not null,
  visitor text not null,
  kind text not null,
  count int not null default 0,
  primary key (day, visitor, kind)
);
"""


@lru_cache(1)
def pool() -> ConnectionPool:
    return ConnectionPool(settings.db, min_size=1, max_size=8, open=True,
                          kwargs={"row_factory": dict_row, "autocommit": True},
                          configure=register_vector)


def init() -> None:
    with pool().connection() as c:
        c.execute(SCHEMA)


def rows(sql: str, *args) -> list[dict]:
    with pool().connection() as c:
        return c.execute(sql, args).fetchall()


def row(sql: str, *args) -> dict | None:
    with pool().connection() as c:
        return c.execute(sql, args).fetchone()


def run(sql: str, *args) -> int:
    with pool().connection() as c:
        return c.execute(sql, args).rowcount


def spend(visitor: str, kind: str, visitor_limit: int, site_limit: int | None = None) -> bool:
    """Count one use against the daily limits. Returns False, and counts nothing, when over."""
    with pool().connection() as c, c.transaction():
        c.execute("select pg_advisory_xact_lock(hashtext(%s))", (f"usage:{kind}",))
        used = c.execute(
            "select coalesce(sum(count), 0) as site, coalesce(sum(count) filter "
            "(where visitor = %s), 0) as mine from usage where day = current_date and kind = %s",
            (visitor, kind)).fetchone()
        if used["mine"] >= visitor_limit or (site_limit and used["site"] >= site_limit):
            return False
        c.execute("insert into usage values (current_date, %s, %s, 1) on conflict "
                  "(day, visitor, kind) do update set count = usage.count + 1", (visitor, kind))
        return True
