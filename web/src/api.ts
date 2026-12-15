export type Rect = [number, number, number, number];
export interface Quote {
  start: number;
  end: number;
  page: number | null;
  text?: string;
  where?: string;
  passage?: number;
  boxes: { page: number; rects: Rect[] }[];
}
export interface Passage {
  id: number;
  where: string;
  page: number;
  start: number;
  end: number;
  text: string;
  keyword_rank: number | null;
  vector_rank: number | null;
  score: number | null;
}
export interface Term {
  key: string;
  name: string;
  found: boolean;
  unverified?: boolean;
  summary?: string;
  one_sided?: boolean;
  quotes?: Quote[];
  compare?: {
    share?: number | null;
    percentile?: number;
    unusual?: boolean;
    similar?: { contract: string; text: string; similarity: number }[];
  };
}
export interface Answer {
  id: string;
  question: string;
  status: "answered" | "not_in_contract" | "off_topic" | "unverified";
  points: { text: string; quotes: Quote[] }[];
  removed: number;
  passages: Passage[];
  searches: string[];
  trace: { step: string; ms: number; [k: string]: unknown }[];
  model: string;
  tokens: [number, number];
  cached?: boolean;
}
export interface Card {
  id: string;
  filename: string;
  title: string;
  kind: string;
  overview: string;
  status: "queued" | "working" | "ready" | "failed";
  stage: string;
  progress: number;
  error: string | null;
  page_count: number;
  ocr_pages: number;
  chunk_count: number;
  timings: Record<string, number>;
  terms_status: "waiting" | "working" | "ready" | "failed";
  is_sample: boolean;
  expires_at: string | null;
}
export interface Contract extends Card {
  pages: { number: number; width: number; height: number; ocr: boolean }[];
  terms: Term[];
  answers: Answer[];
}
export interface Info {
  model: string;
  max_mb: number;
  max_pages: number;
  retention_hours: number;
  questions_left: number;
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let r: Response;
  try {
    r = await fetch(`./api/${path}`, init);
  } catch {
    throw new Error("The server could not be reached. Check your connection and try again.");
  }
  if (!r.ok) {
    const body = await r.json().catch(() => null);
    throw new Error(
      typeof body?.detail === "string" ? body.detail : "Something went wrong. Please try again.",
    );
  }
  return r.status === 204 ? (undefined as T) : r.json();
}

export const getInfo = () => call<Info>("info");
export const getDocuments = () => call<{ mine: Card[]; samples: Card[] }>("documents");
export const getContract = (id: string) => call<Contract>(`documents/${id}`);
export const removeContract = (id: string) => call<void>(`documents/${id}/delete`, { method: "POST" });
export const getEvals = () => call<Evals>("evals");
export const getMcpLink = () => call<{ url: string }>("mcp-link", { method: "POST" });
export const pageUrl = (id: string, n: number, w = 1100) =>
  `./api/documents/${id}/pages/${n}.webp?w=${w}`;

export async function upload(file: File, info: Info | null): Promise<string> {
  if (info && file.size > info.max_mb * 1024 * 1024)
    throw new Error(`This file is over the ${info.max_mb} MB limit.`);
  const body = new FormData();
  body.append("file", file);
  return (await call<{ id: string }>("documents", { method: "POST", body })).id;
}

export type AskEvent =
  | { kind: "step"; data: { name: string; passages?: number; queries?: string[] } }
  | { kind: "passages"; data: { items: Passage[]; queries: string[] } }
  | { kind: "done"; data: Answer }
  | { kind: "failed"; data: { message: string } };

export async function ask(
  id: string,
  question: string,
  previous: string[],
  onEvent: (e: AskEvent) => void,
): Promise<void> {
  const r = await fetch(`./api/documents/${id}/questions`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, previous }),
  });
  if (!r.ok || !r.body) {
    const body = await r.json().catch(() => null);
    throw new Error(
      typeof body?.detail === "string"
        ? body.detail
        : "The question could not be sent. Please try again.",
    );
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

export interface EvalScores {
  recall: number[];
  precision: number[];
}
export interface RetrievalRow {
  chunking: string;
  context: boolean;
  tuned: boolean;
  mode: string;
  scope: "corpus" | "contract";
  chunks: number;
  mean_chars: number;
  all: EvalScores;
  cuad: EvalScores;
  contractnli: EvalScores;
}
export interface Evals {
  retrieval: {
    ks: number[];
    contracts: number;
    questions: number;
    run_at: string;
    results: RetrievalRow[];
  } | null;
  answers: {
    questions: number;
    run_at: string;
    model: string;
    review?: string[];
    summary: { label: string; value: string; note: string }[];
    rows: { contract: string; question: string; expected: string; got: string; ok: boolean }[];
  } | null;
  adapter: {
    train_contracts: number;
    train_questions: number;
    rows: {
      test: string;
      questions: number;
      before: Record<string, number[]>;
      after: Record<string, number[]>;
    }[];
  } | null;
}
