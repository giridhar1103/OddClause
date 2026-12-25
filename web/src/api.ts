export type Rect = [number, number, number, number];
export type Stance = "conflicting" | "superseded" | "supporting" | "prevailing" | "context";
export interface Quote {
  document: string;
  start: number;
  end: number;
  page: number | null;
  boxes: { page: number; rects: Rect[] }[];
  text?: string;
  where?: string;
  title?: string;
  cell?: { row: string; col: string; box: Rect; page: number; labels: Rect[] };
}
export interface Source extends Quote {
  text: string;
  side: string;
  stance: Stance;
  title: string;
  filename: string;
  kind: string;
  dated: string | null;
  authoritative: boolean;
  position: number;
  before: string;
  after: string;
  claim?: Record<
    | "subject" | "attribute" | "value_text" | "modality" | "conditions" | "exceptions"
    | "effective_from" | "effective_until" | "statement", string | null>;
}
export interface Finding {
  id: string;
  category: string;
  severity: "critical" | "major" | "minor";
  topic: string;
  attribute: string;
  title: string;
  explanation: string;
  verified: {
    agree?: string; differ?: string; scope?: string; settle?: string; controls?: string; basis?: string;
    recomputed?: string; formula?: string; result?: string; stated?: string;
  };
  verification: "verified" | "uncertain" | "computed";
  review: "open" | "confirmed" | "exception" | "outdated" | "extraction error" | "dismissed";
  note: string;
  assignee: string;
  reopened: string;
  sources: Source[];
  documents: number;
}
export interface FindingDetail extends Finding {
  related: { id: string; title: string; category: string }[];
  answers: { id: string; question: string; after: boolean }[];
  history: { id: number; action: string; detail: { after?: { note: string } }; undone: boolean; created_at: string }[];
}
export interface Passage {
  id: number; document: string; title: string; where: string; page: number; start: number; end: number; text: string;
  keyword_rank: number | null; vector_rank: number | null; score: number | null;
}
export interface Point {
  text: string;
  quotes: Quote[];
  support: "direct" | "inferred" | "calculated";
  calculation: { formula: string; shown: string; inputs: { name: string; value: string; raw: string; quote: Quote }[] } | null;
  disputed: string[];
}
export interface Answer {
  id: string;
  question: string;
  status: "answered" | "not_in_contract" | "off_topic" | "unverified";
  points: Point[];
  conflicts: { id: string; title: string }[];
  removed: number;
  lead_removed: boolean;
  passages: Passage[];
  searches: string[];
  trace: { step: string; ms: number }[];
  model: string;
  tokens: [number, number];
  pinned: boolean;
  older: boolean;
  impact: { id: string; title: string }[];
}
export interface Doc {
  id: string; workspace_id: string; filename: string; title: string; kind: string; overview: string;
  status: "queued" | "working" | "ready" | "failed"; stage: string; progress: number; error: string | null;
  page_count: number; ocr_pages: number; chunk_count: number; claims: number;
  facts_status: "waiting" | "working" | "ready" | "failed"; terms_status: "waiting" | "working" | "ready" | "failed";
  dated: string | null; effective_from: string | null; effective_until: string | null; authoritative: boolean;
  profile: { state?: string; changes?: string; precedence?: string; unplaced_claims?: number };
  /** Questions this document can answer, written when the set is compared. */
  asks: string[];
}
export interface Term {
  key: string; name: string; found: boolean; unverified?: boolean; summary?: string; one_sided?: boolean; quotes?: Quote[];
  compare?: { share?: number | null; unusual?: boolean; similar?: { contract: string; text: string }[] };
}
export interface DocDetail extends Doc {
  pages: { number: number; width: number; height: number; ocr: boolean; error: string | null }[];
  terms: Term[];
  outline: { title: string; start: number; page: number }[];
}
export interface Space {
  id: string; name: string; note: string; is_sample: boolean; mine: boolean;
  analysis: "idle" | "working" | "ready" | "failed"; analysis_note: string; expires_at: string | null;
  documents: Doc[]; findings: Finding[]; answers: Answer[]; pipeline: Pipeline; busy: number; can_undo: boolean; can_redo: boolean;
  queue: Queue | null;
}
/** A set waiting its turn: sets that arrived earlier and are still being worked on, a rough wait in seconds, how long one
 * set usually takes, and whether its own files are being read meanwhile. */
