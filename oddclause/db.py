"""PostgreSQL access. Vectors live next to the rows they describe, through pgvector."""

from __future__ import annotations

from functools import lru_cache

from pgvector.psycopg import register_vector
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .config import settings

SCHEMA = """
create table if not exists workspaces (
  id uuid primary key default gen_random_uuid(),
  owner text not null,
  name text not null,
  note text not null default '',
  is_sample boolean not null default false,
  analysis text not null default 'idle',        -- idle, working, ready, failed
  analysis_note text not null default '',
  created_at timestamptz not null default now(),
  expires_at timestamptz
);
create index if not exists workspaces_owner on workspaces(owner, created_at desc);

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
alter table documents add column if not exists workspace_id uuid references workspaces on delete cascade;
alter table documents add column if not exists sha256 text not null default '';
alter table documents add column if not exists facts_status text not null default 'waiting';
alter table documents add column if not exists profile jsonb not null default '{}';
alter table documents add column if not exists dated date;
alter table documents add column if not exists effective_from date;
alter table documents add column if not exists effective_until date;
alter table documents add column if not exists analyzed boolean not null default false;
alter table documents add column if not exists authoritative boolean not null default false;
create index if not exists documents_workspace on documents(workspace_id);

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
alter table pages add column if not exists rotation int not null default 0;
alter table pages add column if not exists error text;
alter table pages add column if not exists figures jsonb not null default '[]';

create table if not exists cells (
  document_id uuid not null references documents on delete cascade,
  table_no int not null,
  page int not null,
  row_no int not null,
  col_no int not null,
  box real[] not null,
  start_char int not null,
  end_char int not null,
  content text not null,
  row_label text not null,
  col_label text not null,
  primary key (document_id, table_no, row_no, col_no)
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
  document_id uuid references documents on delete cascade,
  question text not null,
  status text not null default 'working',
  body jsonb not null default '{}',
  created_at timestamptz not null default now()
);
alter table answers alter column document_id drop not null;
alter table answers add column if not exists workspace_id uuid references workspaces on delete cascade;
alter table answers add column if not exists scope uuid[] not null default '{}';
alter table answers add column if not exists owner text not null default '';
alter table answers add column if not exists pinned boolean not null default false;
alter table answers add column if not exists impact jsonb not null default '[]';
create index if not exists answers_document on answers(document_id, created_at);
create index if not exists answers_workspace on answers(workspace_id, created_at);

-- A person, company or thing that documents refer to, possibly by several names.
create table if not exists entities (
  id bigint generated always as identity primary key,
  workspace_id uuid not null references workspaces on delete cascade,
  name text not null,
  kind text not null default 'party',
  aliases text[] not null default '{}',
  locked boolean not null default false         -- edited by a person, so never merged again
);
create index if not exists entities_workspace on entities(workspace_id);

-- One statement a document makes, small enough to be true or false by itself.
create table if not exists claims (
  id bigint generated always as identity primary key,
  workspace_id uuid not null references workspaces on delete cascade,
  document_id uuid not null references documents on delete cascade,
  ord int not null,
  topic text not null,
  entity_id bigint references entities on delete set null,
  subject text not null,
  attribute text not null,
  statement text not null,
  value_text text not null default '',
  quantities jsonb not null default '[]',
  modality text not null,
  conditions text not null default '',
  exceptions text not null default '',
  effective_from date,
  effective_until date,
  quote text not null,
  start_char int not null,
  end_char int not null,
  page int not null,
  embedding vector(384) not null
);
create index if not exists claims_workspace on claims(workspace_id, document_id);

create table if not exists compared (
  a bigint not null references claims on delete cascade,
  b bigint not null references claims on delete cascade,
  outcome text not null,
  why text not null default '',
  primary key (a, b)
);

alter table compared add column if not exists why text not null default '';
alter table compared add column if not exists checked boolean not null default false;

create table if not exists findings (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references workspaces on delete cascade,
  category text not null,
  severity text not null default 'minor',       -- critical, major, minor
  topic text not null default '',
  attribute text not null default '',
  title text not null,
  explanation text not null default '',
  detected jsonb not null default '{}',         -- what the first pass concluded
  verified jsonb not null default '{}',         -- what the independent second pass concluded
  verification text not null default 'pending', -- verified, uncertain, rejected, computed
  review text not null default 'open',
  note text not null default '',
  assignee text not null default '',
  reopened text not null default '',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index if not exists findings_workspace on findings(workspace_id);

-- Where each side of a finding stands on the page.
create table if not exists finding_sources (
  finding_id uuid not null references findings on delete cascade,
  position int not null,
  document_id uuid not null references documents on delete cascade,
  claim_id bigint references claims on delete set null,
  side text not null,                           -- the value or position this source takes
  stance text not null default 'conflicting',   -- conflicting, superseded, supporting, context
  start_char int not null,
  end_char int not null,
  primary key (finding_id, position)
);
create index if not exists finding_sources_document on finding_sources(document_id);

create table if not exists audit (
  id bigint generated always as identity primary key,
  workspace_id uuid not null references workspaces on delete cascade,
  finding_id uuid references findings on delete cascade,
  action text not null,
  detail jsonb not null default '{}',
  undone boolean not null default false,
  created_at timestamptz not null default now()
);
create index if not exists audit_workspace on audit(workspace_id, id);

create table if not exists jobs (
  id bigint generated always as identity primary key,
  workspace_id uuid references workspaces on delete cascade,
  document_id uuid references documents on delete cascade,
  kind text not null,
  status text not null default 'queued',        -- queued, working, done, failed
  attempts int not null default 0,
  run_after timestamptz not null default now(),
  error text,
  created_at timestamptz not null default now()
);
create index if not exists jobs_waiting on jobs(kind, status, run_after);
-- Place in line: when the set's files arrived. Work is taken in this order, so whoever uploaded first is served first,
-- and a job that is put back to wait keeps its place.
alter table jobs add column if not exists ticket timestamptz not null default now();

create table if not exists runs (
  id bigint generated always as identity primary key,
  workspace_id uuid not null references workspaces on delete cascade,
  document_id uuid references documents on delete cascade,
  stage text not null,
  ms int not null,
  n int not null default 0,
  kept int,
  tokens_in int not null default 0,
  tokens_out int not null default 0,
  detail jsonb not null default '{}',
  created_at timestamptz not null default now()
);
create index if not exists runs_workspace on runs(workspace_id);
alter table workspaces add column if not exists visitor text not null default '';
alter table workspaces add column if not exists awaiting int not null default 0;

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

-- Documents from before workspaces existed each get one of their own.
do $$
declare d record; w uuid;
begin
  for d in select * from documents where workspace_id is null loop
    insert into workspaces (owner, name, is_sample, expires_at, analysis)
      values (d.owner, coalesce(nullif(d.title, ''), d.filename), d.is_sample, d.expires_at, 'idle')
      returning id into w;
    update documents set workspace_id = w where id = d.id;
    update answers set workspace_id = w where document_id = d.id;
  end loop;
end $$;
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


def enqueue(kind: str, workspace_id=None, document_id=None, delay: int = 0) -> None:
    """Add a job unless the same one is already waiting. Its place in line is when the files it is for arrived."""
    run("insert into jobs (kind, workspace_id, document_id, run_after, ticket) select %s, %s, %s, now() + "
        "make_interval(secs => %s), coalesce((select min(created_at) from documents where workspace_id = %s and not analyzed and status <> 'failed'), now()) "
        "where not exists (select 1 from jobs where kind = %s and status = 'queued' and workspace_id is not distinct from %s and "
        "document_id is not distinct from %s)", kind, workspace_id, document_id, delay, workspace_id, kind, workspace_id, document_id)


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