export interface Queue { ahead: number; estimate: number; turn: number; reading: boolean }
export interface SpaceCard {
  id: string; name: string; note: string; is_sample: boolean; documents: number; pages: number; open: number;
  cover: string | null; expires_at: string | null; analysis: string;
}
export interface Info {
  model: string; screen_model: string; max_mb: number; max_pages: number; max_documents: number; retention_hours: number; allowance: Allowance;
}
export interface Allowance {
  analyses: { used: number; limit: number }; questions: { used: number; limit: number }; tokens: { used: number; limit: number }; closed: boolean;
}
export type BlockType = "heading" | "paragraph" | "list" | "table" | "figure";
export interface Block { type: BlockType; box: Rect; rows?: number; cols?: number }
export interface PageData { lines: Word[][]; blocks: Block[] }
/** One stage of the pipeline, added up over documents: time, items in, items kept and model tokens. */
export interface Stage { ms: number; n: number; kept: number | null; tokens_in: number; tokens_out: number; detail: Record<string, number | string>[] }
export type StageName = "parse" | "chunk" | "embed" | "extract" | "nli" | "screen" | "check";
export type Pipeline = Partial<Record<StageName, Stage>>;
export interface ProgressData {
  analysis: Space["analysis"]; analysis_note: string; documents: Partial<Doc>[]; pipeline: Pipeline; findings: number; busy: number; queue: Queue | null; allowance: Allowance;
}
export type Word = [number, number, number, number, number, number, string];
export interface Probe {
  text: string; summary: string; read: number;
  items: (Quote & { relation: "disagrees" | "changes" | "agrees" | "different scope"; why: string; title: string; dated: string })[];
}
export interface Checked {
  statements: {
    text: string; verdict: "supported" | "partly supported" | "contradicted" | "unknown"; why: string; better: string; quotes: Quote[];
  }[];
}
export interface TimelineData {
  documents: {
    id: string; title: string; kind: string; dated: string | null; effective_from: string | null; effective_until: string | null;
    state: string | null; changes: string | null; authoritative: boolean;
  }[];
  tracks: {
    id: string; title: string; attribute: string; category: string;
    steps: { document: string; title: string; side: string; stance: Stance; from: string | null; until: string | null }[];
  }[];
}
export interface Change { a: Quote; b: Quote }
export interface RegionReply {
  rect?: Rect; blocks?: BlockType[]; numeric?: boolean[] | null; has_total?: boolean;
  text?: string; reply?: string; rows?: string[][] | null; markdown?: string | null; from_picture?: boolean;
  span?: { document: string; start: number; end: number } | null;
  sums?: { column: string; stated: string; added: string; formula: string }[] | null;
  items?: (Quote & { title: string; text: string })[];
}

async function call<T>(path: string, body?: unknown): Promise<T> {
  let r: Response;
  try {
    r = await fetch(`./api/${path}`, body === undefined ? undefined : body instanceof FormData ? { method: "POST", body } : {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
  } catch {
    throw new Error("The server could not be reached. Check your connection and try again.");
  }
  if (!r.ok) {
    const d = await r.json().catch(() => null);
    throw new Error(typeof d?.detail === "string" ? d.detail : "Something went wrong. Please try again.");
  }
  return r.status === 204 || r.status === 202 ? (undefined as T) : r.json();
}

const seen = new Map<string, Promise<unknown>>();
/** Page contents never change, so each is fetched once. */
function once<T>(path: string): Promise<T> {
  if (!seen.has(path)) {
    const p = call<T>(path);
    p.catch(() => seen.delete(path));
    seen.set(path, p);
  }
  return seen.get(path) as Promise<T>;
}

export const api = {
  info: () => call<Info>("info"),
  spaces: () => call<{ mine: SpaceCard[]; samples: SpaceCard[] }>("workspaces"),
  create: (name: string) => call<{ id: string }>("workspaces", { name }),
  space: (id: string) => call<Space>(`workspaces/${id}`),
  copy: (id: string) => call<{ id: string }>(`workspaces/${id}/copy`, {}),
  rename: (id: string, name: string) => call<void>(`workspaces/${id}/rename`, { name }),
  removeSpace: (id: string) => call<void>(`workspaces/${id}/delete`, {}),
  progress: (id: string) => call<ProgressData>(`workspaces/${id}/progress`),
  terms: (id: string) => call<void>(`documents/${id}/terms`, {}),
  /** `at` of `of` files, so the server compares the set once, when the last one is in. */
  upload(id: string, file: File, info: Info | null, at = 0, of = 1) {
    if (info && file.size > info.max_mb * 1024 * 1024)
      return Promise.reject(new Error(`${file.name} is over the ${info.max_mb} MB limit.`));
    const body = new FormData();
    body.append("file", file);
    return call<{ id: string }>(`workspaces/${id}/documents?more=${at > 0}&left=${of - at - 1}`, body);
  },
  doc: (id: string) => call<DocDetail>(`documents/${id}`),
  words: (id: string, page: number) => once<PageData>(`documents/${id}/pages/${page}`),
  removeDoc: (id: string) => call<void>(`documents/${id}/delete`, {}),
  authority: (id: string, value: boolean) => call<void>(`documents/${id}/authority`, { value }),
  find: (id: string, q: string) => call<Quote[]>(`documents/${id}/find?q=${encodeURIComponent(q)}`),
  compare: (a: string, b: string) => call<{ likeness: number; changes: Change[] }>(`documents/${a}/compare/${b}`),
  region: (id: string, body: { page: number; rect: Rect; action: string; language?: string; snap?: boolean }) =>
    call<RegionReply>(`documents/${id}/region`, body),
  async excel(id: string, body: { page: number; rect: Rect; snap: boolean }) {
    const r = await fetch(`./api/documents/${id}/region`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ...body, action: "excel" }),
    });
    if (!r.ok) throw new Error((await r.json()).detail);
    return r.blob();
  },
  finding: (id: string) => call<FindingDetail>(`findings/${id}`),
  review: (id: string, action: string, note = "", assignee = "") =>
    call<FindingDetail>(`findings/${id}/review`, { action, note, assignee }),
  undo: (id: string, redo = false) => call<{ finding?: string }>(`workspaces/${id}/undo?redo=${redo}`, {}),
  cleared: (id: string) =>
    call<{ outcome: string; why: string; a: string; b: string; a_title: string; b_title: string }[]>(`workspaces/${id}/cleared`),
  timeline: (id: string) => call<TimelineData>(`workspaces/${id}/timeline`),
  without: (id: string, exclude: string[]) =>
    call<{
      gone: { id: string; title: string }[]; weaker: { id: string; title: string }[];
      answers: { id: string; question: string; lost: number; points: number }[];
    }>(`workspaces/${id}/without`, { exclude }),
  entities: (id: string) =>
    call<{ id: number; name: string; aliases: string[]; claims: number; documents: number }[]>(`workspaces/${id}/entities`),
  merge: (id: string, keep: number, drop: number) => call<unknown>(`workspaces/${id}/entities/merge`, { keep, drop }),
  split: (id: string, entity: number, alias: string) => call<unknown>(`workspaces/${id}/entities/split`, { entity, alias }),
  disagree: (id: string, text: string, origin?: { document: string; start: number; end: number }) =>
    call<Probe>(`workspaces/${id}/disagree`, { text, origin }),
  verify: (id: string, text: string) => call<Checked>(`workspaces/${id}/verify`, { text }),
  pin: (id: string, value: boolean) => call<void>(`answers/${id}/pin`, { value }),
  evals: () => call<Evals>("evals"),
  mcp: () => call<{ url: string }>("mcp-link", {}),
  image: (id: string, page: number, w = 1100) => `./api/documents/${id}/pages/${page}/image.webp?w=${w}`,
};

export type AskEvent =
  | { kind: "step"; data: { name: string; passages?: number; queries?: string[] } }
  | { kind: "passages"; data: { items: Passage[]; queries: string[] } }
  | { kind: "done"; data: Answer }
  | { kind: "failed"; data: { message: string } };

export async function ask(
  id: string, question: string, previous: string[], scope: string[], onEvent: (e: AskEvent) => void,
): Promise<void> {
  const r = await fetch(`./api/workspaces/${id}/questions`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question, previous, scope }),
  });
  if (!r.ok || !r.body) {
    const d = await r.json().catch(() => null);
    throw new Error(typeof d?.detail === "string" ? d.detail : "The question could not be sent. Please try again.");
  }
  const reader = r.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  let finished = false;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += value;
    let cut: number;
    while ((cut = buffer.indexOf("\n\n")) >= 0) {
      const block = buffer.slice(0, cut);
      buffer = buffer.slice(cut + 2);
      const kind = /^event: (.+)$/m.exec(block)?.[1];
      const data = /^data: (.+)$/m.exec(block)?.[1];
      if (!kind || !data) continue;
      if (kind === "done" || kind === "failed") finished = true;
      onEvent({ kind, data: JSON.parse(data) } as AskEvent);
    }
  }
  if (!finished) throw new Error("The connection dropped before the answer was ready.");
}

export interface EvalScores { recall: number[]; precision: number[] }
export interface RetrievalRow {
  chunking: string; context: boolean; tuned: boolean; mode: string; scope: "corpus" | "contract"; chunks: number; mean_chars: number;
  all: EvalScores; cuad: EvalScores; contractnli: EvalScores;
}
export interface RealScore {
  sets: number; recall: number; recall_95: number[]; traps_flagged: string; other_findings_per_set: number; tokens_per_set: number;
  where: Record<string, number>;
}
export interface Evals {
  realsets: {
    run_at: string; sets: number; planted: number; traps: string; before: RealScore; after: RealScore;
    extra: Record<"before" | "after", { findings: number; genuine: number }>;
    found: Record<"before" | "after", number>; traps_hit: Record<"before" | "after", number>; trap_n: number;
    ci: Record<string, number[]>;
    redteam: { sets: number; found: number; planted: number; traps_hit: number; traps: number } | null;
    only_before: number; only_after: number; p: number; review: string[];
    rows: { contract: string; how: "inside" | "across"; a: string; b: string; before: boolean; after: boolean }[];
  } | null;
  retrieval: { ks: number[]; contracts: number; questions: number; run_at: string; results: RetrievalRow[] } | null;
  answers: {
    questions: number; run_at: string; model: string; review?: string[];
    summary: { label: string; value: string; note: string }[];
    rows: { contract: string; question: string; expected: string; got: string; ok: boolean }[];
  } | null;
  adapter: {
    train_contracts: number; train_questions: number;
    rows: { test: string; questions: number; before: Record<string, number[]>; after: Record<string, number[]> }[];
  } | null;
  conflicts: {
    folders: number; documents: number; run_at: string; review?: string[];
    summary: { label: string; value: string; note: string }[];
    rows: { folder: string; what: string; kind: string; ok: boolean; got: string }[];
  } | null;
}
